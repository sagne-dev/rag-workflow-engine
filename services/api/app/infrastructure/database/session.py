"""Transactions and row-level security context.

This is the only module that sets the `app.*` settings the RLS policies read.
Every setting is transaction-local, so nothing survives on a pooled connection.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker


class Database:
    def __init__(self, engine: Engine) -> None:
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Commit on success, roll back on any exception."""
        with self._sessions.begin() as session:
            yield session


def _set_local(session: Session, name: str, value: str) -> None:
    session.execute(
        text("SELECT set_config(:name, :value, true)"), {"name": f"app.{name}", "value": value}
    )


def set_identity_context(session: Session, *, issuer: str, subject: str) -> None:
    """Expose only the user row for this login. Call only with verified token claims."""
    _set_local(session, "auth_issuer", issuer)
    _set_local(session, "auth_subject", subject)


def set_user_context(session: Session, user_id: UUID) -> None:
    """Expose this user's own memberships and organizations."""
    _set_local(session, "user_id", str(user_id))


def set_tenant_context(session: Session, tenant_id: UUID) -> None:
    """Expose one tenant's data. Call only after verifying access to it."""
    _set_local(session, "tenant_id", str(tenant_id))


def set_job_dispatch_context(session: Session) -> None:
    """Expose the IDs of waiting jobs in every tenant. Only for sending and counting them."""
    _set_local(session, "job_dispatch", "on")


def set_invitation_context(session: Session, token_hash: str) -> None:
    """Expose the single invitation whose token the caller holds."""
    _set_local(session, "invitation_hash", token_hash)
