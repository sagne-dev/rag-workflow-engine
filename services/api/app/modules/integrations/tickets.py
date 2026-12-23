"""What the application needs from a ticket system, whoever supplies it."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class Ticket(BaseModel):
    """Exactly the text that is sent, and that an approver sees beforehand."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    # Markdown.
    body: str
    labels: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CreatedTicket:
    id: str
    url: str | None


class TicketSystem(Protocol):
    """`mark` identifies a request inside its ticket, so it can be found again."""

    def check(self) -> str:
        """The destination's official name. Raises unless tickets may be sent there."""
        ...

    def create(self, ticket: Ticket, mark: str) -> CreatedTicket: ...

    def find(self, mark: str, since: datetime) -> CreatedTicket | None:
        """A ticket changed after `since` that carries the mark."""
        ...


class TicketRefusedError(Exception):
    """The system answered that it will not do this. Repeating would not help."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class TicketSystemBusyError(Exception):
    """The system asked to be left alone for a while. Nothing was created."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("busy")
        self.retry_after = retry_after


class TicketSystemUnreachableError(Exception):
    """No usable answer. Whether a ticket was created is unknown."""
