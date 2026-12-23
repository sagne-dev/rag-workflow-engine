"""How the application reaches the ticket system behind a connection."""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.tickets import TicketSystem


class Connector(Protocol):
    def connect(self, integration: Integration) -> TicketSystem:
        """Raises `TicketRefusedError` if the connection cannot be used."""
        ...


class ConnectionMaker(Protocol):
    """What is needed to set up a connection."""

    @property
    def providers(self) -> Sequence[Provider]:
        """Those that this installation can use."""
        ...

    def open_github(self, repository: str, token: SecretStr) -> TicketSystem:
        """To try out a token that is not stored yet."""
        ...

    def seal(self, token: SecretStr, *, tenant_id: UUID, integration_id: UUID) -> bytes:
        """Encrypt a token for this one connection."""
        ...
