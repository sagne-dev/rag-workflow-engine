"""Prepares connections to other systems from the settings."""

from app.core.config import Settings
from app.infrastructure.crypto.token_cipher import TokenCipher
from app.infrastructure.integrations.connector import GitHubAccess, TicketConnector
from app.infrastructure.integrations.github_issues import github_client


def build_connector(settings: Settings) -> TicketConnector:
    key = settings.integration_key
    return TicketConnector(
        fake_enabled=settings.fake_tickets_enabled,
        github=GitHubAccess(github_client(), TokenCipher(key)) if key else None,
    )
