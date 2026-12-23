"""Use cases for connections."""

from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import Permission, TenantActor
from app.infrastructure.database.errors import violated_constraint
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.integrations import repository
from app.modules.integrations.connector import Connector
from app.modules.integrations.exceptions import (
    IntegrationExistsError,
    IntegrationLimitError,
    IntegrationNotFoundError,
    ProviderUnavailableError,
)
from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.schemas import (
    FakeConnection,
    IntegrationList,
    IntegrationResponse,
)

MAX_PER_TENANT = 20
FAKE_TARGET = "practice"


def list_integrations(
    session: Session, actor: TenantActor, connector: Connector
) -> IntegrationList:
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    rows = repository.list_all(session, actor.tenant_id)
    return IntegrationList(
        items=[IntegrationResponse.model_validate(row) for row in rows],
        available_providers=list(connector.providers),
    )


def create_integration(
    session: Session, actor: TenantActor, connector: Connector, data: FakeConnection
) -> IntegrationResponse:
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    if Provider(data.provider) not in connector.providers:
        raise ProviderUnavailableError
    if repository.count(session, actor.tenant_id) >= MAX_PER_TENANT:
        raise IntegrationLimitError
    integration = Integration(
        id=uuid4(),
        tenant_id=actor.tenant_id,
        provider=Provider(data.provider),
        target=FAKE_TARGET,
        created_by=actor.user_id,
    )
    session.add(integration)
    try:
        session.flush()
    except IntegrityError as exc:
        if violated_constraint(exc) == "uq_integrations_tenant_id_provider_target":
            raise IntegrationExistsError from None
        raise
    details = {"provider": integration.provider.value}
    audit.record(session, actor, AuditAction.INTEGRATION_CREATED, integration.id, details)
    return IntegrationResponse.model_validate(integration)


def delete_integration(session: Session, actor: TenantActor, integration_id: UUID) -> None:
    """Also erases the token. Actions that used it are switched off."""
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    integration = repository.get(session, tenant_id=actor.tenant_id, integration_id=integration_id)
    if integration is None:
        raise IntegrationNotFoundError
    session.delete(integration)
    details = {"provider": integration.provider.value}
    audit.record(session, actor, AuditAction.INTEGRATION_DELETED, integration.id, details)
