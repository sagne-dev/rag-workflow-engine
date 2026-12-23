"""Connections of the organization named in the X-Tenant-ID header."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import SelectedTenantActorDep, SessionDep
from app.modules.integrations import service
from app.modules.integrations.connector import Connector
from app.modules.integrations.schemas import (
    FakeConnection,
    IntegrationList,
    IntegrationResponse,
)

router = APIRouter(prefix="/integrations", tags=["integrations"])


def get_connector(request: Request) -> Connector:
    connector: Connector = request.app.state.ticket_connector
    return connector


ConnectorDep = Annotated[Connector, Depends(get_connector)]


@router.get("")
def list_integrations(
    session: SessionDep, actor: SelectedTenantActorDep, connector: ConnectorDep
) -> IntegrationList:
    return service.list_integrations(session, actor, connector)


@router.post("", status_code=HTTPStatus.CREATED)
def create_integration(
    data: FakeConnection,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    connector: ConnectorDep,
) -> IntegrationResponse:
    return service.create_integration(session, actor, connector, data)


@router.delete("/{integration_id}", status_code=HTTPStatus.NO_CONTENT)
def delete_integration(
    integration_id: UUID, session: SessionDep, actor: SelectedTenantActorDep
) -> None:
    """Remove the connection and switch off the actions that used it."""
    service.delete_integration(session, actor, integration_id)
