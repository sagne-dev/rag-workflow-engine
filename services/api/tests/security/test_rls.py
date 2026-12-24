"""Row-level security, tested through the runtime role without application checks.

Each statement deliberately omits tenant filters: the database alone must hold.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import URL, Engine, create_engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.infrastructure.database.base import Base
from app.infrastructure.database.session import (
    Database,
    set_identity_context,
    set_invitation_context,
    set_job_dispatch_context,
    set_tenant_context,
    set_user_context,
)
from app.modules.audit.models import AuditEvent
from app.modules.chat.models import Conversation, Message, MessageCitation, MessageRole
from app.modules.documents.models import Document
from app.modules.identity.models import User
from app.modules.ingestion.models import DocumentChunk, IngestionJob, JobKind
from app.modules.integrations.models import Integration, Provider
from app.modules.llm.embeddings import EMBEDDING_DIMENSIONS
from app.modules.tenants.models import Invitation, Membership, Tenant
from app.modules.usage.models import TenantBudget, UsageRecord
from app.modules.workflows.models import WorkflowJob, WorkflowRun, WorkflowSettings
from app.modules.workflows.status import RunStatus
from tests.conftest import alembic_config

pytestmark = pytest.mark.integration

ALL_MODELS: tuple[type[Base], ...] = (
    User,
    Tenant,
    Membership,
    Invitation,
    AuditEvent,
    Document,
    DocumentChunk,
    IngestionJob,
    UsageRecord,
    Conversation,
    Message,
    MessageCitation,
    Integration,
    WorkflowSettings,
    WorkflowRun,
    WorkflowJob,
)
PRIVATE_MODELS = (Conversation, Message, MessageCitation)
NOTHING = [0] * len(ALL_MODELS)
ONE_OF_EACH = [1] * len(ALL_MODELS)
RLS_VIOLATION = "violates row-level security policy"


@dataclass(frozen=True)
class Org:
    tenant_id: UUID
    user_id: UUID
    invitation_hash: str
    document_id: UUID
    conversation_id: UUID
    message_id: UUID
    integration_id: UUID
    run_id: UUID

    def open(self, session: Session) -> None:
        set_tenant_context(session, self.tenant_id)
        set_user_context(session, self.user_id)


def _create_org(database: Database, name: str) -> Org:
    org = Org(uuid4(), uuid4(), f"hash-{name}", *(uuid4() for _ in range(5)))
    with database.transaction() as session:
        set_identity_context(session, issuer="test", subject=name)
        org.open(session)
        session.add(User(id=org.user_id, issuer="test", subject=name, email=f"{name}@x.test"))
        session.add(Tenant(id=org.tenant_id, name=name, slug=name))
        session.flush()
        session.add(Membership(tenant_id=org.tenant_id, user_id=org.user_id, role=Role.OWNER))
        session.add(_invitation(org, org.invitation_hash))
        session.add(_event(org))
        session.add(_document(org, org.document_id))
        session.flush()
        session.add_all([_chunk(org, org.document_id), _job(org, org.document_id), _usage(org)])
        session.add(_conversation(org, org.conversation_id))
        session.flush()
        session.add(_message(org, org.conversation_id, org.message_id))
        session.flush()
        session.add(_citation(org, org.message_id, org.document_id))
        session.add(_integration(org, org.integration_id))
        session.flush()
        session.add(_settings(org, org.integration_id))
        session.add(_run(org, org.integration_id, org.run_id))
        session.flush()
        session.add(_run_job(org, org.run_id))
    return org


def _integration(org: Org, integration_id: UUID, target: str = "practice") -> Integration:
    return Integration(
        id=integration_id,
        tenant_id=org.tenant_id,
        provider=Provider.FAKE,
        target=target,
        created_by=org.user_id,
    )


def _settings(org: Org, integration_id: UUID, action: str = "test") -> WorkflowSettings:
    return WorkflowSettings(tenant_id=org.tenant_id, action=action, integration_id=integration_id)


def _run(
    org: Org,
    integration_id: UUID,
    run_id: UUID | None = None,
    *,
    status: RunStatus = RunStatus.WAITING,
    approval_required: bool = True,
    decided_by: UUID | None = None,
) -> WorkflowRun:
    return WorkflowRun(
        id=run_id or uuid4(),
        tenant_id=org.tenant_id,
        action="test",
        requested_by=org.user_id,
        idempotency_key=uuid4(),
        input={"title": "secret"},
        ticket={"title": "secret"},
        integration_id=integration_id,
        provider=Provider.FAKE,
        destination="practice",
        approval_required=approval_required,
        status=status,
        decided_by=decided_by,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )


def _run_job(org: Org, run_id: UUID) -> WorkflowJob:
    return WorkflowJob(tenant_id=org.tenant_id, run_id=run_id)


def _conversation(org: Org, conversation_id: UUID) -> Conversation:
    return Conversation(
        id=conversation_id, tenant_id=org.tenant_id, user_id=org.user_id, title="secret"
    )


def _message(org: Org, conversation_id: UUID, message_id: UUID, position: int = 0) -> Message:
    return Message(
        id=message_id,
        tenant_id=org.tenant_id,
        conversation_id=conversation_id,
        position=position,
        role=MessageRole.ASSISTANT,
        parts=[{"text": "secret", "citations": 1}],
    )


def _citation(org: Org, message_id: UUID, document_id: UUID, position: int = 0) -> MessageCitation:
    return MessageCitation(
        message_id=message_id,
        position=position,
        tenant_id=org.tenant_id,
        part_index=0,
        document_id=document_id,
        quote="secret",
    )


def _document(org: Org, document_id: UUID) -> Document:
    return Document(
        id=document_id,
        tenant_id=org.tenant_id,
        uploaded_by=org.user_id,
        filename="a.txt",
        media_type="text/plain",
        size_bytes=1,
        content_sha256=str(document_id),
    )


def _chunk(org: Org, document_id: UUID, index: int = 0) -> DocumentChunk:
    return DocumentChunk(
        tenant_id=org.tenant_id,
        document_id=document_id,
        chunk_index=index,
        content="text",
        content_hash="hash",
        embedding=[0.5] * EMBEDDING_DIMENSIONS,
        embedding_model="test",
    )


def _job(org: Org, document_id: UUID) -> IngestionJob:
    return IngestionJob(tenant_id=org.tenant_id, document_id=document_id, kind=JobKind.INDEX)


def _usage(org: Org, cost_nano_usd: int | None = None) -> UsageRecord:
    return UsageRecord(
        tenant_id=org.tenant_id,
        user_id=org.user_id,
        operation="embedding",
        provider="test",
        model="test",
        input_tokens=1,
        latency_ms=1,
        cost_nano_usd=cost_nano_usd,
    )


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
        assert _counts(session) == NOTHING


def test_unknown_tenant_sees_nothing(database: Database, orgs: tuple[Org, Org]) -> None:
    with database.transaction() as session:
        set_tenant_context(session, uuid4())
        assert _counts(session) == NOTHING


def test_tenant_sees_only_its_own_rows(database: Database, orgs: tuple[Org, Org]) -> None:
    alpha, _ = orgs
    with database.transaction() as session:
        alpha.open(session)
        assert _counts(session) == ONE_OF_EACH
        assert session.scalars(select(Tenant.id)).all() == [alpha.tenant_id]
        assert session.scalars(select(User.id)).all() == [alpha.user_id]


def _private_counts(session: Session) -> list[int]:
    return [session.scalar(select(func.count()).select_from(m)) or 0 for m in PRIVATE_MODELS]


def test_conversations_are_invisible_to_colleagues(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    """The same tenant, but another user or none."""
    alpha, beta = orgs
    for user_id in (None, beta.user_id):
        with database.transaction() as session:
            set_tenant_context(session, alpha.tenant_id)
            if user_id is not None:
                set_user_context(session, user_id)
            assert _private_counts(session) == [0, 0, 0]
            assert session.scalars(delete(Conversation).returning(Conversation.id)).all() == []


def test_deleting_a_conversation_erases_its_messages(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, beta = orgs
    with database.transaction() as session:
        alpha.open(session)
        session.execute(delete(Conversation))
        assert _private_counts(session) == [0, 0, 0]
    with database.transaction() as session:
        beta.open(session)
        assert _private_counts(session) == [1, 1, 1]


def test_citations_cannot_point_at_another_tenants_document(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, beta = orgs
    with (
        pytest.raises(IntegrityError, match="foreign key"),
        database.transaction() as session,
    ):
        beta.open(session)
        session.add(_citation(beta, beta.message_id, alpha.document_id, position=1))


def test_budgets_and_totals(database: Database, orgs: tuple[Org, Org], owner_url: URL) -> None:
    """The runtime role sees its tenant's budget and one number about everyone."""
    owner = create_engine(owner_url)
    with Session(owner) as session, session.begin():
        for org in orgs:
            session.add(TenantBudget(tenant_id=org.tenant_id, monthly_nano_usd=7))
    owner.dispose()
    for org in orgs:
        with database.transaction() as session:
            org.open(session)
            session.add(_usage(org, cost_nano_usd=5))
    since = datetime.now(UTC) - timedelta(hours=1)
    with database.transaction() as session:
        assert session.scalars(select(TenantBudget.tenant_id)).all() == []
        assert session.scalar(select(func.total_cost_since(since))) == 10
        assert session.scalar(select(func.total_cost_since(datetime.now(UTC)))) == 0
        assert _counts(session) == NOTHING, "Asking for the total must not open anything."
        orgs[0].open(session)
        assert session.scalars(select(TenantBudget.tenant_id)).all() == [orgs[0].tenant_id]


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


def test_dispatcher_sees_all_jobs_and_nothing_else(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    with database.transaction() as session:
        set_job_dispatch_context(session)
        assert set(session.scalars(select(IngestionJob.tenant_id))) == {
            org.tenant_id for org in orgs
        }
        assert set(session.scalars(select(WorkflowJob.tenant_id))) == {
            org.tenant_id for org in orgs
        }
        assert sum(_counts(session)) == 2 * len(orgs)
        assert session.scalars(delete(IngestionJob).returning(IngestionJob.tenant_id)).all() == []
        assert session.scalars(delete(WorkflowJob).returning(WorkflowJob.tenant_id)).all() == []


@pytest.mark.parametrize("make_row", [_settings, _run])
def test_rows_cannot_use_another_tenants_connection(
    database: Database, orgs: tuple[Org, Org], make_row: Callable[[Org, UUID], Base]
) -> None:
    alpha, beta = orgs
    with database.transaction() as session:  # Otherwise uniqueness fails first.
        set_tenant_context(session, beta.tenant_id)
        session.execute(update(WorkflowSettings).values(integration_id=None))
    with (
        pytest.raises(IntegrityError, match="integration_id"),
        database.transaction() as session,
    ):
        beta.open(session)
        row = make_row(beta, alpha.integration_id)
        if isinstance(row, WorkflowSettings):
            row.action = "another"
        session.add(row)


def test_removing_a_connection_keeps_its_requests(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    alpha, _ = orgs
    with database.transaction() as session:
        alpha.open(session)
        session.execute(delete(Integration))
        assert session.scalars(select(WorkflowRun.integration_id)).all() == [None]
        assert session.scalars(select(WorkflowRun.destination)).all() == ["practice"]
        assert session.scalars(select(WorkflowSettings.integration_id)).all() == [None]


@pytest.mark.parametrize("status", [RunStatus.QUEUED, RunStatus.REJECTED])
def test_the_database_refuses_deciding_ones_own_request(
    database: Database, orgs: tuple[Org, Org], status: RunStatus
) -> None:
    alpha, _ = orgs
    with (
        pytest.raises(IntegrityError, match="not_decided_by_requester"),
        database.transaction() as session,
    ):
        alpha.open(session)
        session.execute(update(WorkflowRun).values(status=status, decided_by=alpha.user_id))


@pytest.mark.parametrize(
    "status", [RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.SUCCEEDED, RunStatus.UNCLEAR]
)
def test_the_database_refuses_running_without_approval(
    database: Database, orgs: tuple[Org, Org], status: RunStatus
) -> None:
    alpha, _ = orgs
    with (
        pytest.raises(IntegrityError, match="approved"),
        database.transaction() as session,
    ):
        alpha.open(session)
        session.execute(update(WorkflowRun).values(status=status))


@pytest.mark.parametrize("make_row", [_chunk, _job])
def test_rows_cannot_point_at_another_tenants_document(
    database: Database, orgs: tuple[Org, Org], make_row: Callable[[Org, UUID], Base]
) -> None:
    """The row itself is valid for beta; only its document belongs to alpha."""
    alpha, beta = orgs
    with database.transaction() as session:  # Otherwise uniqueness fails first.
        set_tenant_context(session, alpha.tenant_id)
        session.execute(delete(DocumentChunk))
        session.execute(delete(IngestionJob))
    with (
        pytest.raises(IntegrityError, match="foreign key"),
        database.transaction() as session,
    ):
        set_tenant_context(session, beta.tenant_id)
        session.add(make_row(beta, alpha.document_id))


def test_deleting_a_document_removes_its_chunks_and_job(
    database: Database, orgs: tuple[Org, Org]
) -> None:
    """Also the quotes in a conversation, which the deleting worker cannot even see."""
    alpha, beta = orgs
    with database.transaction() as session:
        set_tenant_context(session, alpha.tenant_id)
        session.execute(delete(Document))
        assert session.scalars(select(DocumentChunk.id)).all() == []
        assert session.scalars(select(IngestionJob.document_id)).all() == []
    with database.transaction() as session:
        alpha.open(session)
        assert _private_counts(session) == [1, 1, 0]
    with database.transaction() as session:
        beta.open(session)
        assert _counts(session) == ONE_OF_EACH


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
        _document(alpha, uuid4()),
        _chunk(alpha, alpha.document_id, index=1),
        _usage(alpha),
        _conversation(alpha, uuid4()),
        _message(alpha, alpha.conversation_id, uuid4(), position=1),
        _citation(alpha, alpha.message_id, alpha.document_id, position=1),
        _integration(alpha, uuid4(), target="stray"),
        _settings(alpha, alpha.integration_id, action="stray"),
        _run(alpha, alpha.integration_id),
        _run_job(alpha, alpha.run_id),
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
        "UPDATE documents SET tenant_id = gen_random_uuid()",
        "UPDATE document_chunks SET content = 'x'",
        "UPDATE ingestion_jobs SET tenant_id = gen_random_uuid()",
        "DELETE FROM usage_records",
        "UPDATE usage_records SET cost_nano_usd = 0",
        "INSERT INTO tenant_budgets (tenant_id, monthly_nano_usd) VALUES (gen_random_uuid(), 1)",
        "UPDATE tenant_budgets SET monthly_nano_usd = 1",
        "DELETE FROM tenant_budgets",
        "UPDATE conversations SET user_id = gen_random_uuid()",
        "UPDATE messages SET parts = '[]'",
        "UPDATE message_citations SET quote = 'x'",
        "UPDATE integrations SET target = 'x'",
        "UPDATE workflow_runs SET ticket = '{}'",
        "UPDATE workflow_runs SET input = '{}'",
        "UPDATE workflow_runs SET destination = 'x'",
        "UPDATE workflow_runs SET approval_required = false",
        "UPDATE workflow_runs SET requested_by = gen_random_uuid()",
        "DELETE FROM workflow_runs",
        "UPDATE workflow_jobs SET run_id = gen_random_uuid()",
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
            orgs[0].open(session)
            first = session.scalar(text("SELECT pg_backend_pid()"))
            assert _counts(session) == ONE_OF_EACH
        with database.transaction() as session:
            assert session.scalar(text("SELECT pg_backend_pid()")) == first
            assert _counts(session) == NOTHING
    finally:
        single.dispose()
