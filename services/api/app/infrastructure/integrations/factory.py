"""Prepares connections to other systems from the settings."""

from app.core.config import Settings
from app.infrastructure.integrations.connector import TicketConnector


def build_connector(settings: Settings) -> TicketConnector:
    return TicketConnector(fake_enabled=settings.fake_tickets_enabled)
