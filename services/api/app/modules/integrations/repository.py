"""Persistence for connections."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.integrations.models import Integration


def get(session: Session, *, tenant_id: UUID, integration_id: UUID) -> Integration | None:
    query = select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.id == integration_id
    )
    return session.scalars(query).one_or_none()


def list_all(session: Session, tenant_id: UUID) -> Sequence[Integration]:
    query = select(Integration).where(Integration.tenant_id == tenant_id)
    return session.scalars(query.order_by(Integration.created_at, Integration.id)).all()


def count(session: Session, tenant_id: UUID) -> int:
    query = select(func.count(Integration.id)).where(Integration.tenant_id == tenant_id)
    return session.scalar(query) or 0
