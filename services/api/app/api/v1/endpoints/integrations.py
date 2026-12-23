"""Connections of the organization named in the X-Tenant-ID header."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import SelectedTenantActorDep, SessionDep, TenantAccessDep
from app.modules.integrations import service
from app.modules.integrations.schemas import (
    IntegrationList,
    IntegrationResponse,
    NewConnection,
    TokenReplacement,
)
from app.modules.integrations.setup import ConnectionSetup

router = APIRouter(prefix="/integrations", tags=["integrations"])


def get_setup(request: Request) -> ConnectionSetup:
    setup: ConnectionSetup = request.app.state.connection_setup
    return setup


SetupDep = Annotated[ConnectionSetup, Depends(get_setup)]


@router.get("")
def list_integrations(
    session: SessionDep, actor: SelectedTenantActorDep, setup: SetupDep
) -> IntegrationList:
    return service.list_integrations(session, actor, setup.maker)


@router.post("", status_code=HTTPStatus.CREATED)
def create_integration(
    data: NewConnection, access: TenantAccessDep, setup: SetupDep
) -> IntegrationResponse:
    """GitHub is asked first whether the token works. No reply ever contains the token."""
    return setup.create(access, data)


@router.put("/{integration_id}/token", status_code=HTTPStatus.NO_CONTENT)
def replace_token(
    integration_id: UUID, data: TokenReplacement, access: TenantAccessDep, setup: SetupDep
) -> None:
    """For a token that expired. The repository stays the same."""
    setup.replace_token(access, integration_id, data.token)


@router.delete("/{integration_id}", status_code=HTTPStatus.NO_CONTENT)
def delete_integration(
    integration_id: UUID, session: SessionDep, actor: SelectedTenantActorDep
) -> None:
    """Remove the connection and switch off the actions that used it."""
    service.delete_integration(session, actor, integration_id)
