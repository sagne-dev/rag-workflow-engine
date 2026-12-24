"""Checks against the real containers. Start them with `docker compose up`."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import ProgrammingError

from app.core.config import MigrationSettings, get_settings
from app.infrastructure.database.engine import build_engine
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
def runtime() -> Iterator[Connection]:
    engine = build_engine(get_settings())
    with engine.connect() as connection:
        yield connection
    engine.dispose()


@pytest.fixture
def owner() -> Iterator[Connection]:
    url = MigrationSettings().migration_database_url
    engine = create_engine(url.get_secret_value(), connect_args={"connect_timeout": 3})
    with engine.connect() as connection:
        yield connection
    engine.dispose()


def test_ready_with_real_dependencies() -> None:
    with TestClient(create_app(get_settings())) as client:
        response = client.get("/api/v1/health/ready")
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("role", ["runtime", "owner"])
def test_roles_cannot_bypass_rls(role: str, request: pytest.FixtureRequest) -> None:
    connection: Connection = request.getfixturevalue(role)
    row = connection.execute(
        text(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
            "FROM pg_roles WHERE rolname = current_user"
        )
    ).one()
    assert not any(row)


def test_runtime_role_cannot_create_tables(runtime: Connection) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        runtime.execute(text("CREATE TABLE intruder (id int)"))


def test_runtime_role_cannot_become_owner(runtime: Connection) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        runtime.execute(text("SET ROLE app_owner"))


def test_migrations_are_applied(owner: Connection) -> None:
    assert owner.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006"


def test_pgvector_works_for_runtime_role(runtime: Connection) -> None:
    distance = runtime.execute(text("SELECT '[1,0]'::vector <-> '[1,2]'::vector")).scalar_one()
    assert distance == 2


def test_worker_round_trip() -> None:
    # Imported here because the worker module reads settings on import, and pytest
    # imports this file even when integration tests are deselected.
    from app.workers.celery_app import ping

    assert ping.delay().get(timeout=20) == "pong"
