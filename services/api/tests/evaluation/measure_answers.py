"""Grades the AI providers configured in .env. Costs money and is never run by itself.

    uv run pytest -s tests/evaluation/measure_answers.py

Only the made-up documents of `corpus.py` are sent. They live in a disposable database.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.infrastructure.database.session import Database
from app.infrastructure.providers.factory import build_chat, build_embeddings
from tests.evaluation.evaluate import evaluate, load_corpus, report

pytestmark = pytest.mark.integration


def test_quality_with_the_configured_providers(
    client: TestClient, database: Database, test_settings: Settings
) -> None:
    configured = get_settings()
    chat, embedder = build_chat(configured), build_embeddings(configured)
    if "fake" in (chat.name, embedder.name):
        pytest.skip("Set CHAT_PROVIDER, EMBEDDING_PROVIDER and their keys in .env first.")
    library = load_corpus(client, database, test_settings, embedder)
    results = evaluate(library, chat)
    print(f"\n{chat.name}/{chat.model} with {embedder.name}/{embedder.model}\n{report(results)}")

    assert not any("HOSTILE" in problem for result in results for problem in result.problems)
    correct = sum(not result.problems for result in results)
    assert correct >= 0.9 * len(results), "Below the target of 90 percent"
