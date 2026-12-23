"""Everything a request can do. Nothing outside this list can be run.

An action is code: it cannot be added or changed through the API, by a document or by AI.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import Field

from app.modules.integrations.tickets import Ticket
from app.modules.workflows.forms import ActionForm, LongText, ShortText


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
class Action[F: ActionForm]:
    key: ActionKey
    name: str
    description: str
    form: type[F]
    to_ticket: Callable[[F], Ticket]

    def prepare(self, data: Mapping[str, Any]) -> tuple[F, Ticket]:
        """Check the form and make the ticket. Raises Pydantic's `ValidationError`."""
        form = self.form.model_validate(data)
        return form, self.to_ticket(form)


ACTIONS: Mapping[ActionKey, Action[Any]] = {
    ActionKey.REPORT_PROBLEM: Action(
        key=ActionKey.REPORT_PROBLEM,
        name="Report a problem",
        description="Create a ticket for the people who fix problems.",
        form=ReportProblem,
        to_ticket=_problem_ticket,
    ),
}
