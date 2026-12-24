"""One organization's users must get nothing from another through the API."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.infrastructure.database.session import Database
from tests.api_client import ApiUser, error_of
from tests.workflow_org import FORM, open_workflow_org

pytestmark = pytest.mark.integration
DENIED = (403, "TENANT_ACCESS_DENIED")


@pytest.fixture
def victim(client: TestClient) -> ApiUser:
    return ApiUser(client, "victim")


@pytest.fixture
def attacker(client: TestClient) -> ApiUser:
    attacker = ApiUser(client, "attacker")
    attacker.create_tenant("attacker-org")
    return attacker


def _requests(tenant_id: str, user_id: str) -> list[tuple[str, str, dict[str, str] | None]]:
    base = f"/tenants/{tenant_id}"
    return [
        ("GET", base, None),
        ("PATCH", base, {"name": "stolen"}),
        ("GET", f"{base}/members", None),
        ("PATCH", f"{base}/members/{user_id}", {"role": "viewer"}),
        ("DELETE", f"{base}/members/{user_id}", None),
        ("GET", f"{base}/invitations", None),
        ("POST", f"{base}/invitations", {"email": "a@example.test", "role": "viewer"}),
        ("DELETE", f"{base}/invitations/{uuid4()}", None),
    ]


def test_every_tenant_route_refuses_outsiders(victim: ApiUser, attacker: ApiUser) -> None:
    tenant_id, victim_id = victim.create_tenant("victim-org"), victim.id
    for method, path, body in _requests(tenant_id, victim_id):
        assert error_of(attacker.request(method, path, body)) == DENIED, (method, path)
    tenant = victim.get(f"/tenants/{tenant_id}").json()
    assert (tenant["name"], tenant["role"]) == ("Victim-Org", "owner")


def test_forbidden_and_missing_tenants_look_the_same(victim: ApiUser, attacker: ApiUser) -> None:
    real = attacker.get(f"/tenants/{victim.create_tenant('victim-org')}").json()["error"]
    missing = attacker.get(f"/tenants/{uuid4()}").json()["error"]
    assert (real["code"], real["message"]) == (missing["code"], missing["message"])


def test_listing_shows_only_own_tenants(victim: ApiUser, attacker: ApiUser) -> None:
    victim.create_tenant("victim-org")
    assert [item["slug"] for item in attacker.get("/tenants").json()["items"]] == ["attacker-org"]


def test_own_tenant_cannot_be_used_to_reach_another_member(
    victim: ApiUser, attacker: ApiUser
) -> None:
    victim.create_tenant("victim-org")
    own_tenant = attacker.get("/tenants").json()["items"][0]["id"]
    path = f"/tenants/{own_tenant}/members/{victim.id}"
    assert error_of(attacker.patch(path, {"role": "viewer"})) == (404, "MEMBER_NOT_FOUND")
    assert error_of(attacker.delete(path)) == (404, "MEMBER_NOT_FOUND")


def test_every_tenant_route_requires_login(client: TestClient) -> None:
    for method, path, body in _requests(str(uuid4()), str(uuid4())):
        response = client.request(method, f"/api/v1{path}", json=body)
        assert error_of(response) == (401, "NOT_AUTHENTICATED"), (method, path)


def test_documents_are_invisible_to_other_tenants(victim: ApiUser, attacker: ApiUser) -> None:
    victim_tenant = victim.create_tenant("victim-org")
    own_tenant = attacker.get("/tenants").json()["items"][0]["id"]
    path = f"/{victim.upload(victim_tenant).json()['id']}"

    assert error_of(attacker.upload(victim_tenant)) == DENIED
    repeat = f"{path}/reprocess"
    for method, target in [("GET", ""), ("GET", path), ("DELETE", path), ("POST", repeat)]:
        assert error_of(attacker.documents(method, victim_tenant, target)) == DENIED
    for method, target in [("GET", path), ("DELETE", path), ("POST", repeat)]:
        response = attacker.documents(method, own_tenant, target)
        assert error_of(response) == (404, "DOCUMENT_NOT_FOUND")
    assert attacker.documents("GET", own_tenant).json()["total"] == 0
    assert victim.documents("GET", victim_tenant, path).status_code == 200


def test_search_and_conversations_refuse_outsiders(victim: ApiUser, attacker: ApiUser) -> None:
    tenant_id = victim.create_tenant("victim-org")
    question = {"question": "What is secret?"}
    asked = victim.call("POST", tenant_id, "/chat/query", question).json()
    path = f"/conversations/{asked['conversation_id']}"
    for method, target, body in [
        ("POST", "/search", {"query": "secret"}),
        ("POST", "/chat/query", question),
        ("GET", "/conversations", None),
        ("GET", path, None),
        ("DELETE", path, None),
        ("GET", "/usage/summary", None),
        ("GET", "/usage/events", None),
    ]:
        assert error_of(attacker.call(method, tenant_id, target, body)) == DENIED, target
        response = attacker.client.request(
            method, f"/api/v1{target}", json=body, headers={"X-Tenant-ID": tenant_id}
        )
        assert error_of(response) == (401, "NOT_AUTHENTICATED"), target
    own_tenant = attacker.get("/tenants").json()["items"][0]["id"]
    for method in ("GET", "DELETE"):
        response = attacker.call(method, own_tenant, path)
        assert error_of(response) == (404, "CONVERSATION_NOT_FOUND")
    assert victim.call("GET", tenant_id, path).status_code == 200


def test_workflows_refuse_outsiders(victim: ApiUser, attacker: ApiUser, database: Database) -> None:
    org = open_workflow_org(database, victim, "victim-org")
    integration_id, run_id = org.connect(), org.request(victim)
    body = {"action": "report_problem", "input": FORM, "idempotency_key": str(uuid4())}
    run, connection = f"/workflow-runs/{run_id}", f"/integrations/{integration_id}"
    github = {"provider": "github", "repository": "a/b", "token": "github_pat_" + "x" * 30}
    steps = [f"{run}/{step}" for step in ("approve", "reject", "cancel", "check")]
    for method, target, data in [
        ("GET", "/workflows", None),
        ("PATCH", "/workflows/report_problem", {"admins_can_approve": True}),
        ("POST", "/workflows/report_problem/draft", {"text": "It is broken."}),
        ("POST", "/workflow-runs", body),
        ("GET", "/workflow-runs?view=all", None),
        ("GET", run, None),
        *[("POST", step, None) for step in steps],
        ("GET", "/integrations", None),
        ("POST", "/integrations", {"provider": "fake"}),
        ("POST", "/integrations", github),
        ("PUT", f"{connection}/token", {"token": github["token"]}),
        ("DELETE", connection, None),
    ]:
        assert error_of(attacker.call(method, org.tenant_id, target, data)) == DENIED, target
        response = attacker.client.request(
            method, f"/api/v1{target}", json=data, headers={"X-Tenant-ID": org.tenant_id}
        )
        assert error_of(response) == (401, "NOT_AUTHENTICATED"), target

    # Naming another organization's rows from inside one's own.
    own = attacker.get("/tenants").json()["items"][0]["id"]
    for method, target in [("GET", run), *[("POST", step) for step in steps]]:
        assert error_of(attacker.call(method, own, target)) == (404, "RUN_NOT_FOUND"), target
    missing = (404, "INTEGRATION_NOT_FOUND")
    assert error_of(attacker.call("DELETE", own, connection)) == missing
    replacement = attacker.call("PUT", own, f"{connection}/token", {"token": github["token"]})
    assert error_of(replacement) == missing
    settings = {"integration_id": integration_id}
    response = attacker.call("PATCH", own, "/workflows/report_problem", settings)
    assert error_of(response) == missing
    assert attacker.call("GET", own, "/workflow-runs?view=all").json()["total"] == 0
    assert org.state(run_id) == ("waiting", None)


def test_documents_need_login_and_a_valid_tenant_header(
    client: TestClient, attacker: ApiUser
) -> None:
    tenant = {"X-Tenant-ID": str(uuid4())}
    for method in ("GET", "POST"):
        response = client.request(method, "/api/v1/documents", headers=tenant)
        assert error_of(response) == (401, "NOT_AUTHENTICATED")
    assert error_of(attacker.get("/documents")) == (422, "VALIDATION_ERROR")
    assert error_of(attacker.documents("GET", "not-an-id")) == (422, "VALIDATION_ERROR")
