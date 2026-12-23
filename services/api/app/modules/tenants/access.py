"""Tenant access for requests that need more than one transaction."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import TenantActor
from app.infrastructure.database.session import Database
from app.modules.identity.schemas import VerifiedIdentity
from app.modules.identity.service import resolve_user
from app.modules.tenants import service


@dataclass(frozen=True, slots=True)
class TenantAccess:
    """Opens transactions that each check membership again.

    An upload uses one before and one after receiving the file, so a slow client does
    not hold a database connection and a member removed meanwhile is refused.
    """

    database: Database
    identity: VerifiedIdentity
    tenant_id: UUID

    @contextmanager
    def transaction(self) -> Iterator[tuple[Session, TenantActor]]:
        with self.database.transaction() as session:
            user = resolve_user(session, self.identity)
            yield session, service.authorize(session, tenant_id=self.tenant_id, user=user)
