"""Fixtures for tests that use a real, disposable PostgreSQL database."""

import base64
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine, create_engine, make_url, text

from app.core.config import MigrationSettings, Settings, _EnvSettings, get_settings
from app.infrastructure.database.engine import build_engine
from app.infrastructure.database.session import Database
from app.main import create_app
from tests.tokens import make_verifier

API_ROOT = Path(__file__).resolve().parents[1]
DATABASE_SQL = API_ROOT.parents[1] / "infra/postgres/init/02-database.sql"
# This database is dropped and recreated. The fixed prefix protects real ones; the
# suffix lets separate pytest processes run at the same time.
TEST_DATABASE = f"rag_engine_test{os.environ.get('TEST_DATABASE_SUFFIX', '')}"
TABLES = (
    "users",
    "tenants",
    "memberships",
    "invitations",
    "audit_events",
    "documents",
    "document_chunks",
    "ingestion_jobs",
    "usage_records",
    "conversations",
    "messages",
    "message_citations",
    "integrations",
    "workflow_settings",
    "workflow_runs",
    "workflow_jobs",
    "tenant_budgets",
)


class _AdminSettings(_EnvSettings):
    postgres_password: str


def alembic_config() -> Config:
    return Config(str(API_ROOT / "alembic.ini"))


def _render(url: URL) -> str:
    return url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def owner_url() -> Iterator[URL]:
    """Recreate the test database, apply every migration, and drop it afterwards."""
    url = make_url(MigrationSettings().migration_database_url.get_secret_value())
    admin_url = url.set(
        username="postgres", password=_AdminSettings().postgres_password, database="postgres"
    )
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    drop = text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
    with admin.connect() as connection:
        connection.execute(drop)
        connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))

    setup = create_engine(admin_url.set(database=TEST_DATABASE), isolation_level="AUTOCOMMIT")
    with setup.connect() as connection:
        # Straight to the driver: SQLAlchemy would treat `%I` as a parameter.
        cursor = connection.connection.cursor()
        cursor.execute(DATABASE_SQL.read_text(encoding="utf-8"))
        cursor.close()
    setup.dispose()

    test_url = url.set(database=TEST_DATABASE)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MIGRATION_DATABASE_URL", _render(test_url))
        command.upgrade(alembic_config(), "head")
        yield test_url

    with admin.connect() as connection:
        connection.execute(drop)
    admin.dispose()


@pytest.fixture(scope="session")
def test_settings(owner_url: URL, tmp_path_factory: pytest.TempPathFactory) -> Settings:
    settings = get_settings()
    runtime = make_url(settings.database_url.get_secret_value()).set(database=TEST_DATABASE)
    return Settings(
        **{
            **settings.model_dump(),
            "database_url": _render(runtime),
            "local_storage_path": tmp_path_factory.mktemp("uploads"),
            "max_upload_size_mb": 1,
            "embedding_provider": "fake",
            "chat_provider": "fake",
            "fake_tickets_enabled": True,
            "integration_encryption_key": base64.b64encode(bytes(32)).decode(),
            "requests_per_minute_per_user": 1000,
            "default_monthly_budget_usd": "5",
            "total_monthly_budget_usd": "",
        }
    )


@pytest.fixture(scope="session")
def _runtime_engine(test_settings: Settings) -> Iterator[Engine]:
    engine = build_engine(test_settings)
    yield engine
    engine.dispose()


@pytest.fixture
def engine(_runtime_engine: Engine, owner_url: URL) -> Iterator[Engine]:
    """The runtime (RLS-restricted) engine, with every table emptied afterwards."""
    yield _runtime_engine
    owner = create_engine(owner_url)
    with owner.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)}"))
    owner.dispose()


@pytest.fixture
def database(engine: Engine) -> Database:
    return Database(engine)


class RecordingPublisher:
    """Keeps test jobs away from the real worker."""

    def __init__(self) -> None:
        self.published: list[tuple[UUID, UUID]] = []
        self.published_runs: list[tuple[UUID, UUID]] = []

    def publish(self, tenant_id: UUID, document_id: UUID) -> None:
        self.published.append((tenant_id, document_id))

    def publish_run(self, tenant_id: UUID, run_id: UUID) -> None:
        self.published_runs.append((tenant_id, run_id))


@pytest.fixture
def client(test_settings: Settings, engine: Engine) -> Iterator[TestClient]:
    """The full API on the test database, accepting tokens from `tests.tokens`."""
    app = create_app(test_settings)
    app.state.token_verifier = make_verifier()
    app.state.job_publisher = RecordingPublisher()
    with TestClient(app) as test_client:
        yield test_client
