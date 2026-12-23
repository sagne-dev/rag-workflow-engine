"""Requesting, approving and configuring actions through the API."""

from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.integrations.connector import TicketConnector
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.audit.service import AuditAction
from app.modules.tenants.repository import lock_tenant
from tests.api_client import ApiUser, audit_events, error_of
from tests.workflow_org import FORM, WorkflowOrg, open_workflow_org

pytestmark = pytest.mark.integration
DENIED = (403, "PERMISSION_DENIED")
MOVED_ON = (409, "RUN_STATUS_CHANGED")


@pytest.fixture
def org(client: TestClient, database: Database) -> WorkflowOrg:
    org = open_workflow_org(database, ApiUser(client, "owner"))
    org.connect()
    return org


def _published(org: WorkflowOrg) -> list[tuple[UUID, UUID]]:
    runs: list[tuple[UUID, UUID]] = org.owner.client.app.state.job_publisher.published_runs  # type: ignore[attr-defined]
    return runs


def test_a_request_waits_until_someone_else_approves(org: WorkflowOrg) -> None:
    member = org.join("member", Role.MEMBER)
    response = org.submit(member)
    body = response.json()
    assert (response.status_code, body["status"], body["approval_required"]) == (
        202,
        "waiting",
        True,
    )
    assert body["ticket"]["title"] == FORM["title"]
    assert body["destination"] == {"provider": "fake", "target": "practice"}
    assert body["requested_by"] == {"id": member.id, "name": "Member"}
    assert (body["allowed"], body["decided_by"]) == (["cancel"], None)

    assert org.get(body["id"])["allowed"] == ["approve", "reject"]
    approved = org.step(org.owner, body["id"], "approve").json()
    assert (approved["status"], approved["allowed"]) == ("queued", [])
    assert approved["decided_by"]["id"] == org.owner.id
    assert _published(org)[-1] == (UUID(org.tenant_id), UUID(body["id"]))
    assert [(event.action, str(event.actor_user_id)) for event in _run_events(org)] == [
        ("workflow_run.requested", member.id),
        ("workflow_run.approved", org.owner.id),
    ]


def _run_events(org: WorkflowOrg) -> list[AuditEvent]:
    events = audit_events(org.database, org.tenant_id)
    return [event for event in events if event.resource_type == "workflow_run"]


@pytest.mark.parametrize("step", ["approve", "reject"])
def test_nobody_decides_about_their_own_request(org: WorkflowOrg, step: str) -> None:
    org.join("second-owner", Role.OWNER)
    run_id = org.request(org.owner)
    assert error_of(org.step(org.owner, run_id, step)) == (403, "OWN_REQUEST")
    assert org.state(run_id) == ("waiting", None)


def test_who_may_approve(org: WorkflowOrg) -> None:
    requester = org.join("requester", Role.MEMBER)
    member, viewer = org.join("member", Role.MEMBER), org.join("viewer", Role.VIEWER)
    admin = org.join("admin", Role.ADMIN)
    run_id = org.request(requester)
    for step in ("approve", "reject"):
        assert error_of(org.step(member, run_id, step)) == (404, "RUN_NOT_FOUND")
        assert error_of(org.step(viewer, run_id, step)) == DENIED
        assert error_of(org.step(admin, run_id, step)) == DENIED
    assert org.get(run_id, admin)["allowed"] == []

    assert org.configure(admins_can_approve=True).status_code == 200
    assert org.get(run_id, admin)["allowed"] == ["approve", "reject"]
    assert org.step(admin, run_id, "approve").json()["status"] == "queued"


def test_rejecting_and_cancelling_are_final(org: WorkflowOrg) -> None:
    member = org.join("member", Role.MEMBER)
    rejected, cancelled = org.request(member), org.request(member)
    assert org.step(org.owner, rejected, "reject").json()["status"] == "rejected"
    assert error_of(org.step(org.owner, cancelled, "cancel")) == DENIED
    assert org.step(member, cancelled, "cancel").json()["status"] == "cancelled"
    for run_id in (rejected, cancelled):
        for user, step in [(org.owner, "approve"), (org.owner, "reject"), (member, "cancel")]:
            assert error_of(org.step(user, run_id, step)) == MOVED_ON
        assert error_of(org.step(org.owner, run_id, "check")) == MOVED_ON
        org.run_when_due(run_id)
    assert org.tickets.calls == []


def test_lists_show_what_each_person_may_see(org: WorkflowOrg) -> None:
    member, other = org.join("member", Role.MEMBER), org.join("other", Role.MEMBER)
    viewer, admin = org.join("viewer", Role.VIEWER), org.join("admin", Role.ADMIN)
    mine, own = org.request(member), org.request(org.owner)

    def listed(user: ApiUser, view: str) -> list[str]:
        response = user.call("GET", org.tenant_id, f"/workflow-runs?view={view}")
        assert response.status_code == 200, response.text
        assert response.json()["total"] == len(response.json()["items"])
        return [item["id"] for item in response.json()["items"]]

    assert (listed(member, "mine"), listed(other, "mine")) == ([mine], [])
    assert listed(org.owner, "all") == listed(admin, "all") == [own, mine]
    assert listed(org.owner, "to_decide") == [mine]
    assert listed(admin, "to_decide") == []
    org.configure(admins_can_approve=True)
    assert listed(admin, "to_decide") == [own, mine]
    org.step(org.owner, mine, "approve")
    assert listed(org.owner, "to_decide") == []

    for user, view in [(member, "all"), (member, "to_decide"), (viewer, "mine")]:
        path = f"/workflow-runs?view={view}"
        assert error_of(user.call("GET", org.tenant_id, path)) == DENIED
    path = f"/workflow-runs/{mine}"
    assert error_of(other.call("GET", org.tenant_id, path)) == (404, "RUN_NOT_FOUND")
    assert error_of(viewer.call("GET", org.tenant_id, path)) == DENIED
    assert error_of(org.submit(viewer)) == DENIED


def test_the_same_form_makes_one_request(org: WorkflowOrg) -> None:
    member, other, key = org.join("member", Role.MEMBER), org.join("other", Role.MEMBER), uuid4()
    first, again = org.submit(member, key), org.submit(member, key)
    assert (first.status_code, again.status_code) == (202, 202)
    assert first.json()["id"] == again.json()["id"]
    reused = org.submit(member, key, title="Something else")
    assert error_of(reused) == (409, "IDEMPOTENCY_KEY_REUSED")
    # Another person's key says nothing about this one's.
    assert org.submit(other, key).json()["id"] != first.json()["id"]
    assert len(org.rows()) == 2
    assert len(_run_events(org)) == 2


def test_the_same_form_arriving_many_times_at_once(org: WorkflowOrg) -> None:
    member, key = org.join("member", Role.MEMBER), uuid4()
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: org.submit(member, key), range(6)))
    assert {response.status_code for response in responses} == {202}
    assert len({response.json()["id"] for response in responses}) == 1
    assert len(org.rows()) == 1


def test_only_one_of_several_simultaneous_decisions_counts(org: WorkflowOrg) -> None:
    member, second = org.join("member", Role.MEMBER), org.join("second", Role.OWNER)
    run_id = org.request(member)
    decisions = [(org.owner, "approve"), (second, "reject"), (member, "cancel")] * 2
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda item: org.step(item[0], run_id, item[1]), decisions))
    assert sorted(response.status_code for response in responses) == [200, *[409] * 5]
    assert len(_run_events(org)) == 2


def test_a_locked_organization_does_not_hold_up_audit_events(org: WorkflowOrg) -> None:
    """Otherwise approving and withdrawing at the same moment block each other."""
    tenant_id, user_id = UUID(org.tenant_id), UUID(org.owner.id)
    with org.database.transaction() as deciding, org.database.transaction() as withdrawing:
        set_tenant_context(deciding, tenant_id)
        set_tenant_context(withdrawing, tenant_id)
        lock_tenant(deciding, tenant_id)
        withdrawing.execute(text("SET LOCAL lock_timeout = '2s'"))
        audit.record_for(
            withdrawing, tenant_id, user_id, AuditAction.WORKFLOW_CANCELLED, uuid4(), None
        )


def test_an_unsuitable_form_names_the_field(org: WorkflowOrg) -> None:
    response = org.submit(org.owner, title="", description="hidden \u202e text")
    assert error_of(response) == (422, "VALIDATION_ERROR")
    fields = [item["field"] for item in response.json()["error"]["details"]]
    assert fields == ["body.input.title", "body.input.description"]
    assert "hidden" not in response.text
    unknown = {"action": "delete_everything", "input": {}, "idempotency_key": str(uuid4())}
    response = org.owner.call("POST", org.tenant_id, "/workflow-runs", unknown)
    assert error_of(response) == (422, "VALIDATION_ERROR")


def test_an_action_without_a_connection_is_off(org: WorkflowOrg) -> None:
    org.configure(integration_id=None)
    [action] = org.owner.call("GET", org.tenant_id, "/workflows").json()
    assert (action["key"], action["destination"]) == ("report_problem", None)
    assert error_of(org.submit(org.owner)) == (409, "ACTION_OFF")


def test_removing_a_connection_switches_its_actions_off(org: WorkflowOrg) -> None:
    member = org.join("member", Role.MEMBER)
    run_id = org.request(member)
    [connection] = org.owner.call("GET", org.tenant_id, "/integrations").json()["items"]
    path = f"/integrations/{connection['id']}"
    assert org.owner.call("DELETE", org.tenant_id, path).status_code == 204
    assert error_of(org.owner.call("DELETE", org.tenant_id, path)) == (404, "INTEGRATION_NOT_FOUND")
    assert error_of(org.submit(member)) == (409, "ACTION_OFF")
    # The old request stays readable, but can only be rejected.
    assert org.get(run_id)["destination"]["target"] == "practice"
    assert error_of(org.step(org.owner, run_id, "approve")) == (409, "DESTINATION_CHANGED")
    assert org.step(org.owner, run_id, "reject").status_code == 200


def test_a_single_owner_can_do_without_approval(org: WorkflowOrg) -> None:
    assert org.get(org.request(org.owner))["status"] == "waiting"
    assert org.configure(approval_required=False).json()["approval_required"] is False
    run = org.get(org.request(org.owner))
    assert (run["status"], run["approval_required"]) == ("queued", False)
    [event] = [
        event
        for event in audit_events(org.database, org.tenant_id)
        if event.details.get("approval_required")
    ]
    assert (event.action, event.details) == (
        "workflow_settings.updated",
        {"approval_required": "false"},
    )


def test_approval_is_needed_again_as_soon_as_someone_joins(org: WorkflowOrg) -> None:
    org.configure(approval_required=False)
    org.join("member", Role.MEMBER)
    [action] = org.owner.call("GET", org.tenant_id, "/workflows").json()
    assert action["approval_required"] is True
    assert org.get(org.request(org.owner))["status"] == "waiting"


def test_with_several_members_approval_cannot_be_switched_off(org: WorkflowOrg) -> None:
    org.join("member", Role.MEMBER)
    assert error_of(org.configure(approval_required=False)) == (409, "APPROVAL_NEEDED")
    assert org.rows() == []


def test_who_may_configure(org: WorkflowOrg) -> None:
    member, admin = org.join("member", Role.MEMBER), org.join("admin", Role.ADMIN)
    [connection] = org.owner.call("GET", org.tenant_id, "/integrations").json()["items"]
    path = f"/integrations/{connection['id']}"
    for method, target, body in [
        ("GET", "/integrations", None),
        ("POST", "/integrations", {"provider": "fake"}),
        ("DELETE", path, None),
        ("PATCH", "/workflows/report_problem", {"integration_id": None}),
    ]:
        assert error_of(member.call(method, org.tenant_id, target, body)) == DENIED, target
    # An admin may choose the connection, but not make themselves an approver.
    assert org.configure(admin, integration_id=None).status_code == 200
    assert org.configure(admin, integration_id=connection["id"]).status_code == 200
    assert error_of(org.configure(admin, admins_can_approve=True)) == DENIED
    assert error_of(org.configure(admin, approval_required=False)) == DENIED
    assert org.configure(admin, admins_can_approve=False).status_code == 200  # No change.


def test_connections_are_checked(org: WorkflowOrg) -> None:
    again = org.owner.call("POST", org.tenant_id, "/integrations", {"provider": "fake"})
    assert error_of(again) == (409, "INTEGRATION_EXISTS")
    stray = org.configure(integration_id=str(uuid4()))
    assert error_of(stray) == (404, "INTEGRATION_NOT_FOUND")
    listed = org.owner.call("GET", org.tenant_id, "/integrations").json()
    assert "fake" in listed["available_providers"]
    assert set(listed["items"][0]) == {"id", "provider", "target", "created_at"}


def test_practice_connections_can_be_forbidden(org: WorkflowOrg) -> None:
    setup = org.owner.client.app.state.connection_setup  # type: ignore[attr-defined]
    object.__setattr__(setup, "maker", TicketConnector(fake_enabled=False))
    response = org.owner.call("POST", org.tenant_id, "/integrations", {"provider": "fake"})
    assert error_of(response) == (422, "PROVIDER_NOT_AVAILABLE")


def test_requests_are_limited(org: WorkflowOrg) -> None:
    limits = org.owner.client.app.state.workflow_limits  # type: ignore[attr-defined]
    object.__setattr__(limits, "requests_per_minute_per_user", 0)
    assert error_of(org.submit(org.owner)) == (429, "RATE_LIMITED")
    assert org.rows() == []
