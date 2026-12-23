"""Invitations to an organization."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import CurrentUserDep, SessionDep, TenantActorDep
from app.core.pagination import Page, PageDep
from app.modules.tenants import invitations
from app.modules.tenants.schemas import (
    InvitationAccept,
    InvitationCreate,
    InvitationCreated,
    InvitationResponse,
    TenantResponse,
)

router = APIRouter(prefix="/tenants/{tenant_id}/invitations", tags=["invitations"])
accept_router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.post("", status_code=HTTPStatus.CREATED)
def create_invitation(
    data: InvitationCreate, session: SessionDep, actor: TenantActorDep
) -> InvitationCreated:
    """Returns the token once. Pass it to the invited person privately."""
    return invitations.create_invitation(session, actor, data)


@router.get("")
def list_invitations(
    page: PageDep, session: SessionDep, actor: TenantActorDep
) -> Page[InvitationResponse]:
    return invitations.list_invitations(session, actor, page)


@router.delete("/{invitation_id}", status_code=HTTPStatus.NO_CONTENT)
def revoke_invitation(invitation_id: UUID, session: SessionDep, actor: TenantActorDep) -> None:
    invitations.revoke_invitation(session, actor, invitation_id)


@accept_router.post("/accept")
def accept_invitation(
    data: InvitationAccept, session: SessionDep, user: CurrentUserDep
) -> TenantResponse:
    """The token travels in the body, because URLs end up in logs and history."""
    return invitations.accept_invitation(session, user, data.token.get_secret_value())
