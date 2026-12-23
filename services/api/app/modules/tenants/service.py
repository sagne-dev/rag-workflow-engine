"""Use cases for organizations and their members."""

from dataclasses import replace
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, Role, TenantActor
from app.infrastructure.database.errors import violated_constraint
from app.infrastructure.database.session import set_tenant_context
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.identity.models import User
from app.modules.identity.schemas import CurrentUser
from app.modules.tenants import repository
from app.modules.tenants.exceptions import (
    LastOwnerError,
    MemberNotFoundError,
    SlugTakenError,
    TenantAccessDeniedError,
)
from app.modules.tenants.models import Membership, Tenant
from app.modules.tenants.schemas import (
    MemberResponse,
    MemberUpdate,
    TenantCreate,
    TenantResponse,
    TenantUpdate,
)


def authorize(session: Session, *, tenant_id: UUID, user: CurrentUser) -> TenantActor:
    """Verify active membership, then open the tenant's data to this transaction."""
    role = repository.find_active_role(session, tenant_id=tenant_id, user_id=user.id)
    if role is None:
        raise TenantAccessDeniedError
    set_tenant_context(session, tenant_id)
    return TenantActor(tenant_id=tenant_id, user_id=user.id, role=role)


def lock_and_refresh(session: Session, actor: TenantActor) -> TenantActor:
    """Lock the tenant, then re-read the actor's role.

    A concurrent change may have demoted or removed the actor after `authorize`.
    """
    repository.lock_tenant(session, actor.tenant_id)
    role = repository.find_active_role(session, tenant_id=actor.tenant_id, user_id=actor.user_id)
    if role is None:
        raise TenantAccessDeniedError
    return replace(actor, role=role)


def create_tenant(session: Session, user: CurrentUser, data: TenantCreate) -> TenantResponse:
    tenant = Tenant(id=uuid4(), name=data.name, slug=data.slug)
    # Safe without a membership check: this ID was generated here and is unused.
    set_tenant_context(session, tenant.id)
    session.add(tenant)
    try:
        session.flush()
    except IntegrityError as exc:
        if violated_constraint(exc) == "uq_tenants_slug":
            raise SlugTakenError from None
        raise
    session.add(Membership(tenant_id=tenant.id, user_id=user.id, role=Role.OWNER))
    audit.record(
        session,
        tenant_id=tenant.id,
        actor_user_id=user.id,
        action=AuditAction.TENANT_CREATED,
        resource_id=tenant.id,
    )
    return _tenant_response(tenant, Role.OWNER)


def list_tenants(session: Session, user: CurrentUser, page: PageParams) -> Page[TenantResponse]:
    rows, total = repository.list_tenants(session, user_id=user.id, page=page)
    items = [_tenant_response(tenant, role) for tenant, role in rows]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def get_tenant(session: Session, actor: TenantActor) -> TenantResponse:
    actor.require(Permission.TENANT_VIEW)
    return _tenant_response(repository.get_tenant(session, actor.tenant_id), actor.role)


def update_tenant(session: Session, actor: TenantActor, data: TenantUpdate) -> TenantResponse:
    actor.require(Permission.TENANT_UPDATE)
    tenant = repository.get_tenant(session, actor.tenant_id)
    if tenant.name != data.name:
        tenant.name = data.name
        _audit(session, actor, AuditAction.TENANT_UPDATED, tenant.id)
    return _tenant_response(tenant, actor.role)


def list_members(session: Session, actor: TenantActor, page: PageParams) -> Page[MemberResponse]:
    actor.require(Permission.MEMBERS_VIEW)
    rows, total = repository.list_members(session, tenant_id=actor.tenant_id, page=page)
    items = [_member_response(membership, user) for membership, user in rows]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def change_member_role(
    session: Session, actor: TenantActor, user_id: UUID, data: MemberUpdate
) -> MemberResponse:
    actor = lock_and_refresh(session, actor)
    actor.require(Permission.MEMBERS_MANAGE)
    membership, user = _get_member(session, actor, user_id)
    actor.require_can_manage(membership.role, data.role)
    if membership.role is not data.role:
        _ensure_owner_remains(session, membership)
        change = {"from": membership.role.value, "to": data.role.value}
        membership.role = data.role
        _audit(session, actor, AuditAction.MEMBER_ROLE_CHANGED, user_id, change)
    return _member_response(membership, user)


def remove_member(session: Session, actor: TenantActor, user_id: UUID) -> None:
    """Remove someone, or leave when `user_id` is the actor."""
    actor = lock_and_refresh(session, actor)
    leaving = user_id == actor.user_id
    if not leaving:
        actor.require(Permission.MEMBERS_MANAGE)
    membership, _ = _get_member(session, actor, user_id)
    if not leaving:
        actor.require_can_manage(membership.role)
    _ensure_owner_remains(session, membership)
    session.delete(membership)
    action = AuditAction.MEMBER_LEFT if leaving else AuditAction.MEMBER_REMOVED
    _audit(session, actor, action, user_id, {"role": membership.role.value})


def _get_member(session: Session, actor: TenantActor, user_id: UUID) -> tuple[Membership, User]:
    row = repository.get_member(session, tenant_id=actor.tenant_id, user_id=user_id)
    if row is None:
        raise MemberNotFoundError
    return row[0], row[1]


def _ensure_owner_remains(session: Session, membership: Membership) -> None:
    """Call with the tenant locked, before an owner is demoted or removed."""
    if membership.role is Role.OWNER and not repository.has_other_active_owner(
        session, tenant_id=membership.tenant_id, user_id=membership.user_id
    ):
        raise LastOwnerError


def _audit(
    session: Session,
    actor: TenantActor,
    action: AuditAction,
    resource_id: UUID,
    details: dict[str, str] | None = None,
) -> None:
    audit.record(
        session,
        tenant_id=actor.tenant_id,
        actor_user_id=actor.user_id,
        action=action,
        resource_id=resource_id,
        details=details,
    )


def _tenant_response(tenant: Tenant, role: Role) -> TenantResponse:
    return TenantResponse(
        id=tenant.id, name=tenant.name, slug=tenant.slug, role=role, created_at=tenant.created_at
    )


def _member_response(membership: Membership, user: User) -> MemberResponse:
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=membership.role,
        status=membership.status,
        created_at=membership.created_at,
    )
