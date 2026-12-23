"""Use cases for connections."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import Permission, TenantActor
from app.infrastructure.database.errors import violated_constraint
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.integrations import repository
from app.modules.integrations.connector import ConnectionMaker
from app.modules.integrations.exceptions import (
    IntegrationExistsError,
    IntegrationLimitError,
    IntegrationNotFoundError,
)
from app.modules.integrations.models import Integration
from app.modules.integrations.schemas import IntegrationList, IntegrationResponse

MAX_PER_TENANT = 20


def list_integrations(
    session: Session, actor: TenantActor, maker: ConnectionMaker
) -> IntegrationList:
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    rows = repository.list_all(session, actor.tenant_id)
    return IntegrationList(
        items=[IntegrationResponse.model_validate(row) for row in rows],
        available_providers=list(maker.providers),
    )


def require_room(session: Session, actor: TenantActor) -> None:
    if repository.count(session, actor.tenant_id) >= MAX_PER_TENANT:
        raise IntegrationLimitError


def add_integration(
    session: Session, actor: TenantActor, integration: Integration
) -> IntegrationResponse:
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    require_room(session, actor)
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


def get_integration(session: Session, actor: TenantActor, integration_id: UUID) -> Integration:
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    integration = repository.get(session, tenant_id=actor.tenant_id, integration_id=integration_id)
    if integration is None:
        raise IntegrationNotFoundError
    return integration


def save_token(
    session: Session, actor: TenantActor, integration_id: UUID, encrypted_token: bytes
) -> None:
    integration = get_integration(session, actor, integration_id)
    integration.encrypted_token = encrypted_token
    details = {"provider": integration.provider.value}
    audit.record(session, actor, AuditAction.INTEGRATION_TOKEN_REPLACED, integration.id, details)


def delete_integration(session: Session, actor: TenantActor, integration_id: UUID) -> None:
    """Also erases the token. Actions that used it are switched off."""
    integration = get_integration(session, actor, integration_id)
    session.delete(integration)
    details = {"provider": integration.provider.value}
    audit.record(session, actor, AuditAction.INTEGRATION_DELETED, integration.id, details)
