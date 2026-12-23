"""Organizations."""

from http import HTTPStatus

from fastapi import APIRouter

from app.api.dependencies import CurrentUserDep, SessionDep, TenantActorDep
from app.core.pagination import Page, PageDep
from app.modules.tenants import service
from app.modules.tenants.schemas import TenantCreate, TenantResponse, TenantUpdate

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.post("", status_code=HTTPStatus.CREATED)
def create_tenant(data: TenantCreate, session: SessionDep, user: CurrentUserDep) -> TenantResponse:
    return service.create_tenant(session, user, data)


@router.get("")
def list_tenants(page: PageDep, session: SessionDep, user: CurrentUserDep) -> Page[TenantResponse]:
    return service.list_tenants(session, user, page)


@router.get("/{tenant_id}")
def get_tenant(session: SessionDep, actor: TenantActorDep) -> TenantResponse:
    return service.get_tenant(session, actor)


@router.patch("/{tenant_id}")
def update_tenant(data: TenantUpdate, session: SessionDep, actor: TenantActorDep) -> TenantResponse:
    return service.update_tenant(session, actor, data)
