import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.tenants import invitations
from tests.api_client import ApiUser, add_member, audit_events, error_of
from tests.tokens import make_token

pytestmark = pytest.mark.integration
INVALID = (400, "INVALID_INVITATION")
DENIED = (403, "PERMISSION_DENIED")


@pytest.fixture
def owner(client: TestClient) -> ApiUser:
    return ApiUser(client, "owner")


@pytest.fixture
def guest(client: TestClient) -> ApiUser:
    return ApiUser(client, "guest")


@pytest.fixture
def tenant_id(owner: ApiUser) -> str:
    return owner.create_tenant("acme")


def invite(
    user: ApiUser, tenant_id: str, role: str = "member", email: str = "guest@example.test"
) -> Response:
    return user.post(f"/tenants/{tenant_id}/invitations", {"email": email, "role": role})


def accept(user: ApiUser, token: str) -> Response:
    return user.post("/invitations/accept", {"token": token})


def invited(user: ApiUser, tenant_id: str, **options: str) -> dict[str, Any]:
    response = invite(user, tenant_id, **options)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_invite_and_accept(
    owner: ApiUser, guest: ApiUser, tenant_id: str, database: Database
) -> None:
    created = invited(owner, tenant_id, email=" Guest@Example.TEST ")
    assert created["email"] == "guest@example.test"
    [listed] = owner.get(f"/tenants/{tenant_id}/invitations").json()["items"]
    assert "token" not in listed

    accepted = accept(guest, created["token"])
    assert accepted.status_code == 200, accepted.text
    assert (accepted.json()["id"], accepted.json()["role"]) == (tenant_id, "member")
    assert guest.get(f"/tenants/{tenant_id}").status_code == 200
    assert owner.get(f"/tenants/{tenant_id}/invitations").json()["total"] == 0

    events = audit_events(database, tenant_id)
    assert [event.action for event in events] == [
        "tenant.created",
        "invitation.created",
        "invitation.accepted",
    ]
    recorded = str([event.details for event in events])
    assert "@" not in recorded
    assert created["token"] not in recorded


def test_only_the_hash_is_stored(owner: ApiUser, tenant_id: str, database: Database) -> None:
    token = invited(owner, tenant_id)["token"]
    with database.transaction() as session:
        set_tenant_context(session, UUID(tenant_id))
        row = str(session.execute(text("SELECT * FROM invitations")).one())
    assert token not in row
    assert hashlib.sha256(token.encode()).hexdigest() in row


def test_token_works_once(owner: ApiUser, guest: ApiUser, tenant_id: str) -> None:
    token = invited(owner, tenant_id)["token"]
    assert accept(guest, token).status_code == 200
    assert guest.delete(f"/tenants/{tenant_id}/members/{guest.id}").status_code == 204
    assert error_of(accept(guest, token)) == INVALID


def test_simultaneous_accepts_join_once(owner: ApiUser, guest: ApiUser) -> None:
    assert guest.id
    for attempt in range(8):
        token = invited(owner, owner.create_tenant(f"race-{attempt}"))["token"]
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(accept, [guest, guest], [token, token]))
        assert sorted(response.status_code for response in responses) == [200, 400]


def test_unknown_and_revoked_tokens_are_invalid(
    owner: ApiUser, guest: ApiUser, tenant_id: str
) -> None:
    created = invited(owner, tenant_id)
    path = f"/tenants/{tenant_id}/invitations/{created['id']}"
    assert owner.delete(path).status_code == 204
    assert error_of(owner.delete(path)) == (404, "INVITATION_NOT_FOUND")
    assert error_of(accept(guest, created["token"])) == INVALID
    assert error_of(accept(guest, "made-up")) == INVALID


def test_expired_invitation_is_invalid_and_replaceable(
    owner: ApiUser, guest: ApiUser, tenant_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(invitations, "LIFETIME", timedelta(seconds=-1))
        expired = invited(owner, tenant_id)["token"]
    assert error_of(accept(guest, expired)) == INVALID
    replacement = invited(owner, tenant_id)["token"]
    assert error_of(accept(guest, expired)) == INVALID
    assert accept(guest, replacement).status_code == 200


def test_wrong_person_cannot_accept_or_use_up_the_token(
    client: TestClient, owner: ApiUser, guest: ApiUser, tenant_id: str
) -> None:
    token = invited(owner, tenant_id)["token"]
    thief = ApiUser(client, "thief")
    assert error_of(accept(thief, token)) == (403, "INVITATION_EMAIL_MISMATCH")
    assert thief.get("/tenants").json()["total"] == 0
    assert accept(guest, token).status_code == 200


def test_unverified_email_cannot_accept(client: TestClient, owner: ApiUser, tenant_id: str) -> None:
    token = invited(owner, tenant_id)["token"]
    login = make_token("guest", email_verified=False)
    response = client.post(
        "/api/v1/invitations/accept",
        json={"token": token},
        headers={"Authorization": f"Bearer {login}"},
    )
    assert error_of(response) == (403, "EMAIL_NOT_VERIFIED")


def test_duplicates_are_refused(owner: ApiUser, guest: ApiUser, tenant_id: str) -> None:
    token = invited(owner, tenant_id)["token"]
    assert error_of(invite(owner, tenant_id)) == (409, "INVITATION_EXISTS")
    accept(guest, token)
    assert error_of(invite(owner, tenant_id)) == (409, "ALREADY_MEMBER")


def test_accepting_never_changes_an_existing_role(
    owner: ApiUser, guest: ApiUser, tenant_id: str, database: Database
) -> None:
    token = invited(owner, tenant_id, role="owner")["token"]
    add_member(database, tenant_id, guest, Role.VIEWER)
    assert error_of(accept(guest, token)) == (409, "ALREADY_MEMBER")
    assert guest.get(f"/tenants/{tenant_id}").json()["role"] == "viewer"


def test_role_limits(
    client: TestClient, owner: ApiUser, tenant_id: str, database: Database
) -> None:
    admin, member = ApiUser(client, "admin"), ApiUser(client, "member")
    add_member(database, tenant_id, admin, Role.ADMIN)
    add_member(database, tenant_id, member, Role.MEMBER)
    for role in ("owner", "admin"):
        assert error_of(invite(admin, tenant_id, role)) == DENIED
    assert error_of(invite(member, tenant_id, "viewer")) == DENIED
    assert error_of(member.get(f"/tenants/{tenant_id}/invitations")) == DENIED

    for_admin = invited(owner, tenant_id, role="admin", email="new@example.test")
    path = f"/tenants/{tenant_id}/invitations/{for_admin['id']}"
    assert error_of(admin.delete(path)) == DENIED
    assert invite(admin, tenant_id, "viewer").status_code == 201


def test_invitation_of_another_tenant_cannot_be_revoked(
    client: TestClient, owner: ApiUser, tenant_id: str
) -> None:
    created = invited(owner, tenant_id)
    outsider = ApiUser(client, "outsider")
    path = f"/tenants/{outsider.create_tenant('other')}/invitations/{created['id']}"
    assert error_of(outsider.delete(path)) == (404, "INVITATION_NOT_FOUND")


@pytest.mark.parametrize("email", ["", "no-at-sign", "a b@example.test", "a@b", "a@b@c.test"])
def test_malformed_email_is_rejected(owner: ApiUser, tenant_id: str, email: str) -> None:
    assert error_of(invite(owner, tenant_id, email=email)) == (422, "VALIDATION_ERROR")
