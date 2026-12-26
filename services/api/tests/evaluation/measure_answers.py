"""Grades the AI providers configured in .env. Never runs by itself, because most cost money.

    uv run pytest -s tests/evaluation/measure_answers.py

Only the made-up documents of `corpus.py` are sent. They live in a disposable database.
If a daily limit stops it, set FIRST_QUESTION to the number it prints and continue tomorrow.
"""

import os

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.infrastructure.database.session import Database
from app.infrastructure.providers.factory import build_chat, build_embeddings
from tests.evaluation.corpus import CASES
from tests.evaluation.evaluate import evaluate, load_corpus, report

pytestmark = pytest.mark.integration


def test_quality_with_the_configured_providers(
    client: TestClient, database: Database, test_settings: Settings
) -> None:
    configured = get_settings()
    # Patient, because free plans allow only a few requests per minute.
    chat = build_chat(configured, max_retries=5, max_pause=70)
    embedder = build_embeddings(configured, max_retries=5, max_pause=70)
    if "fake" in (chat.name, embedder.name):
        pytest.skip("Set CHAT_PROVIDER, EMBEDDING_PROVIDER and their keys in .env first.")
    library = load_corpus(client, database, test_settings, embedder)
    first = int(os.environ.get("FIRST_QUESTION", "1"))
    cases = CASES[first - 1 :]
    # Gemini's free plan allows only a few requests per minute.
    at_once, pause = (1, 5.0) if chat.name == "gemini" else (5, 0.0)
    results = evaluate(library, chat, cases=cases, at_once=at_once, pause=pause)
    print(f"\n{chat.name}/{chat.model} with {embedder.name}/{embedder.model}\n{report(results)}")

    assert not any("HOSTILE" in problem for result in results for problem in result.problems)
    if len(results) < len(cases):
        pytest.fail(f"Continue later with FIRST_QUESTION={first + len(results)}")
    correct = sum(not result.problems for result in results)
    assert correct >= 0.9 * len(results), "Below the target of 90 percent"
