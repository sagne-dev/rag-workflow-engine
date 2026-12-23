"""Writes audit events in the same transaction as the change they describe."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.request_context import request_id_var
from app.modules.audit.models import AuditEvent


class AuditAction(StrEnum):
    TENANT_CREATED = "tenant.created"
    TENANT_UPDATED = "tenant.updated"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    MEMBER_REMOVED = "member.removed"
    MEMBER_LEFT = "member.left"


def record(
    session: Session,
    *,
    tenant_id: UUID,
    actor_user_id: UUID,
    action: AuditAction,
    resource_id: UUID,
    details: dict[str, str] | None = None,
) -> None:
    """Record a completed change. Never put secrets or email addresses in `details`."""
    session.add(
        AuditEvent(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action.value,
            resource_type=action.value.partition(".")[0],
            resource_id=resource_id,
            outcome="success",
            request_id=request_id_var.get(),
            details=details or {},
        )
    )
    session.flush()
