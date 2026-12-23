import os
import subprocess
import sys

_CHECK = """
import app.workers.tasks
from app.infrastructure.database.base import Base
Base.metadata.sorted_tables
"""


def test_worker_alone_loads_every_table() -> None:
    """In a new process: here, other tests have already loaded all the models."""
    environment = {
        **os.environ,
        "DATABASE_URL": "postgresql+psycopg://u:p@db.invalid/app",
        "REDIS_URL": "redis://redis.invalid/0",
        "AUTH_ISSUER_URL": "https://login.test/realm",
        "AUTH_AUDIENCE": "rag-api",
        "AUTH_JWKS_URL": "https://login.test/realm/keys",
    }
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", _CHECK],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
