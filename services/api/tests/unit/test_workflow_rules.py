"""The fixed parts of workflows: forms, tickets and status rules."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.integrations.models import Provider
from app.modules.workflows.actions import ACTIONS, ActionKey
from app.modules.workflows.models import WorkflowRun
from app.modules.workflows.status import RunStatus, can_become, is_settled

FORM = {"title": "Printer broken", "description": "It prints nothing.", "priority": "high"}
ACTION = ACTIONS[ActionKey.REPORT_PROBLEM]


def _run(status: RunStatus) -> WorkflowRun:
    return WorkflowRun(id=uuid4(), provider=Provider.FAKE, status=status)


def test_every_action_is_listed_under_its_own_key() -> None:
    assert {key: action.key for key, action in ACTIONS.items()} == {key: key for key in ActionKey}


def test_a_form_becomes_a_ticket() -> None:
    _, ticket = ACTION.prepare(FORM)
    assert ticket.title == "Printer broken"
    assert ticket.body == "It prints nothing.\n\n---\nPriority: high"
    assert ticket.labels == ("priority: high",)


def test_text_is_tidied_but_kept() -> None:
    form, _ = ACTION.prepare({**FORM, "title": "  Zażółć 🖨  ", "description": "a\r\n\tb\rc\n"})
    assert (form.title, form.description) == ("Zażółć 🖨", "a\n\tb\nc")


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"title": "  ab  "},
        {"title": "x" * 121},
        {"title": "two\nlines"},
        {"title": "two\u2028lines"},
        {"title": 5},
        {"description": "   "},
        {"description": "x" * 5001},
        {"description": "null\x00byte"},
        {"description": "escape\x1b[2J"},
        {"description": "approved \u202elortnoc"},
        {"description": "half \ud800"},
        {"priority": "urgent"},
        {"repository": "someone/else"},
    ],
)
def test_unsuitable_forms_are_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ACTION.prepare({**FORM, **change})


@pytest.mark.parametrize("missing", list(FORM))
def test_every_field_is_required(missing: str) -> None:
    with pytest.raises(ValidationError):
        ACTION.prepare({key: value for key, value in FORM.items() if key != missing})


def test_only_the_listed_steps_are_possible() -> None:
    steps = {(old, new) for old in RunStatus for new in RunStatus if can_become(old, new)}
    assert steps == {
        (RunStatus.WAITING, RunStatus.QUEUED),
        (RunStatus.WAITING, RunStatus.REJECTED),
        (RunStatus.WAITING, RunStatus.CANCELLED),
        (RunStatus.WAITING, RunStatus.EXPIRED),
        (RunStatus.QUEUED, RunStatus.RUNNING),
        (RunStatus.RUNNING, RunStatus.QUEUED),
        (RunStatus.RUNNING, RunStatus.SUCCEEDED),
        (RunStatus.RUNNING, RunStatus.FAILED),
        (RunStatus.RUNNING, RunStatus.UNCLEAR),
        (RunStatus.UNCLEAR, RunStatus.QUEUED),
    }


def test_a_request_refuses_impossible_steps() -> None:
    run = _run(RunStatus.REJECTED)
    with pytest.raises(ValueError, match="cannot go from rejected to queued"):
        run.become(RunStatus.QUEUED)
    assert run.status is RunStatus.REJECTED


def test_settling_sets_the_time_and_reopening_clears_it() -> None:
    run = _run(RunStatus.RUNNING)
    run.become(RunStatus.UNCLEAR, "NO_ANSWER")
    assert run.error_code == "NO_ANSWER"
    assert run.finished_at is not None
    assert run.finished_at <= datetime.now(UTC)
    run.become(RunStatus.QUEUED)
    reopened: tuple[object, object] = (run.error_code, run.finished_at)
    assert reopened == (None, None)
    assert not is_settled(RunStatus.QUEUED)


@pytest.mark.parametrize(
    ("written", "sent"),
    [
        ("Ask @octocat and @org/team", "Ask @|octocat and @|org/team"),
        (r"\@octocat (@octocat)", r"\@|octocat (@|octocat)"),
        ("&#64;octocat &commat;octocat", "&|#64;octocat &|commat;octocat"),
        ("<!-- request:1 --> <b>", "<|!-- request:1 --> <b>"),
        ("Mail bob@example.com, a & b, 5 @ 3", "Mail bob@example.com, a & b, 5 @ 3"),
    ],
)
def test_ticket_text_notifies_nobody_and_hides_nothing(written: str, sent: str) -> None:
    _, ticket = ACTIONS[ActionKey.REPORT_PROBLEM].prepare(
        {"title": written, "description": written, "priority": "low"}
    )
    expected = sent.replace("|", "\u200b")
    assert ticket.title == expected
    assert ticket.body.startswith(f"{expected}\n\n---\n")


def test_ai_fills_in_the_same_fields_as_the_form() -> None:
    for action in ACTIONS.values():
        schema = action.draft.model_json_schema()
        assert schema["required"] == list(action.form.model_fields)
        assert "$ref" not in json.dumps(schema)


def test_what_ai_wrote_is_tidied_before_it_is_checked() -> None:
    action = ACTIONS[ActionKey.REPORT_PROBLEM]
    draft = action.draft(
        title=" The door\nis \u202estuck " + "x" * 200,
        description="\r\nIt is\x00 stuck. " + "y" * 6000,
        priority="high",
    )
    form, _ = action.prepare(action.tidy(draft))
    assert form.title.startswith("The door is stuck xxx")
    assert len(form.title) == 120
    assert form.description.startswith("It is stuck. yyy")
    assert len(form.description) == 5000
