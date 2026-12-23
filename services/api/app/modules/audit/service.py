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


def record(
    session: Session,
    actor: TenantActor,
    action: AuditAction,
    resource_id: UUID,
    details: dict[str, str] | None = None,
) -> None:
    """Record a completed change. Never put secrets, email addresses or filenames in `details`."""
    session.add(
        AuditEvent(
            tenant_id=actor.tenant_id,
            actor_user_id=actor.user_id,
            action=action.value,
            resource_type=action.value.partition(".")[0],
            resource_id=resource_id,
            outcome="success",
            request_id=request_id_var.get(),
            details=details or {},
        )
    )
    session.flush()
