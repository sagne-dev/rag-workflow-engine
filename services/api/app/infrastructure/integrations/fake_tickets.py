"""A stand-in for a ticket system, for development and tests. It sends nothing."""

from datetime import datetime

from app.modules.integrations.tickets import CreatedTicket, Ticket


class FakeTickets:
    def check(self) -> str:
        return "practice"

    def create(self, ticket: Ticket, mark: str) -> CreatedTicket:
        return CreatedTicket(id=f"TEST-{mark[:8]}", url=None)

    def find(self, mark: str, since: datetime) -> CreatedTicket | None:
        return None  # Nothing is kept, and creating the same ticket again is harmless.
