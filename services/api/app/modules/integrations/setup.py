"""Sets up connections, trying out each token before it is stored."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from pydantic import SecretStr

from app.core.permissions import Permission, TenantActor
from app.infrastructure.queue.rate_limit import RateLimiter
from app.modules.integrations import service
from app.modules.integrations.connector import ConnectionMaker
from app.modules.integrations.exceptions import (
    ConnectionRefusedByProviderError,
    ProviderNoAnswerError,
    ProviderUnavailableError,
)
from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.schemas import (
    FakeConnection,
    GitHubConnection,
    IntegrationResponse,
)
from app.modules.integrations.tickets import (
    TicketRefusedError,
    TicketSystemBusyError,
    TicketSystemUnreachableError,
)
from app.modules.tenants.access import TenantAccess

FAKE_TARGET = "practice"
# Each one makes this server ask GitHub, and could be used to guess tokens.
_ATTEMPTS_PER_MINUTE = 10


@dataclass(frozen=True, slots=True)
class ConnectionSetup:
    """No database connection is held while GitHub is asked.

    Every transaction checks the permission again.
    """

    maker: ConnectionMaker
    limiter: RateLimiter

    def create(
        self, access: TenantAccess, data: FakeConnection | GitHubConnection
    ) -> IntegrationResponse:
        with access.transaction() as (session, actor):
            actor.require(Permission.WORKFLOWS_CONFIGURE)
            if Provider(data.provider) not in self.maker.providers:
                raise ProviderUnavailableError
            service.require_room(session, actor)
            self._count(actor)

        integration_id = uuid4()
        target, sealed = FAKE_TARGET, None
        if isinstance(data, GitHubConnection):
            target = self._try_out(data.repository, data.token)
            sealed = self.maker.seal(
                data.token, tenant_id=access.tenant_id, integration_id=integration_id
            )
        with access.transaction() as (session, actor):
            integration = Integration(
                id=integration_id,
                tenant_id=actor.tenant_id,
                provider=Provider(data.provider),
                target=target,
                encrypted_token=sealed,
                created_by=actor.user_id,
            )
            return service.add_integration(session, actor, integration)

    def replace_token(self, access: TenantAccess, integration_id: UUID, token: SecretStr) -> None:
        with access.transaction() as (session, actor):
            integration = service.get_integration(session, actor, integration_id)
            if integration.provider is not Provider.GITHUB or (
                Provider.GITHUB not in self.maker.providers
            ):
                raise ProviderUnavailableError
            self._count(actor)
            target = integration.target

        self._try_out(target, token)
        sealed = self.maker.seal(token, tenant_id=access.tenant_id, integration_id=integration_id)
        with access.transaction() as (session, actor):
            service.save_token(session, actor, integration_id, sealed)

    def _count(self, actor: TenantActor) -> None:
        self.limiter.check(f"integration:user:{actor.user_id}", limit=_ATTEMPTS_PER_MINUTE)

    def _try_out(self, repository: str, token: SecretStr) -> str:
        """Returns the repository's name as GitHub writes it."""
        try:
            return self.maker.open_github(repository, token).check()
        except TicketRefusedError as exc:
            raise ConnectionRefusedByProviderError(exc.code) from None
        except (TicketSystemBusyError, TicketSystemUnreachableError):
            raise ProviderNoAnswerError from None
