"""Members of an organization."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import SessionDep, TenantActorDep
from app.core.pagination import Page, PageDep
from app.modules.tenants import service
from app.modules.tenants.schemas import MemberResponse, MemberUpdate

router = APIRouter(prefix="/tenants/{tenant_id}/members", tags=["members"])


@router.get("")
def list_members(page: PageDep, session: SessionDep, actor: TenantActorDep) -> Page[MemberResponse]:
    return service.list_members(session, actor, page)


@router.patch("/{user_id}")
def change_member_role(
    user_id: UUID, data: MemberUpdate, session: SessionDep, actor: TenantActorDep
) -> MemberResponse:
    return service.change_member_role(session, actor, user_id, data)


@router.delete("/{user_id}", status_code=HTTPStatus.NO_CONTENT)
def remove_member(user_id: UUID, session: SessionDep, actor: TenantActorDep) -> None:
    """Remove a member, or leave the organization by passing your own ID."""
    service.remove_member(session, actor, user_id)
