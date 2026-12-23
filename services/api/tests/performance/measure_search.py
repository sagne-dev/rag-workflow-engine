"""Search speed with 50,000 passages. Takes about a minute, so it runs only by name:

uv run pytest -s tests/performance/measure_search.py
"""

import time
from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from sqlalchemy import URL, Engine, create_engine, text

from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.modules.retrieval import repository

pytestmark = pytest.mark.integration

PASSAGES = 50_000
MAX_SECONDS = 2.0
QUESTION = "what is the w1 w2 w40 w300 w5000 refund period for zirconium orders placed in december"


def _fill(owner_url: URL, tenant_id: UUID) -> None:
    """Random vectors and words whose frequencies resemble real text."""
    user_id, document_id = uuid4(), uuid4()
    owner = create_engine(owner_url)
    values = {"t": tenant_id, "u": user_id, "d": document_id, "n": PASSAGES}
    with owner.begin() as connection:
        for name, value in (("tenant_id", tenant_id), ("auth_issuer", "x"), ("auth_subject", "x")):
            connection.execute(
                text("SELECT set_config(:name, :value, true)"),
                {"name": f"app.{name}", "value": str(value)},
            )
        for statement in (
            "INSERT INTO users (id, issuer, subject, email) VALUES (:u, 'x', 'x', 'x@x.test')",
            "INSERT INTO tenants (id, name, slug, status) VALUES (:t, 'big', 'big', 'active')",
            "INSERT INTO documents (id, tenant_id, uploaded_by, filename, media_type, size_bytes,"
            " content_sha256, status) VALUES (:d, :t, :u, 'a', 'text/plain', 1, 'x', 'indexed')",
            "CREATE TEMP TABLE vectors AS SELECT n, (SELECT array_agg(random() - 0.5)"
            " FROM generate_series(1, 1536 + n * 0))::vector(1536) AS e"
            " FROM generate_series(0, 299) n",
            "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, content,"
            " content_hash, embedding, embedding_model)"
            " SELECT gen_random_uuid(), :t, :d, i, (SELECT string_agg("
            " 'w' || floor(exp(random() * 9.9))::int, ' ') FROM generate_series(1, 160 + i * 0)),"
            " 'x', e, 'fake' FROM generate_series(1, :n) i JOIN vectors ON n = i % 300",
        ):
            names = {name for name in values if f":{name}" in statement.replace("::", "")}
            connection.execute(text(statement), {name: values[name] for name in names})
        connection.execute(text("ANALYZE document_chunks"))
    owner.dispose()


def _slowest(run: Callable[[], object], repeat: int = 5) -> float:
    durations = []
    for _ in range(repeat):
        started = time.perf_counter()
        run()
        durations.append(time.perf_counter() - started)
    return max(durations)


def test_search_speed(owner_url: URL, engine: Engine) -> None:
    tenant_id = uuid4()
    _fill(owner_url, tenant_id)
    vector = FakeEmbeddings().embed([QUESTION]).vectors[0]
    with Database(engine).transaction() as session:
        set_tenant_context(session, tenant_id)
        meaning = _slowest(
            lambda: repository.rank_by_meaning(
                session, tenant_id=tenant_id, embedding_model="fake", vector=vector, limit=40
            )
        )
        words = _slowest(
            lambda: repository.rank_by_words(
                session, tenant_id=tenant_id, embedding_model="fake", text=QUESTION, limit=40
            )
        )
    print(f"\n{PASSAGES} passages: meaning {meaning:.2f} s, words {words:.2f} s (slowest of 5)")
    assert meaning + words < MAX_SECONDS
