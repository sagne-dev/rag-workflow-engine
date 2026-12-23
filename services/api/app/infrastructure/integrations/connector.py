"""Turns a stored connection into something that can send tickets."""

from dataclasses import dataclass
from uuid import UUID

import httpx2
from pydantic import SecretStr

from app.infrastructure.crypto.token_cipher import TokenCipher, TokenUnreadableError
from app.infrastructure.integrations.fake_tickets import FakeTickets
from app.infrastructure.integrations.github_issues import GitHubIssues
from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.tickets import TicketRefusedError, TicketSystem


@dataclass(frozen=True, slots=True)
class GitHubAccess:
    http: httpx2.Client
    cipher: TokenCipher


@dataclass(frozen=True, slots=True)
class TicketConnector:
    fake_enabled: bool
    # Missing if this installation has no key to encrypt tokens with.
    github: GitHubAccess | None = None

    @property
    def providers(self) -> list[Provider]:
        available = [Provider.GITHUB] if self.github else []
        return [*available, Provider.FAKE] if self.fake_enabled else available

    def connect(self, integration: Integration) -> TicketSystem:
        if integration.provider not in self.providers:
            raise TicketRefusedError("PROVIDER_NOT_AVAILABLE")
        if integration.provider is Provider.FAKE:
            return FakeTickets()
        github = self._github()
        try:
            token = github.cipher.decrypt(
                integration.encrypted_token or b"",
                tenant_id=integration.tenant_id,
                integration_id=integration.id,
            )
        except TokenUnreadableError:
            raise TicketRefusedError("TOKEN_UNREADABLE") from None
        return GitHubIssues(github.http, integration.target, token)

    def open_github(self, repository: str, token: SecretStr) -> TicketSystem:
        return GitHubIssues(self._github().http, repository, token)

    def seal(self, token: SecretStr, *, tenant_id: UUID, integration_id: UUID) -> bytes:
        cipher = self._github().cipher
        return cipher.encrypt(token, tenant_id=tenant_id, integration_id=integration_id)

    def _github(self) -> GitHubAccess:
        if self.github is None:
            raise TicketRefusedError("PROVIDER_NOT_AVAILABLE")
        return self.github
