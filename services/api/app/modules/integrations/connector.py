"""How the application reaches the ticket system behind a connection."""

from collections.abc import Sequence
from typing import Protocol

from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.tickets import TicketSystem


class Connector(Protocol):
    @property
    def providers(self) -> Sequence[Provider]:
        """Those that this installation can use."""
        ...

    def connect(self, integration: Integration) -> TicketSystem:
        """Raises `TicketRefusedError` if the connection cannot be used."""
        ...
