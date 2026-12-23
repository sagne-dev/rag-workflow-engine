"""Connecting a GitHub repository, with a stand-in for GitHub."""

import logging
import time
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select, update

from app.core.permissions import Role
from app.infrastructure.crypto.token_cipher import TokenCipher
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.integrations.connector import GitHubAccess, TicketConnector
from app.infrastructure.integrations.github_issues import github_client
from app.modules.integrations.models import Integration
from app.modules.workflows.runner import WorkflowRunner
from tests.api_client import ApiUser, add_member, audit_events, error_of
from tests.fake_github import REPOSITORY, TOKEN, FakeGitHub
from tests.workflow_org import WorkflowOrg, open_workflow_org

pytestmark = pytest.mark.integration
NEW_TOKEN = "github_pat_" + "n3w" * 10


@pytest.fixture
def github(client: TestClient) -> FakeGitHub:
    github = FakeGitHub()
    setup = client.app.state.connection_setup  # type: ignore[attr-defined]
    object.__setattr__(setup, "maker", _connector(github))
    return github


@pytest.fixture
def org(client: TestClient, database: Database, github: FakeGitHub) -> WorkflowOrg:
    return open_workflow_org(database, ApiUser(client, "owner"))


def _connector(github: FakeGitHub, key: bytes = bytes(32)) -> TicketConnector:
    access = GitHubAccess(github_client(github.transport), TokenCipher(key))
    return TicketConnector(fake_enabled=True, github=access)


def _connect(org: WorkflowOrg, user: ApiUser | None = None, **changes: object) -> Response:
    body = {"provider": "github", "repository": REPOSITORY.lower(), "token": TOKEN, **changes}
    return (user or org.owner).call("POST", org.tenant_id, "/integrations", body)


def _stored(org: WorkflowOrg) -> list[Integration]:
    with org.database.transaction() as session:
        set_tenant_context(session, UUID(org.tenant_id))
        return list(session.scalars(select(Integration)))


def _ready(org: WorkflowOrg) -> str:
    """Connect GitHub, switch the action on and approve one request."""
    integration_id = _connect(org).json()["id"]
    assert org.configure(integration_id=integration_id).status_code == 200
    return org.approved(org.join("member", Role.MEMBER))


def _run(org: WorkflowOrg, run_id: str, connector: TicketConnector) -> None:
    org.make_due(run_id)
    runner = WorkflowRunner(org.database, connector, pause=lambda _: None)
    runner.process(UUID(org.tenant_id), UUID(run_id))


def test_connecting_a_repository(
    org: WorkflowOrg, github: FakeGitHub, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    response = _connect(org)
    assert response.status_code == 201, response.text
    assert response.json()["target"] == REPOSITORY  # As GitHub writes it.
    assert github.calls == ["GET tickets", "GET issues"]  # Nothing is created.

    listed = org.owner.call("GET", org.tenant_id, "/integrations")
    assert listed.json()["available_providers"] == ["github", "fake"]
    [stored] = _stored(org)
    assert stored.encrypted_token is not None
    assert TOKEN.encode() not in stored.encrypted_token
    [event] = [e for e in audit_events(org.database, org.tenant_id) if "integration" in e.action]
    assert event.details == {"provider": "github"}
    assert TOKEN not in response.text + listed.text + caplog.text

    assert error_of(_connect(org, repository=REPOSITORY)) == (409, "INTEGRATION_EXISTS")


def test_a_connection_that_does_not_work_is_not_saved(
    org: WorkflowOrg, github: FakeGitHub, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    wrong = _connect(org, token=NEW_TOKEN)
    assert error_of(wrong) == (422, "TOKEN_REFUSED")
    assert NEW_TOKEN not in wrong.text + caplog.text
    github.reply("GET issues", 403)
    assert error_of(_connect(org)) == (422, "TOKEN_NOT_ALLOWED")
    github.repository["private"] = False
    assert error_of(_connect(org)) == (422, "REPOSITORY_PUBLIC")
    github.fail("GET tickets", httpx2.ReadTimeout)
    assert error_of(_connect(org)) == (503, "PROVIDER_NO_ANSWER")
    assert _stored(org) == []


@pytest.mark.parametrize(
    "change",
    [
        {"repository": "acme"},
        {"repository": "acme/.."},
        {"repository": "acme/a/b"},
        {"repository": "acme/a?b"},
        {"repository": "../acme"},
        {"repository": "acme/tickets\n"},
        {"token": "ghp_" + "a" * 36},
        {"token": TOKEN + "\r\nX-Other: 1"},
        {"token": ""},
        {"provider": "gitlab"},
        {"url": "https://elsewhere.test"},
    ],
)
def test_unsuitable_input_never_reaches_github(
    org: WorkflowOrg, github: FakeGitHub, change: dict[str, Any]
) -> None:
    response = _connect(org, **change)
    assert error_of(response) == (422, "VALIDATION_ERROR")
    assert TOKEN not in response.text
    assert github.requests == []


def test_only_owners_and_admins_may_connect(org: WorkflowOrg, github: FakeGitHub) -> None:
    made = _connect(org, org.join("admin", Role.ADMIN)).json()
    path, before = f"/integrations/{made['id']}/token", len(github.requests)
    member = org.join("member", Role.MEMBER)
    denied = (403, "PERMISSION_DENIED")
    assert error_of(_connect(org, member)) == denied
    assert error_of(member.call("PUT", org.tenant_id, path, {"token": TOKEN})) == denied
    assert len(github.requests) == before


def test_someone_removed_meanwhile_connects_nothing(org: WorkflowOrg, github: FakeGitHub) -> None:
    admin = ApiUser(org.owner.client, "admin")
    add_member(org.database, org.tenant_id, admin, Role.ADMIN)
    admin_id = admin.id

    def remove(_: httpx2.Request) -> httpx2.Response:
        path = f"/tenants/{org.tenant_id}/members/{admin_id}"
        assert org.owner.delete(path).status_code == 204
        return httpx2.Response(200, json=[])

    github.instead["GET issues"] = remove
    assert error_of(_connect(org, admin)) == (403, "TENANT_ACCESS_DENIED")
    assert _stored(org) == []


def test_replacing_a_token(org: WorkflowOrg, github: FakeGitHub) -> None:
    path = f"/integrations/{_connect(org).json()['id']}/token"
    [before] = _stored(org)
    refused = org.owner.call("PUT", org.tenant_id, path, {"token": NEW_TOKEN})
    assert error_of(refused) == (422, "TOKEN_REFUSED")
    assert _stored(org)[0].encrypted_token == before.encrypted_token

    assert org.owner.call("PUT", org.tenant_id, path, {"token": TOKEN}).status_code == 204
    assert _stored(org)[0].encrypted_token != before.encrypted_token
    actions = [event.action for event in audit_events(org.database, org.tenant_id)]
    assert "integration.token_replaced" in actions

    unknown = f"/integrations/{uuid4()}/token"
    missing = org.owner.call("PUT", org.tenant_id, unknown, {"token": TOKEN})
    assert error_of(missing) == (404, "INTEGRATION_NOT_FOUND")
    practice = org.owner.call("POST", org.tenant_id, "/integrations", {"provider": "fake"}).json()
    practice_path = f"/integrations/{practice['id']}/token"
    response = org.owner.call("PUT", org.tenant_id, practice_path, {"token": TOKEN})
    assert error_of(response) == (422, "PROVIDER_NOT_AVAILABLE")


def test_attempts_are_limited(org: WorkflowOrg, monkeypatch: pytest.MonkeyPatch) -> None:
    # Limits count per clock minute, and the next one could begin halfway through.
    now = time.time()
    clock = SimpleNamespace(time=lambda: now)
    monkeypatch.setattr("app.infrastructure.queue.rate_limit.time", clock)
    statuses = [_connect(org, token=NEW_TOKEN).status_code for _ in range(11)]
    assert statuses == [422] * 10 + [429]


def test_an_approved_request_becomes_an_issue(org: WorkflowOrg, github: FakeGitHub) -> None:
    run_id = _ready(org)
    _run(org, run_id, _connector(github))
    body = org.get(run_id)
    assert (body["status"], body["external_id"]) == ("succeeded", "#1")
    assert body["external_url"] == f"https://github.com/{REPOSITORY}/issues/1"
    assert f"request:{run_id}" in github.issues[0]["body"]


def test_a_lost_answer_does_not_create_a_second_issue(org: WorkflowOrg, github: FakeGitHub) -> None:
    run_id = _ready(org)

    def create_then_vanish(request: httpx2.Request) -> httpx2.Response:
        del github.instead["POST issues"]
        github._answer(request)
        raise httpx2.ReadTimeout("no answer")

    github.instead["POST issues"] = create_then_vanish
    _run(org, run_id, _connector(github))
    assert org.state(run_id) == ("queued", None)
    _run(org, run_id, _connector(github))
    assert org.state(run_id) == ("succeeded", None)
    assert len(github.issues) == 1


def test_a_repository_made_public_receives_nothing(org: WorkflowOrg, github: FakeGitHub) -> None:
    run_id = _ready(org)
    github.repository["private"] = False
    _run(org, run_id, _connector(github))
    assert org.state(run_id) == ("failed", "REPOSITORY_PUBLIC")
    assert github.issues == []


def test_a_token_that_cannot_be_decrypted(org: WorkflowOrg, github: FakeGitHub) -> None:
    run_id = _ready(org)
    _run(org, run_id, _connector(github, key=bytes(range(32))))
    assert org.state(run_id) == ("failed", "TOKEN_UNREADABLE")
    assert github.issues == []


def test_a_token_copied_from_another_organization_is_useless(
    org: WorkflowOrg, github: FakeGitHub, client: TestClient
) -> None:
    run_id = _ready(org)
    other = open_workflow_org(org.database, ApiUser(client, "other"), "other")
    assert _connect(other).status_code == 201
    [stolen] = _stored(other)
    with org.database.transaction() as session:
        set_tenant_context(session, UUID(org.tenant_id))
        session.execute(update(Integration).values(encrypted_token=stolen.encrypted_token))
    _run(org, run_id, _connector(github))
    assert org.state(run_id) == ("failed", "TOKEN_UNREADABLE")
