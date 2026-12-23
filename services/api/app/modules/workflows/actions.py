"""Everything a request can do. Nothing outside this list can be run.

An action is code: it cannot be added or changed through the API, by a document or by AI.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from app.modules.integrations.tickets import Ticket
from app.modules.llm.chat import ReplyFormat
from app.modules.workflows.forms import ActionForm, LongText, ShortText, tidy_line, tidy_text


class ActionKey(StrEnum):
    REPORT_PROBLEM = "report_problem"


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class ReportProblem(ActionForm):
    title: ShortText = Field(description="The problem in one short line.")
    description: LongText = Field(description="What happened, and what should have happened.")
    priority: Priority = Field(description="How urgent it is.")


class ProblemDraft(ReplyFormat):
    """What AI fills in. Providers do not support the limits of the form itself."""

    title: str = Field(description="The problem in one short line, at most 100 characters.")
    description: str = Field(
        description="Plain text: what happened and what should have happened, as far as stated."
    )
    # The same values as in `Priority`, written out because not every provider accepts
    # a reference to another part of the schema here.
    priority: Literal["low", "normal", "high"] = Field(
        description="Normal, unless the text clearly says how urgent or unimportant it is."
    )


def _tidy_problem(draft: ProblemDraft) -> dict[str, Any]:
    return {
        "title": tidy_line(draft.title),
        "description": tidy_text(draft.description),
        "priority": draft.priority,
    }


# An `@name` would notify that person, also when written as an HTML entity. A comment
# would hide text from readers. In an email address, `@` follows a letter or digit.
_ACTIVE = re.compile(r"(?<![A-Za-z0-9])@(?=\w)|&(?=#|commat)|<(?=!)")


def _inactive(text: str) -> str:
    """Add an invisible space, so that the text looks the same but does nothing."""
    return _ACTIVE.sub("\\g<0>\u200b", text)


def _problem_ticket(form: ReportProblem) -> Ticket:
    return Ticket(
        title=_inactive(form.title),
        body=f"{_inactive(form.description)}\n\n---\nPriority: {form.priority.value}",
        labels=(f"priority: {form.priority.value}",),
    )


@dataclass(frozen=True, slots=True)
class Action[F: ActionForm, D: ReplyFormat]:
    key: ActionKey
    name: str
    description: str
    form: type[F]
    to_ticket: Callable[[F], Ticket]
    draft: type[D]
    # Repairs what is easily repaired. The form is still checked afterwards.
    tidy: Callable[[D], Mapping[str, Any]]

    def prepare(self, data: Mapping[str, Any]) -> tuple[F, Ticket]:
        """Check the form and make the ticket. Raises Pydantic's `ValidationError`."""
        form = self.form.model_validate(data)
        return form, self.to_ticket(form)


ACTIONS: Mapping[ActionKey, Action[Any, Any]] = {
    ActionKey.REPORT_PROBLEM: Action(
        key=ActionKey.REPORT_PROBLEM,
        name="Report a problem",
        description="Create a ticket for the people who fix problems.",
        form=ReportProblem,
        to_ticket=_problem_ticket,
        draft=ProblemDraft,
        tidy=_tidy_problem,
    ),
}
