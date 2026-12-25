"""Searching indexed documents through the API."""

import logging
from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.modules.llm.embeddings import EmbeddingResult, EmbeddingUnavailableError
from app.modules.retrieval import repository
from app.modules.retrieval.search import Searcher
from tests.api_client import ApiUser, add_member, error_of
from tests.library import Library, open_library
from tests.pdf import make_pdf

pytestmark = pytest.mark.integration


@pytest.fixture
def library(client: TestClient, database: Database, test_settings: Settings) -> Library:
    return open_library(database, test_settings, ApiUser(client, "owner"))


def _search(library: Library, query: str, **options: object) -> list[dict[str, object]]:
    body = {"query": query, **options}
    response = library.owner.call("POST", library.tenant_id, "/search", body)
    assert response.status_code == 200, response.text
    items: list[dict[str, object]] = response.json()["items"]
    return items


def test_finds_the_passage_with_its_source(library: Library) -> None:
    library.add("other.txt", "Parking is behind the building.")
    pages = ["Opening hours are nine to five.", "Refunds are paid within 14 days."]
    document_id = library.add("policy.pdf", make_pdf(pages))
    assert _search(library, "When are refunds paid?", limit=1) == [
        {
            "document_id": document_id,
            "filename": "policy.pdf",
            "page_number": 2,
            "content": "Refunds are paid within 14 days.",
        }
    ]
    assert len(_search(library, "When are refunds paid?")) == 3
    [record] = [row for row in library.usage() if row.operation == "query_embedding"][:1]
    assert (record.input_tokens, record.output_tokens) == (4, 0)


def test_rare_words_count_more_than_common_ones(library: Library) -> None:
    for number in range(6):
        library.add(f"{number}.txt", f"what is the best way to reach office {number}")
    target = library.add("target.txt", "the zirconium order")
    tenant_id = UUID(library.tenant_id)
    with library.database.transaction() as session:
        set_tenant_context(session, tenant_id)
        ranked = repository.rank_by_words(
            session,
            tenant_id=tenant_id,
            embedding_model="fake/shared-words-v1",
            text="what is the zirconium",  # The others share three words, the target two.
            limit=9,
        )
        found = repository.load(session, tenant_id=tenant_id, chunk_ids=ranked)
    assert len(ranked) == 7
    assert str(found[ranked[0]][0].document_id) == target


@pytest.mark.parametrize(
    "query",
    ["it's 100% 'quoted'", "a\\b & | ! :* <-> (", "\\", "'", "http://x.test/a?b=c&d='", "ß"],
)
def test_search_operators_are_plain_text(library: Library, query: str) -> None:
    library.add("a.txt", "anything")
    assert len(_search(library, query)) == 1


def test_quoted_words_still_match(library: Library) -> None:
    library.add("a.txt", "see http://x.test/a?b='c' for more")
    library.add("b.txt", "unrelated")
    [best] = _search(library, "http://x.test/a?b='c'", limit=1)
    assert best["filename"] == "a.txt"


def test_deleted_documents_disappear_at_once(library: Library) -> None:
    document_id = library.add("a.txt", "Refunds take 14 days.")
    library.owner.documents("DELETE", library.tenant_id, f"/{document_id}")
    assert _search(library, "refunds") == []


def test_a_document_stays_searchable_while_reprocessed(library: Library) -> None:
    document_id = library.add("a.txt", "Refunds take 14 days.")
    response = library.owner.documents("POST", library.tenant_id, f"/{document_id}/reprocess")
    assert response.json()["status"] == "queued"
    assert len(_search(library, "refunds")) == 1


def test_passages_of_another_embedding_model_are_ignored(
    library: Library, client: TestClient
) -> None:
    """Vectors of two models cannot be compared."""

    class NewModel(FakeEmbeddings):
        model = "v2"

    library.add("a.txt", "Refunds take 14 days.")
    _app(client).state.searcher = Searcher(NewModel())
    assert _search(library, "refunds") == []


def _app(client: TestClient) -> FastAPI:
    app = client.app
    assert isinstance(app, FastAPI)
    return app


def test_every_role_may_search(library: Library, client: TestClient, database: Database) -> None:
    library.add("a.txt", "Refunds take 14 days.")
    viewer = ApiUser(client, "viewer")
    add_member(database, library.tenant_id, viewer, Role.VIEWER)
    response = viewer.call("POST", library.tenant_id, "/search", {"query": "refunds"})
    assert len(response.json()["items"]) == 1


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"query": "  "}, "VALIDATION_ERROR"),
        ({"query": "a\x00b"}, "VALIDATION_ERROR"),
        ({"query": "a", "limit": 21}, "VALIDATION_ERROR"),
        ({"query": "a" * 2001}, "QUESTION_TOO_LONG"),
    ],
)
def test_invalid_searches_are_refused(library: Library, body: dict[str, object], code: str) -> None:
    response = library.owner.call("POST", library.tenant_id, "/search", body)
    assert error_of(response) == (422, code)


def test_searches_are_limited_per_minute(library: Library, client: TestClient) -> None:
    state = _app(client).state
    state.chat_limits = replace(state.chat_limits, searches_per_minute_per_user=0)
    response = library.owner.call("POST", library.tenant_id, "/search", {"query": "a"})
    assert error_of(response) == (429, "RATE_LIMITED")
    assert int(response.headers["Retry-After"]) <= 60


def test_provider_failure_is_reported_without_details(
    library: Library, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    class Broken(FakeEmbeddings):
        def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
            raise EmbeddingUnavailableError(f"echo {texts[0]}")

    _app(client).state.searcher = Searcher(Broken())
    with caplog.at_level(logging.DEBUG):
        response = library.owner.call("POST", library.tenant_id, "/search", {"query": "secret"})
    assert error_of(response) == (503, "AI_UNAVAILABLE")
    assert "secret" not in response.text + caplog.text
