"""Writes audit events in the same transaction as the change they describe."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import TenantActor
from app.core.request_context import request_id_var
from app.modules.audit.models import AuditEvent


class AuditAction(StrEnum):
    TENANT_CREATED = "tenant.created"
    TENANT_UPDATED = "tenant.updated"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    MEMBER_REMOVED = "member.removed"
    MEMBER_LEFT = "member.left"
    INVITATION_CREATED = "invitation.created"
    INVITATION_REVOKED = "invitation.revoked"
    INVITATION_ACCEPTED = "invitation.accepted"
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_DELETED = "document.deleted"
    DOCUMENT_REPROCESS_REQUESTED = "document.reprocess_requested"
    INTEGRATION_CREATED = "integration.created"
    INTEGRATION_TOKEN_REPLACED = "integration.token_replaced"  # noqa: S105
    INTEGRATION_DELETED = "integration.deleted"
    WORKFLOW_CONFIGURED = "workflow_settings.updated"
    WORKFLOW_REQUESTED = "workflow_run.requested"
    WORKFLOW_APPROVED = "workflow_run.approved"
    WORKFLOW_REJECTED = "workflow_run.rejected"
    WORKFLOW_CANCELLED = "workflow_run.cancelled"
    WORKFLOW_EXPIRED = "workflow_run.expired"
    WORKFLOW_SUCCEEDED = "workflow_run.succeeded"
    WORKFLOW_FAILED = "workflow_run.failed"
    WORKFLOW_UNCLEAR = "workflow_run.unclear"
    WORKFLOW_CHECK_REQUESTED = "workflow_run.check_requested"


def record(
    session: Session,
    actor: TenantActor,
    action: AuditAction,
    resource_id: UUID,
    details: dict[str, str] | None = None,
) -> None:
    """Record a completed change. Never put secrets, email addresses or filenames in `details`."""
    record_for(session, actor.tenant_id, actor.user_id, action, resource_id, details)


def record_for(
    session: Session,
    tenant_id: UUID,
    user_id: UUID,
    action: AuditAction,
    resource_id: UUID,
    details: dict[str, str] | None = None,
) -> None:
    """The same for workers, which act for a user who is not there."""
    session.add(
        AuditEvent(
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action=action.value,
            resource_type=action.value.partition(".")[0],
            resource_id=resource_id,
            outcome="success",
            request_id=request_id_var.get(),
            details=details or {},
        )
    )
    session.flush()
