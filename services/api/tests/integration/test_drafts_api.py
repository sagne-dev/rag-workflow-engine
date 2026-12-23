"""AI fills in a form, and nothing more."""

import logging
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.llm.chat import ChatReplyUnusableError, ChatUnavailableError
from app.modules.llm.slots import ModelSlots
from app.modules.usage.models import UsageRecord
from tests.api_client import ApiUser, audit_events, error_of
from tests.scripted_chat import Reply, ScriptedChat
from tests.workflow_org import WorkflowOrg, open_workflow_org

pytestmark = pytest.mark.integration
TEXT = "The front door has been stuck since Monday, this is urgent!"
GOOD = {"title": "Front door stuck", "description": "Stuck since Monday.", "priority": "high"}


@pytest.fixture
def org(client: TestClient, database: Database) -> WorkflowOrg:
    org = open_workflow_org(database, ApiUser(client, "owner"))
    org.connect()
    return org


def _script(
    org: WorkflowOrg, *replies: Reply | Callable[[], Reply], **changes: object
) -> ScriptedChat:
    chat = ScriptedChat(replies)
    state = org.owner.client.app.state  # type: ignore[attr-defined]
    state.drafter = replace(state.drafter, **{"chat": chat, **changes})
    return chat


def _draft(org: WorkflowOrg, user: ApiUser | None = None, text: str = TEXT) -> Response:
    path = "/workflows/report_problem/draft"
    return (user or org.owner).call("POST", org.tenant_id, path, {"text": text})


def _usage(org: WorkflowOrg) -> list[tuple[str, int, int]]:
    with org.database.transaction() as session:
        set_tenant_context(session, UUID(org.tenant_id))
        rows = session.scalars(select(UsageRecord))
        return [(row.operation, row.input_tokens, row.output_tokens) for row in rows]


def test_a_member_gets_a_filled_in_form_and_sends_it(org: WorkflowOrg) -> None:
    member = org.join("member", Role.MEMBER)
    chat = _script(org, GOOD)
    events = len(audit_events(org.database, org.tenant_id))
    response = _draft(org, member)
    assert (response.status_code, response.json()) == (200, {"input": GOOD})
    # The provider sees the description and nothing else. Nothing was requested.
    assert chat.prompts == [{"text": TEXT}]
    assert org.rows() == []
    assert len(audit_events(org.database, org.tenant_id)) == events
    assert _usage(org) == [("draft", 10, 5)]
    assert org.submit(member, **response.json()["input"]).status_code == 202


def test_the_practice_model_fills_in_a_form(org: WorkflowOrg) -> None:
    form = _draft(org, text="The door is stuck. This is urgent.").json()["input"]
    assert (form["title"], form["priority"]) == ("The door is stuck.", "high")


@pytest.mark.parametrize(
    "reply",
    [
        {**GOOD, "title": " "},
        {**GOOD, "description": "\x00"},
        ChatReplyUnusableError("refused", input_tokens=10, output_tokens=5),
    ],
)
def test_an_unusable_reply_is_refused_but_counted(
    org: WorkflowOrg, reply: Reply, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _script(org, reply)
    assert error_of(_draft(org)) == (422, "DRAFT_NOT_POSSIBLE")
    assert _usage(org) == [("draft", 10, 5)]
    assert "Monday" not in caplog.text


def test_an_outage_is_reported(org: WorkflowOrg) -> None:
    _script(org, ChatUnavailableError())
    assert error_of(_draft(org)) == (503, "AI_UNAVAILABLE")


def test_only_people_who_may_request_can_use_it(org: WorkflowOrg) -> None:
    chat = _script(org)
    viewer = org.join("viewer", Role.VIEWER)
    assert error_of(_draft(org, viewer)) == (403, "PERMISSION_DENIED")
    assert org.configure(integration_id=None).status_code == 200
    assert error_of(_draft(org)) == (409, "ACTION_OFF")
    assert chat.prompts == []


def test_someone_removed_meanwhile_gets_nothing(org: WorkflowOrg) -> None:
    member = org.join("member", Role.MEMBER)
    member_id = member.id

    def remove() -> Reply:
        path = f"/tenants/{org.tenant_id}/members/{member_id}"
        assert org.owner.delete(path).status_code == 204
        return GOOD

    _script(org, remove)
    assert error_of(_draft(org, member)) == (403, "TENANT_ACCESS_DENIED")


def test_limits(org: WorkflowOrg) -> None:
    state = org.owner.client.app.state  # type: ignore[attr-defined]
    # Shared with questions, because both cost the same money and threads.
    assert state.drafter.slots is state.assistant.slots
    assert error_of(_draft(org, text="  ")) == (422, "VALIDATION_ERROR")
    assert error_of(_draft(org, text="a" * 2001)) == (422, "QUESTION_TOO_LONG")

    slots = ModelSlots(1)
    _script(org, GOOD, slots=slots)
    with slots.hold():
        assert error_of(_draft(org)) == (503, "ASSISTANT_BUSY")
    limits = replace(state.drafter.limits, questions_per_minute_per_user=0)
    _script(org, limits=limits)
    assert error_of(_draft(org)) == (429, "RATE_LIMITED")
