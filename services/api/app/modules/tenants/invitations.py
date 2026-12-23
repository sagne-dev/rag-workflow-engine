"""Use cases for inviting people to an organization."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, TenantActor
from app.infrastructure.database.session import set_invitation_context, set_tenant_context
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.identity.schemas import CurrentUser
from app.modules.tenants import repository
from app.modules.tenants.exceptions import (
    AlreadyMemberError,
    EmailNotVerifiedError,
    InvalidInvitationError,
    InvitationEmailMismatchError,
    InvitationExistsError,
    InvitationNotFoundError,
)
from app.modules.tenants.models import Invitation, Membership, TenantStatus
from app.modules.tenants.schemas import (
    InvitationCreate,
    InvitationCreated,
    InvitationResponse,
    TenantResponse,
)
from app.modules.tenants.service import lock_and_refresh, tenant_response

LIFETIME = timedelta(days=7)


def _hash(token: str) -> str:
    # A fast hash is enough: the token is 256 random bits, not a guessable password.
    return hashlib.sha256(token.encode()).hexdigest()


def create_invitation(
    session: Session, actor: TenantActor, data: InvitationCreate
) -> InvitationCreated:
    actor = lock_and_refresh(session, actor)
    actor.require_can_manage(data.role)
    if repository.is_member(session, tenant_id=actor.tenant_id, email=data.email):
        raise AlreadyMemberError

    now = datetime.now(UTC)
    previous = repository.find_open_invitation(session, tenant_id=actor.tenant_id, email=data.email)
    if previous is not None:
        if previous.expires_at > now:
            raise InvitationExistsError
        previous.revoked_at = now
        session.flush()

    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        tenant_id=actor.tenant_id,
        email=data.email,
        role=data.role,
        token_hash=_hash(token),
        expires_at=now + LIFETIME,
        created_by=actor.user_id,
    )
    session.add(invitation)
    session.flush()
    audit.record(
        session,
        actor,
        AuditAction.INVITATION_CREATED,
        invitation.id,
        {"role": invitation.role.value},
    )
    public = InvitationResponse.model_validate(invitation)
    return InvitationCreated(**public.model_dump(), token=token)


def list_invitations(
    session: Session, actor: TenantActor, page: PageParams
) -> Page[InvitationResponse]:
    """Invitations not yet accepted or revoked, including expired ones."""
    actor.require(Permission.MEMBERS_MANAGE)
    rows, total = repository.list_open_invitations(session, tenant_id=actor.tenant_id, page=page)
    items = [InvitationResponse.model_validate(row) for row in rows]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def revoke_invitation(session: Session, actor: TenantActor, invitation_id: UUID) -> None:
    actor = lock_and_refresh(session, actor)
    actor.require(Permission.MEMBERS_MANAGE)
    invitation = repository.find_open_invitation(
        session, tenant_id=actor.tenant_id, invitation_id=invitation_id
    )
    if invitation is None:
        raise InvitationNotFoundError
    actor.require_can_manage(invitation.role)
    invitation.revoked_at = datetime.now(UTC)
    audit.record(session, actor, AuditAction.INVITATION_REVOKED, invitation.id)


def accept_invitation(session: Session, user: CurrentUser, token: str) -> TenantResponse:
    """Join an organization. Needs both the token and the invited, verified address."""
    if not user.email_verified:
        raise EmailNotVerifiedError
    token_hash = _hash(token)
    set_invitation_context(session, token_hash)
    invitation = repository.find_invitation_by_hash(session, token_hash)
    now = datetime.now(UTC)
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= now
    ):
        raise InvalidInvitationError
    if invitation.email != user.email:
        raise InvitationEmailMismatchError

    # The token and address together grant access to this one organization.
    set_tenant_context(session, invitation.tenant_id)
    repository.lock_tenant(session, invitation.tenant_id)
    tenant = repository.get_tenant(session, invitation.tenant_id)
    if tenant.status is not TenantStatus.ACTIVE:
        raise InvalidInvitationError
    # Checks again under the lock: it may have been used or revoked meanwhile.
    if not repository.claim_invitation(session, invitation_id=invitation.id, now=now):
        raise InvalidInvitationError
    if repository.is_member(session, tenant_id=tenant.id, user_id=user.id):
        raise AlreadyMemberError

    session.add(Membership(tenant_id=tenant.id, user_id=user.id, role=invitation.role))
    actor = TenantActor(tenant_id=tenant.id, user_id=user.id, role=invitation.role)
    audit.record(
        session,
        actor,
        AuditAction.INVITATION_ACCEPTED,
        invitation.id,
        {"role": invitation.role.value},
    )
    return tenant_response(tenant, invitation.role)
