"""How an organization uses each action, and who may approve."""

from collections.abc import Mapping
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import Permission, Role, TenantActor
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.integrations import repository as integrations
from app.modules.integrations.exceptions import IntegrationNotFoundError
from app.modules.integrations.models import Integration
from app.modules.tenants import repository as tenants
from app.modules.tenants.service import lock_and_refresh
from app.modules.workflows import repository
from app.modules.workflows.actions import ACTIONS, ActionKey
from app.modules.workflows.exceptions import ApprovalNeededError
from app.modules.workflows.models import WorkflowSettings
from app.modules.workflows.schemas import ActionResponse, ActionUpdate, Destination


def list_actions(session: Session, actor: TenantActor) -> list[ActionResponse]:
    actor.require(Permission.WORKFLOWS_REQUEST)
    connections = {row.id: row for row in integrations.list_all(session, actor.tenant_id)}
    is_alone = not tenants.has_other_active_member(
        session, tenant_id=actor.tenant_id, user_id=actor.user_id
    )
    return [
        _response(
            key,
            repository.get_settings(session, tenant_id=actor.tenant_id, action=key),
            connections,
            is_alone=is_alone,
        )
        for key in ACTIONS
    ]


def update_action(
    session: Session, actor: TenantActor, key: ActionKey, data: ActionUpdate
) -> ActionResponse:
    # Locking the tenant also keeps new members out while this is decided.
    actor = lock_and_refresh(session, actor)
    actor.require(Permission.WORKFLOWS_CONFIGURE)
    settings = repository.get_settings(session, tenant_id=actor.tenant_id, action=key)
    changes: dict[str, str] = {}

    if "integration_id" in data.model_fields_set and data.integration_id != settings.integration_id:
        _require_connection(session, actor, data.integration_id)
        settings.integration_id = data.integration_id
        changes["integration_id"] = str(data.integration_id)
    for name in ("approval_required", "admins_can_approve"):
        value = getattr(data, name)
        if value is None or value == getattr(settings, name):
            continue
        actor.require(Permission.WORKFLOWS_SET_APPROVERS)
        setattr(settings, name, value)
        changes[name] = str(value).lower()

    is_alone = not tenants.has_other_active_member(
        session, tenant_id=actor.tenant_id, user_id=actor.user_id
    )
    if changes.get("approval_required") == "false" and not is_alone:
        raise ApprovalNeededError
    if changes:
        session.add(settings)
        session.flush()
        audit.record(session, actor, AuditAction.WORKFLOW_CONFIGURED, settings.id, changes)
    connections = {row.id: row for row in integrations.list_all(session, actor.tenant_id)}
    return _response(key, settings, connections, is_alone=is_alone)


def needs_approval(session: Session, actor: TenantActor, settings: WorkflowSettings) -> bool:
    """Doing without only counts for as long as there is nobody else to ask."""
    return settings.approval_required or tenants.has_other_active_member(
        session, tenant_id=actor.tenant_id, user_id=actor.user_id
    )


def may_decide(actor: TenantActor, settings: WorkflowSettings) -> bool:
    """Whether the actor may decide about other people's requests for this action."""
    return actor.can(Permission.WORKFLOWS_APPROVE) and (
        actor.role is Role.OWNER or settings.admins_can_approve
    )


def _require_connection(session: Session, actor: TenantActor, integration_id: UUID | None) -> None:
    if integration_id is not None and not integrations.get(
        session, tenant_id=actor.tenant_id, integration_id=integration_id
    ):
        raise IntegrationNotFoundError


def _response(
    key: ActionKey,
    settings: WorkflowSettings,
    connections: Mapping[UUID, Integration],
    *,
    is_alone: bool,
) -> ActionResponse:
    action = ACTIONS[key]
    connection = connections.get(settings.integration_id) if settings.integration_id else None
    return ActionResponse(
        key=key,
        name=action.name,
        description=action.description,
        destination=connection
        and Destination(provider=connection.provider, target=connection.target),
        integration_id=settings.integration_id,
        approval_required=settings.approval_required or not is_alone,
        admins_can_approve=settings.admins_can_approve,
    )
