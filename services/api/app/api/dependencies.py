"""Turns a request into an authenticated user with a scoped database session."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.permissions import TenantActor
from app.infrastructure.auth.token_verifier import AuthenticationError, TokenVerifier
from app.infrastructure.database.session import Database
from app.infrastructure.queue.publisher import JobPublisher
from app.modules.identity.schemas import CurrentUser, VerifiedIdentity
from app.modules.identity.service import resolve_user
from app.modules.tenants import service as tenants
from app.modules.tenants.access import TenantAccess

_bearer = HTTPBearer(auto_error=False, description="OIDC access token")


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_publisher(request: Request) -> JobPublisher:
    publisher: JobPublisher = request.app.state.job_publisher
    return publisher


# Send messages from background tasks. They run after the transaction has committed and
# the response was sent, so a worker always finds the job it is told about.
PublisherDep = Annotated[JobPublisher, Depends(get_publisher)]


def get_token_verifier(request: Request) -> TokenVerifier:
    verifier: TokenVerifier = request.app.state.token_verifier
    return verifier


def get_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> VerifiedIdentity:
    if credentials is None:
        raise AuthenticationError
    return verifier.verify(credentials.credentials)


def get_session(
    # Depending on the identity means no connection is used for a bad token.
    _: Annotated[VerifiedIdentity, Depends(get_identity)],
    database: Annotated[Database, Depends(get_database)],
) -> Iterator[Session]:
    with database.transaction() as session:
        yield session


# "function" scope commits before the response is sent. The default would report
# success first and could then fail to commit.
SessionDep = Annotated[Session, Depends(get_session, scope="function")]


def get_current_user(
    session: SessionDep, identity: Annotated[VerifiedIdentity, Depends(get_identity)]
) -> CurrentUser:
    return resolve_user(session, identity)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def get_tenant_actor(tenant_id: UUID, session: SessionDep, user: CurrentUserDep) -> TenantActor:
    """`tenant_id` from the URL only selects a tenant; membership grants access."""
    return tenants.authorize(session, tenant_id=tenant_id, user=user)


TenantActorDep = Annotated[TenantActor, Depends(get_tenant_actor)]

TenantHeader = Annotated[
    UUID, Header(alias="X-Tenant-ID", description="Selects an organization; grants nothing.")
]


def get_selected_tenant_actor(
    x_tenant_id: TenantHeader, session: SessionDep, user: CurrentUserDep
) -> TenantActor:
    """The same check for routes that name the tenant in a header."""
    return tenants.authorize(session, tenant_id=x_tenant_id, user=user)


SelectedTenantActorDep = Annotated[TenantActor, Depends(get_selected_tenant_actor)]


def get_tenant_access(
    x_tenant_id: TenantHeader,
    identity: Annotated[VerifiedIdentity, Depends(get_identity)],
    database: Annotated[Database, Depends(get_database)],
) -> TenantAccess:
    """For routes that open their own transactions. Nothing is authorized yet."""
    return TenantAccess(database=database, identity=identity, tenant_id=x_tenant_id)


TenantAccessDep = Annotated[TenantAccess, Depends(get_tenant_access)]
