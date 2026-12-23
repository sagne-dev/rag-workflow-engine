"""Persistence for organizations and memberships.

Queries filter by tenant explicitly even though RLS also does.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.core.permissions import Role
from app.modules.identity.models import User
from app.modules.tenants.models import Membership, MembershipStatus, Tenant, TenantStatus

type TenantRow = Row[Tenant, Role]
type MemberRow = Row[Membership, User]


def _accessible_tenants(user_id: UUID) -> Select[Tenant, Role]:
    return (
        select(Tenant, Membership.role)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(
            Membership.user_id == user_id,
            Membership.status == MembershipStatus.ACTIVE,
            Tenant.status == TenantStatus.ACTIVE,
        )
    )


def _count(session: Session, query: Select[UUID]) -> int:
    return session.scalar(select(func.count()).select_from(query.subquery())) or 0


def find_active_role(session: Session, *, tenant_id: UUID, user_id: UUID) -> Role | None:
    row = session.execute(_accessible_tenants(user_id).where(Tenant.id == tenant_id)).one_or_none()
    return row[1] if row else None


def list_tenants(
    session: Session, *, user_id: UUID, page: PageParams
) -> tuple[Sequence[TenantRow], int]:
    query = _accessible_tenants(user_id)
    rows = session.execute(
        query.order_by(Tenant.name, Tenant.id).limit(page.limit).offset(page.offset)
    ).all()
    return rows, _count(session, query.with_only_columns(Tenant.id))


def get_tenant(session: Session, tenant_id: UUID) -> Tenant:
    return session.scalars(select(Tenant).where(Tenant.id == tenant_id)).one()


def lock_tenant(session: Session, tenant_id: UUID) -> None:
    """Serialize membership changes within one tenant until the transaction ends."""
    session.execute(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update())


def get_member(session: Session, *, tenant_id: UUID, user_id: UUID) -> MemberRow | None:
    return session.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id, Membership.user_id == user_id)
    ).one_or_none()


def list_members(
    session: Session, *, tenant_id: UUID, page: PageParams
) -> tuple[Sequence[MemberRow], int]:
    query = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id)
    )
    rows = session.execute(
        query.order_by(Membership.created_at, Membership.id).limit(page.limit).offset(page.offset)
    ).all()
    return rows, _count(session, query.with_only_columns(Membership.id))


def has_other_active_owner(session: Session, *, tenant_id: UUID, user_id: UUID) -> bool:
    query = select(Membership.id).where(
        Membership.tenant_id == tenant_id,
        Membership.user_id != user_id,
        Membership.role == Role.OWNER,
        Membership.status == MembershipStatus.ACTIVE,
    )
    return session.scalar(query.limit(1)) is not None
