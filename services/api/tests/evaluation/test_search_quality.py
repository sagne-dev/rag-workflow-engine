"""Checks search, and the grading itself, without a real AI provider.

The local stand-ins understand no meaning, so this says nothing about answer quality.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.infrastructure.database.session import Database
from app.infrastructure.providers.fake_chat import FakeChat
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from tests.evaluation.corpus import CASES, DOCUMENTS
from tests.evaluation.evaluate import evaluate, load_corpus, report

pytestmark = pytest.mark.integration


def test_search_finds_the_right_documents_among_similar_ones(
    client: TestClient, database: Database, test_settings: Settings
) -> None:
    library = load_corpus(client, database, test_settings, FakeEmbeddings())
    results = evaluate(library, FakeChat())
    print(report(results))
    missed = [
        result.case.question
        for result in results
        if not result.found_sources and not result.case.needs_meaning
    ]
    assert missed == []
    # Real quotes only: even a model that understands nothing cannot get past the check.
    assert not any("unverified" in problem for result in results for problem in result.problems)


def test_the_questions_match_the_documents() -> None:
    for case in CASES:
        text = " ".join(DOCUMENTS[name] for name in case.sources).lower()
        for fact in case.facts:
            assert any(item in text for item in fact.split("|")), (case.question, fact)
