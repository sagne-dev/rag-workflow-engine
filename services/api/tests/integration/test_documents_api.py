from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import select

from app.core.config import Settings
from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.queue.rate_limit import RateLimiter
from app.modules.ingestion.models import IngestionJob, JobKind
from tests.api_client import ApiUser, add_member, audit_events, error_of
from tests.tokens import make_token

pytestmark = pytest.mark.integration
DENIED = (403, "PERMISSION_DENIED")
NOT_FOUND = (404, "DOCUMENT_NOT_FOUND")


@pytest.fixture
def owner(client: TestClient) -> ApiUser:
    return ApiUser(client, "owner")


@pytest.fixture
def tenant_id(owner: ApiUser) -> str:
    return owner.create_tenant("acme")


@pytest.fixture
def files(test_settings: Settings) -> Iterator[Path]:
    yield test_settings.local_storage_path


def _app(client: TestClient) -> FastAPI:
    assert isinstance(client.app, FastAPI)
    return client.app


def _tenant_files(files: Path, tenant_id: str) -> list[str]:
    return [path.name for path in (files / tenant_id).glob("*")]


def _job_kinds(database: Database, tenant_id: str) -> list[JobKind]:
    with database.transaction() as session:
        set_tenant_context(session, UUID(tenant_id))
        return list(session.scalars(select(IngestionJob.kind)))


def test_upload_is_stored_queued_and_audited(
    owner: ApiUser, tenant_id: str, database: Database, files: Path
) -> None:
    response = owner.upload(tenant_id, b"hello", "../secret plan.txt")
    assert response.status_code == 202, response.text
    document = response.json()
    assert (document["filename"], document["status"]) == ("secret plan.txt", "queued")
    assert (document["size_bytes"], document["uploaded_by"]) == (5, owner.id)
    assert (files / tenant_id / document["id"]).read_bytes() == b"hello"
    assert _job_kinds(database, tenant_id) == [JobKind.INDEX]
    event = audit_events(database, tenant_id)[-1]
    assert (event.action, event.details) == ("document.uploaded", {})
    assert owner.documents("GET", tenant_id, f"/{document['id']}").json() == document


def test_list_is_paged_filtered_and_newest_first(owner: ApiUser, tenant_id: str) -> None:
    for number in range(3):
        owner.upload(tenant_id, f"file {number}".encode(), f"{number}.txt")
    page = owner.documents("GET", tenant_id, "?limit=2").json()
    assert ([item["filename"] for item in page["items"]], page["total"]) == (["2.txt", "1.txt"], 3)
    assert owner.documents("GET", tenant_id, "?status=indexed").json()["total"] == 0
    assert owner.documents("GET", tenant_id, "?status=nonsense").status_code == 422


@pytest.mark.parametrize("role", list(Role))
def test_role_matrix(
    client: TestClient, owner: ApiUser, tenant_id: str, database: Database, role: Role
) -> None:
    user = owner
    if role is not Role.OWNER:
        user = ApiUser(client, role.value)
        add_member(database, tenant_id, user, role)
    others = owner.upload(tenant_id, b"by owner").json()["id"]
    assert user.documents("GET", tenant_id, f"/{others}").status_code == 200

    upload = user.upload(tenant_id, b"own")
    if role is Role.VIEWER:
        assert error_of(upload) == DENIED
    else:
        path = f"/{upload.json()['id']}"
        assert user.documents("DELETE", tenant_id, path).status_code == 204
    manages = role in {Role.OWNER, Role.ADMIN}
    # Managers pass the permission check, then learn that it is already queued.
    reprocess = user.documents("POST", tenant_id, f"/{others}/reprocess")
    assert error_of(reprocess) == ((409, "DOCUMENT_BUSY") if manages else DENIED)
    deleted = user.documents("DELETE", tenant_id, f"/{others}")
    assert deleted.status_code == (204 if manages else 403)


def test_delete_hides_at_once_and_queues_erasure(
    owner: ApiUser, tenant_id: str, database: Database
) -> None:
    path = f"/{owner.upload(tenant_id).json()['id']}"
    assert owner.documents("DELETE", tenant_id, path).status_code == 204
    assert error_of(owner.documents("GET", tenant_id, path)) == NOT_FOUND
    assert error_of(owner.documents("DELETE", tenant_id, path)) == NOT_FOUND
    assert owner.documents("GET", tenant_id).json()["total"] == 0
    assert _job_kinds(database, tenant_id) == [JobKind.DELETE]
    assert audit_events(database, tenant_id)[-1].action == "document.deleted"
    assert owner.upload(tenant_id).status_code == 202


def test_same_file_is_refused_within_a_tenant_only(owner: ApiUser, tenant_id: str) -> None:
    assert owner.upload(tenant_id, name="a.txt").status_code == 202
    assert error_of(owner.upload(tenant_id, name="b.txt")) == (409, "DOCUMENT_EXISTS")
    assert owner.upload(owner.create_tenant("other")).status_code == 202


def test_simultaneous_uploads_of_one_file(owner: ApiUser, tenant_id: str, files: Path) -> None:
    with ThreadPoolExecutor(4) as pool:
        statuses = sorted(
            response.status_code for response in pool.map(owner.upload, [tenant_id] * 4)
        )
    assert statuses == [202, 409, 409, 409]
    assert len(_tenant_files(files, tenant_id)) == 1


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("a.pdf", b"not a pdf", (415, "FILE_TYPE_NOT_SUPPORTED")),
        ("a.exe", b"hello", (415, "FILE_TYPE_NOT_SUPPORTED")),
        ("a.txt", b"", (422, "FILE_EMPTY")),
        ("a.txt", b"x" * (1024 * 1024 + 1), (413, "FILE_TOO_LARGE")),
        ("a.txt", b"x" * (1024 * 1024 * 2), (413, "REQUEST_TOO_LARGE")),
    ],
)
def test_bad_files_leave_nothing_behind(
    owner: ApiUser,
    tenant_id: str,
    files: Path,
    name: str,
    content: bytes,
    expected: tuple[int, str],
) -> None:
    assert error_of(owner.upload(tenant_id, content, name)) == expected
    assert owner.documents("GET", tenant_id).json()["total"] == 0
    assert _tenant_files(files, tenant_id) == []


def test_file_field_is_required(client: TestClient, owner: ApiUser, tenant_id: str) -> None:
    headers = owner.headers(tenant_id)
    wrong = client.post("/api/v1/documents", files={"other": b"x"}, headers=headers)
    assert error_of(wrong) == (422, "FILE_MISSING")
    empty = client.post("/api/v1/documents", headers=headers)
    assert error_of(empty) == (422, "FILE_MISSING")


def test_body_is_not_read_before_authorization(client: TestClient, tenant_id: str) -> None:
    read = False

    def body() -> Iterator[bytes]:
        nonlocal read
        read = True
        yield b"x"

    outsider = ApiUser(client, "outsider")
    token = make_token(outsider.name)
    response = client.post(
        "/api/v1/documents",
        content=body(),
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-ID": tenant_id,
            "Content-Type": "multipart/form-data; boundary=x",
        },
    )
    assert error_of(response) == (403, "TENANT_ACCESS_DENIED")
    assert not read


def test_uploads_are_rate_limited(client: TestClient, owner: ApiUser, tenant_id: str) -> None:
    state = _app(client).state
    uploader = state.document_uploader
    state.document_uploader = replace(
        uploader, limits=replace(uploader.limits, per_minute_per_user=0)
    )
    response = owner.upload(tenant_id)
    assert error_of(response) == (429, "RATE_LIMITED")
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_document_limit(client: TestClient, owner: ApiUser, tenant_id: str) -> None:
    state = _app(client).state
    uploader = state.document_uploader
    state.document_uploader = replace(
        uploader, limits=replace(uploader.limits, documents_per_tenant=1)
    )
    assert owner.upload(tenant_id, b"one").status_code == 202
    assert error_of(owner.upload(tenant_id, b"two")) == (409, "DOCUMENT_LIMIT_REACHED")


def test_uploads_stop_while_redis_is_down(
    client: TestClient, owner: ApiUser, tenant_id: str
) -> None:
    state = _app(client).state
    offline = RateLimiter(Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    state.document_uploader = replace(state.document_uploader, limiter=offline)
    assert error_of(owner.upload(tenant_id)) == (503, "TEMPORARILY_UNAVAILABLE")
