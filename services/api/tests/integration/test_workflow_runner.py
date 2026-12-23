"""Sending approved requests: exactly once, even when something breaks midway."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, update

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.integrations.connector import TicketConnector
from app.modules.integrations.tickets import (
    TicketRefusedError,
    TicketSystemBusyError,
    TicketSystemUnreachableError,
)
from app.modules.workflows.models import WorkflowJob, WorkflowRun
from app.modules.workflows.runner import MAX_ATTEMPTS, WorkflowRunner
from tests.api_client import ApiUser, audit_events
from tests.workflow_org import FORM, WorkflowOrg, open_workflow_org

pytestmark = pytest.mark.integration


class _CrashError(BaseException):
    """The process dies: nothing after this point is executed."""


@pytest.fixture
def org(client: TestClient, database: Database) -> WorkflowOrg:
    org = open_workflow_org(database, ApiUser(client, "owner"))
    org.connect()
    return org


@pytest.fixture
def member(org: WorkflowOrg) -> ApiUser:
    return org.join("member", Role.MEMBER)


def _raise(error: BaseException) -> None:
    raise error


def test_an_approved_request_becomes_one_ticket(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.run(run_id)
    run = org.get(run_id, member)
    assert (run["status"], run["external_id"]) == ("succeeded", "1")
    assert run["external_url"] == "https://tickets.test/1"
    assert run["finished_at"] is not None
    [ticket] = org.tickets.tickets.values()
    assert ticket.title == FORM["title"]
    assert org.job() is None
    org.run(run_id)  # A repeated message changes nothing.
    assert org.tickets.calls == ["create"]
    last = audit_events(org.database, org.tenant_id)[-1]
    assert (last.action, str(last.actor_user_id)) == ("workflow_run.succeeded", member.id)


def test_nothing_is_sent_before_approval(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.request(member)
    org.run(run_id)
    assert (org.state(run_id), org.tickets.calls) == (("waiting", None), [])


def test_requests_expire(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.request(member)
    job = org.job()
    assert job is not None
    assert timedelta(days=6, hours=23) < job[1] <= timedelta(days=7, minutes=1)
    org.run_when_due(run_id)
    assert (org.state(run_id), org.job()) == (("expired", None), None)
    assert org.step(org.owner, run_id, "approve").status_code == 409
    assert audit_events(org.database, org.tenant_id)[-1].action == "workflow_run.expired"
    assert org.tickets.calls == []


def test_several_workers_at_once_send_one_ticket(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda _: org.run(run_id), range(6)))
    assert org.tickets.calls == ["create"]
    assert org.state(run_id) == ("succeeded", None)


def test_a_crash_after_sending_does_not_send_twice(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.after = lambda: _raise(_CrashError())
    with pytest.raises(_CrashError):
        org.run(run_id)
    assert org.state(run_id) == ("running", None)
    org.run(run_id)  # Too early: the dead run's claim still holds.
    assert org.tickets.calls == ["create"]
    org.run_when_due(run_id)
    assert org.tickets.calls == ["create", "find"]
    assert len(org.tickets.tickets) == 1
    assert org.state(run_id) == ("succeeded", None)


def test_a_crash_before_sending_still_sends(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.before = lambda: _raise(_CrashError())
    with pytest.raises(_CrashError):
        org.run(run_id)
    org.tickets.before = None
    org.run_when_due(run_id)
    assert org.tickets.calls == ["create", "find", "create"]
    assert len(org.tickets.tickets) == 1


def test_a_lost_answer_leads_to_a_look_after_a_minute(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.after = lambda: _raise(TicketSystemUnreachableError())
    org.run(run_id)
    job = org.job()
    assert job is not None
    assert job[1] > timedelta(seconds=55)
    assert org.state(run_id) == ("queued", None)
    org.run_when_due(run_id)
    assert (org.tickets.calls, org.state(run_id)) == (["create", "find"], ("succeeded", None))


def test_an_answer_that_never_comes_is_unclear(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.after = lambda: _raise(TicketSystemUnreachableError())
    org.tickets.looking = lambda: _raise(TicketSystemUnreachableError())
    org.run(run_id)
    for _ in range(MAX_ATTEMPTS + 2):
        org.run_when_due(run_id)
    assert org.tickets.calls == ["create", *["find"] * (MAX_ATTEMPTS - 1)]
    assert (org.state(run_id), org.job()) == (("unclear", "NO_ANSWER"), None)
    assert org.get(run_id)["allowed"] == ["check"]
    assert org.get(run_id, member)["allowed"] == []
    assert org.step(member, run_id, "check").status_code == 403

    org.tickets.looking = None
    assert org.step(org.owner, run_id, "check").json()["status"] == "queued"
    org.run(run_id)
    assert org.state(run_id) == ("succeeded", None)
    assert len(org.tickets.tickets) == 1


def test_a_refused_look_is_unclear_and_not_a_failure(org: WorkflowOrg, member: ApiUser) -> None:
    """For example because the token was withdrawn right after sending."""
    run_id = org.approved(member)
    org.tickets.after = lambda: _raise(TicketSystemUnreachableError())
    org.tickets.looking = lambda: _raise(TicketRefusedError("TOKEN_REFUSED"))
    org.run(run_id)
    org.run_when_due(run_id)
    assert org.state(run_id) == ("unclear", "TOKEN_REFUSED")


def test_a_connection_removed_after_sending_is_unclear(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.after = lambda: _raise(TicketSystemUnreachableError())
    org.run(run_id)
    [connection] = org.owner.call("GET", org.tenant_id, "/integrations").json()["items"]
    org.owner.call("DELETE", org.tenant_id, f"/integrations/{connection['id']}")
    org.run_when_due(run_id)
    assert org.state(run_id) == ("unclear", "CONNECTION_REMOVED")


def test_a_refusal_is_final(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.tickets.before = lambda: _raise(TicketRefusedError("REPOSITORY_PUBLIC"))
    org.run(run_id)
    assert (org.state(run_id), org.job()) == (("failed", "REPOSITORY_PUBLIC"), None)


def test_a_busy_system_is_left_alone_as_long_as_it_asks(org: WorkflowOrg, member: ApiUser) -> None:
    first, second = org.approved(member), org.approved(member)
    org.tickets.before = lambda: _raise(TicketSystemBusyError(600))
    org.run(first)
    [run] = [row for row in org.rows() if str(row.id) == first]
    assert run.sent_at is None  # Nothing was created, so there is nothing to look for.
    org.tickets.before = None
    org.run(second)  # Another request on the same connection waits as well.
    assert org.tickets.calls == ["create"]
    assert (org.state(first), org.state(second)) == (("queued", None), ("queued", None))
    org.make_due(first)
    org.run(first)
    org.run(second)
    assert (org.state(first), org.state(second)) == (("succeeded", None), ("succeeded", None))
    assert "find" not in org.tickets.calls


def test_requests_on_one_connection_keep_their_distance(org: WorkflowOrg, member: ApiUser) -> None:
    runs = [org.approved(member) for _ in range(3)]
    waits: list[float] = []
    for run_id in runs:
        runner = WorkflowRunner(org.database, org.tickets, pause=waits.append)
        runner.process(UUID(org.tenant_id), UUID(run_id))
    assert waits[0] < 0.01  # The database reads its clock twice, so not exactly 0.
    assert 0 < waits[1] <= 1
    assert waits[1] < waits[2] <= 2


def test_a_system_that_never_answers_before_sending_fails(
    org: WorkflowOrg, member: ApiUser
) -> None:
    run_id = org.approved(member)
    org.tickets.before = lambda: _raise(TicketSystemBusyError(1))
    for _ in range(MAX_ATTEMPTS + 1):
        org.run_when_due(run_id)
    assert (org.state(run_id), org.job()) == (("failed", "NO_ANSWER"), None)


@pytest.mark.parametrize(("was_sent", "outcome"), [(True, "unclear"), (False, "failed")])
def test_a_request_that_keeps_killing_workers_is_given_up(
    org: WorkflowOrg, member: ApiUser, was_sent: bool, outcome: str
) -> None:
    run_id = org.approved(member)
    with org.database.transaction() as session:
        set_tenant_context(session, UUID(org.tenant_id))
        session.execute(update(WorkflowJob).values(attempts=MAX_ATTEMPTS))
        if was_sent:
            session.execute(update(WorkflowRun).values(sent_at=func.now()))
    org.run(run_id)
    assert org.state(run_id) == (outcome, "NO_ANSWER")
    assert org.tickets.calls == []


def test_a_requester_who_left_is_checked_just_before_sending(
    org: WorkflowOrg, member: ApiUser
) -> None:
    run_id = org.approved(member)
    org.owner.delete(f"/tenants/{org.tenant_id}/members/{member.id}")
    org.run(run_id)
    assert org.state(run_id) == ("failed", "REQUESTER_NOT_ALLOWED")
    assert org.tickets.calls == []
    assert org.get(run_id)["requested_by"] == {"id": member.id, "name": None}


def test_a_requester_who_became_a_viewer_is_refused(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.owner.patch(f"/tenants/{org.tenant_id}/members/{member.id}", {"role": "viewer"})
    org.run(run_id)
    assert (org.state(run_id)[1], org.tickets.calls) == ("REQUESTER_NOT_ALLOWED", [])


def test_a_changed_destination_is_refused(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    org.configure(integration_id=None)
    org.run(run_id)
    assert org.state(run_id) == ("failed", "DESTINATION_CHANGED")
    assert org.tickets.calls == []


def test_errors_are_logged_without_their_message(
    org: WorkflowOrg, member: ApiUser, caplog: pytest.LogCaptureFixture
) -> None:
    run_id = org.approved(member)
    org.tickets.before = lambda: _raise(ValueError("token abc123"))
    caplog.set_level(logging.DEBUG)
    org.run(run_id)
    assert org.state(run_id) == ("queued", None)
    assert "Job will be retried" in caplog.text
    assert "abc123" not in str([record.__dict__ for record in caplog.records])


def test_the_practice_connection_sends_nothing(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    runner = WorkflowRunner(org.database, TicketConnector(fake_enabled=True))
    runner.process(UUID(org.tenant_id), UUID(run_id))
    run = org.get(run_id)
    assert (run["status"], run["external_url"]) == ("succeeded", None)
    assert run["external_id"].startswith("TEST-")


def test_a_provider_that_is_switched_off_is_refused(org: WorkflowOrg, member: ApiUser) -> None:
    run_id = org.approved(member)
    runner = WorkflowRunner(org.database, TicketConnector(fake_enabled=False))
    runner.process(UUID(org.tenant_id), UUID(run_id))
    assert org.state(run_id) == ("failed", "PROVIDER_NOT_AVAILABLE")


def test_the_dispatcher_sends_due_requests(
    org: WorkflowOrg, member: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.infrastructure.queue.publisher import CeleryJobPublisher
    from app.workers import tasks  # Reads settings on import.

    org.request(member)  # Waiting for approval, so not due.
    due = org.approved(member)
    sent: list[tuple[UUID, UUID]] = []
    monkeypatch.setattr(tasks, "_database", lambda: org.database)
    monkeypatch.setattr(CeleryJobPublisher, "publish_run", lambda _, *ids: sent.append(ids))
    tasks.dispatch_runs()
    assert sent == [(UUID(org.tenant_id), UUID(due))]
