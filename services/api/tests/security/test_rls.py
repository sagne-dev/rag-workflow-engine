"""Row-level security, tested through the runtime role without application checks.

Each statement deliberately omits tenant filters: the database alone must hold.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import URL, Engine, create_engine, delete, func, select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.infrastructure.database.base import Base
from app.infrastructure.database.session import (
    Database,
    set_identity_context,
    set_invitation_context,
    set_tenant_context,
    set_user_context,
)
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import User
from app.modules.tenants.models import Invitation, Membership, Tenant
from tests.conftest import alembic_config

pytestmark = pytest.mark.integration

ALL_MODELS: tuple[type[Base], ...] = (User, Tenant, Membership, Invitation, AuditEvent)
RLS_VIOLATION = "violates row-level security policy"


@dataclass(frozen=True)
class Org:
    tenant_id: UUID
    user_id: UUID
    invitation_hash: str


def _create_org(database: Database, name: str) -> Org:
    org = Org(uuid4(), uuid4(), f"hash-{name}")
    with database.transaction() as session:
        set_identity_context(session, issuer="test", subject=name)
        set_tenant_context(session, org.tenant_id)
        session.add(User(id=org.user_id, issuer="test", subject=name, email=f"{name}@x.test"))
        session.add(Tenant(id=org.tenant_id, name=name, slug=name))
        session.flush()
        session.add(Membership(tenant_id=org.tenant_id, user_id=org.user_id, role=Role.OWNER))
        session.add(_invitation(org, org.invitation_hash))
        session.add(_event(org))
    return org


def _invitation(org: Org, token_hash: str) -> Invitation:
    return Invitation(
        tenant_id=org.tenant_id,
        email=f"{token_hash}@x.test",
        role=Role.MEMBER,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        created_by=org.user_id,
    )


def _event(org: Org) -> AuditEvent:
    return AuditEvent(
        tenant_id=org.tenant_id,
        actor_user_id=org.user_id,
        action="test",
        resource_type="tenant",
        resource_id=org.tenant_id,
        outcome="success",
        details={},
    )


def _counts(session: Session) -> list[int]:
    return [session.scalar(select(func.count()).select_from(m)) or 0 for m in ALL_MODELS]


@pytest.fixture
def orgs(database: Database) -> tuple[Org, Org]:
    return _create_org(database, "alpha"), _create_org(database, "beta")


def test_every_table_enforces_rls(engine: Engine) -> None:
    """Fails when a later migration adds a table without RLS."""
    with engine.connect() as connection:
        unprotected = connection.scalars(
            text(
                "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace "
                "AND relkind IN ('r', 'p') AND relname <> 'alembic_version' "
                "AND NOT (relrowsecurity AND relforcerowsecurity)"
            )
        ).all()
    assert unprotected == []


def test_models_match_migrations(owner_url: URL) -> None:
    command.check(alembic_config())


def test_no_context_sees_nothing(database: Database, orgs: tuple[Org, Org]) -> None:
    with database.transaction() as session:
        assert _counts(session) == [0, 0, 0, 0, 0]


def test_unknown_tenant_sees_nothing(database: Database, orgs: tuple[Org, Org]) -> None:
    with database.transaction() as session:
        set_tenant_context(session, uuid4())
        assert _counts(session) == [0, 0, 0, 0, 0]


def test_tenant_sees_only_its_own_rows(database: Database, orgs: tuple[Org, Org]) -> None:
    alpha, _ = orgs
    with database.transaction() as session:
        set_tenant_context(session, alpha.tenant_id)
        assert _counts(session) == [1, 1, 1, 1, 1]
        assert session.scalars(select(Tenant.id)).all() == [alpha.tenant_id]
        assert session.scalars(select(User.id)).all() == [alpha.user_id]


def test_user_context_exposes_only_own_memberships(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, _ = orgs
    with database.transaction() as session:
        set_user_context(session, alpha.user_id)
        assert session.scalars(select(Membership.tenant_id)).all() == [alpha.tenant_id]
        assert session.scalars(select(Tenant.id)).all() == [alpha.tenant_id]
        assert session.scalars(select(Invitation.id)).all() == []


def test_invitation_context_exposes_one_invitation(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, _ = orgs
    with database.transaction() as session:
        set_invitation_context(session, alpha.invitation_hash)
        assert session.scalars(select(Invitation.tenant_id)).all() == [alpha.tenant_id]


def test_cannot_change_or_delete_other_tenants_rows(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, beta = orgs
    with database.transaction() as session:
        set_tenant_context(session, beta.tenant_id)
        assert session.scalars(update(Tenant).values(name="x").returning(Tenant.id)).all() == [
            beta.tenant_id
        ]
        changed = session.scalars(
            update(Membership).values(role=Role.VIEWER).returning(Membership.tenant_id)
        ).all()
        assert changed == [beta.tenant_id]
        removed = session.scalars(delete(Membership).returning(Membership.tenant_id)).all()
        assert removed == [beta.tenant_id]
    with database.transaction() as session:
        set_tenant_context(session, alpha.tenant_id)
        assert session.scalars(select(Tenant.name)).all() == ["alpha"]
        assert session.scalars(select(Membership.role)).all() == [Role.OWNER]


@pytest.mark.parametrize("with_context", [False, True])
def test_cannot_insert_into_another_tenant(
    database: Database, orgs: tuple[Org, Org], with_context: bool
) -> None:
    alpha, beta = orgs
    rows: list[Base] = [
        Membership(tenant_id=alpha.tenant_id, user_id=beta.user_id, role=Role.OWNER),
        _invitation(alpha, "forged"),
        _event(alpha),
        Tenant(id=uuid4(), name="stray", slug="stray"),
    ]
    for row in rows:
        with (
            pytest.raises(ProgrammingError, match=RLS_VIOLATION),
            database.transaction() as session,
        ):
            set_user_context(session, beta.user_id)
            if with_context:
                set_tenant_context(session, beta.tenant_id)
            session.add(row)


def test_cannot_create_a_user_for_another_login(database: Database) -> None:
    with (
        pytest.raises(ProgrammingError, match=RLS_VIOLATION),
        database.transaction() as session,
    ):
        set_identity_context(session, issuer="test", subject="me")
        session.add(User(issuer="test", subject="someone-else", email="x@x.test"))


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_events SET action = 'x'",
        "DELETE FROM audit_events",
        "UPDATE memberships SET tenant_id = gen_random_uuid()",
        "UPDATE users SET subject = 'x'",
        "UPDATE invitations SET role = 'owner'",
        "DELETE FROM tenants",
    ],
)
def test_forbidden_statements_lack_privilege(
    database: Database, orgs: tuple[Org, Org], statement: str
) -> None:
    with (
        pytest.raises(ProgrammingError, match="permission denied"),
        database.transaction() as session,
    ):
        set_tenant_context(session, orgs[0].tenant_id)
        session.execute(text(statement))


def test_context_does_not_leak_through_the_pool(
    test_settings: object, engine: Engine, orgs: tuple[Org, Org]
) -> None:
    single = create_engine(engine.url, pool_size=1, max_overflow=0)
    database = Database(single)
    try:
        with database.transaction() as session:
            set_tenant_context(session, orgs[0].tenant_id)
            first = session.scalar(text("SELECT pg_backend_pid()"))
            assert _counts(session) == [1, 1, 1, 1, 1]
        with database.transaction() as session:
            assert session.scalar(text("SELECT pg_backend_pid()")) == first
            assert _counts(session) == [0, 0, 0, 0, 0]
    finally:
        single.dispose()
