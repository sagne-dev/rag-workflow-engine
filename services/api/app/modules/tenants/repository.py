"""Persistence for organizations and memberships.

Queries filter by tenant explicitly even though RLS also does.
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import Row, Select, func, select, update
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.core.permissions import Role
from app.modules.identity.models import User
from app.modules.tenants.models import (
    Invitation,
    Membership,
    MembershipStatus,
    Tenant,
    TenantStatus,
)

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
    # `key_share` lets others add rows that refer to the tenant, such as audit events.
    # Otherwise someone who has locked another row and then adds one could wait for us
    # while we wait for that row.
    query = select(Tenant.id).where(Tenant.id == tenant_id)
    session.execute(query.with_for_update(key_share=True))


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


def has_other_active_member(session: Session, *, tenant_id: UUID, user_id: UUID) -> bool:
    query = select(Membership.id).where(
        Membership.tenant_id == tenant_id,
        Membership.user_id != user_id,
        Membership.status == MembershipStatus.ACTIVE,
    )
    return session.scalar(query.limit(1)) is not None


def is_member(
    session: Session, *, tenant_id: UUID, email: str | None = None, user_id: UUID | None = None
) -> bool:
    query = (
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == tenant_id)
    )
    if email is not None:
        query = query.where(User.email == email)
    if user_id is not None:
        query = query.where(User.id == user_id)
    return session.scalar(query.limit(1)) is not None


_OPEN = (Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))


def find_open_invitation(
    session: Session,
    *,
    tenant_id: UUID,
    email: str | None = None,
    invitation_id: UUID | None = None,
) -> Invitation | None:
    query = select(Invitation).where(Invitation.tenant_id == tenant_id, *_OPEN)
    if email is not None:
        query = query.where(Invitation.email == email)
    if invitation_id is not None:
        query = query.where(Invitation.id == invitation_id)
    return session.scalars(query).one_or_none()


def find_invitation_by_hash(session: Session, token_hash: str) -> Invitation | None:
    return session.scalars(
        select(Invitation).where(Invitation.token_hash == token_hash)
    ).one_or_none()


def list_open_invitations(
    session: Session, *, tenant_id: UUID, page: PageParams
) -> tuple[Sequence[Invitation], int]:
    query = select(Invitation).where(Invitation.tenant_id == tenant_id, *_OPEN)
    rows = session.scalars(
        query.order_by(Invitation.created_at, Invitation.id).limit(page.limit).offset(page.offset)
    ).all()
    return rows, _count(session, query.with_only_columns(Invitation.id))


def claim_invitation(session: Session, *, invitation_id: UUID, now: datetime) -> bool:
    """Mark an invitation as used. The conditions make sure this succeeds only once."""
    claimed = session.scalar(
        update(Invitation)
        .where(Invitation.id == invitation_id, *_OPEN, Invitation.expires_at > now)
        .values(accepted_at=now)
        .returning(Invitation.id)
    )
    return claimed is not None
