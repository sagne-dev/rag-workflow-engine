"""Turns a stored connection into something that can send tickets."""

from dataclasses import dataclass

from app.infrastructure.integrations.fake_tickets import FakeTickets
from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.tickets import TicketRefusedError, TicketSystem


@dataclass(frozen=True, slots=True)
class TicketConnector:
    fake_enabled: bool

    @property
    def providers(self) -> list[Provider]:
        return [Provider.FAKE] if self.fake_enabled else []

    def connect(self, integration: Integration) -> TicketSystem:
        if integration.provider not in self.providers:
            raise TicketRefusedError("PROVIDER_NOT_AVAILABLE")
        return FakeTickets()
