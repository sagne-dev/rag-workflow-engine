"""Google's embeddings, and how long the client waits. No network, no key."""

import json
from collections.abc import Callable, Sequence
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.infrastructure.providers.gemini_client import (
    GeminiClient,
    GeminiLimitError,
    GeminiUnavailableError,
)
from app.infrastructure.providers.gemini_embeddings import GeminiEmbeddings
from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingLimitReachedError,
    EmbeddingRejectedError,
    EmbeddingUnavailableError,
)

type Handler = Callable[[httpx2.Request], httpx2.Response]


def _client(handler: Handler, pauses: list[float] | None = None) -> GeminiClient:
    return GeminiClient(
        SecretStr("s3cret"),
        timeout=1,
        max_retries=0 if pauses is None else 2,
        max_pause=30,
        transport=httpx2.MockTransport(handler),
        sleep=([] if pauses is None else pauses).append,
    )


def _error(status: int, name: str, **detail: str) -> httpx2.Response:
    return httpx2.Response(
        status, json={"error": {"code": status, "status": name, "details": [detail]}}
    )


def _in_turn(replies: Sequence[httpx2.Response]) -> Handler:
    waiting = iter(replies)
    return lambda _: next(waiting)


@pytest.mark.parametrize(
    ("is_question", "start"),
    [(True, "task: search result | query: "), (False, "title: none | text: ")],
)
def test_embeddings_keep_the_order_of_the_texts(is_question: bool, start: str) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1beta/models/gemini-embedding-2:batchEmbedContents"
        requests = json.loads(request.content)["requests"]
        assert [item["content"]["parts"][0]["text"] for item in requests] == [
            f"{start}a",
            f"{start}b",
        ]
        assert {item["outputDimensionality"] for item in requests} == {EMBEDDING_DIMENSIONS}
        assert {item["model"] for item in requests} == {"models/gemini-embedding-2"}
        return httpx2.Response(
            200,
            json={
                "embeddings": [{"values": [0.0]}, {"values": [1.0]}],
                "usageMetadata": {"promptTokenCount": 7},
            },
        )

    result = GeminiEmbeddings(_client(handler)).embed(["a", "b"], is_question=is_question)
    assert result.vectors == [[0.0], [1.0]]
    assert result.input_tokens == 7


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (_error(400, "INVALID_ARGUMENT"), EmbeddingRejectedError),
        (_error(400, "INVALID_ARGUMENT", reason="API_KEY_INVALID"), EmbeddingUnavailableError),
        (_error(400, "FAILED_PRECONDITION"), EmbeddingUnavailableError),
        (_error(403, "PERMISSION_DENIED"), EmbeddingUnavailableError),
        (_error(429, "RESOURCE_EXHAUSTED"), EmbeddingLimitReachedError),
        (_error(500, "INTERNAL"), EmbeddingUnavailableError),
        (httpx2.Response(502, text="<html>"), EmbeddingUnavailableError),
        (httpx2.Response(200, json={}), EmbeddingUnavailableError),
    ],
)
def test_only_refused_text_is_the_documents_fault(
    reply: httpx2.Response, error: type[Exception]
) -> None:
    with pytest.raises(error):
        GeminiEmbeddings(_client(lambda _: reply)).embed(["a"])


def test_it_waits_as_long_as_google_asks() -> None:
    pauses: list[float] = []
    replies = [
        _error(429, "RESOURCE_EXHAUSTED", retryDelay="12.5s"),
        _error(503, "UNAVAILABLE"),
        httpx2.Response(200, json={"ok": True}),
    ]
    reply: dict[str, Any] = _client(_in_turn(replies), pauses).call("m", "x", {})
    assert reply == {"ok": True}
    assert pauses == [13.5, 4.0]


def test_it_does_not_wait_too_long() -> None:
    pauses: list[float] = []
    replies = [_error(429, "RESOURCE_EXHAUSTED", retryDelay="3600s")]
    with pytest.raises(GeminiLimitError):
        _client(_in_turn(replies), pauses).call("m", "x", {})
    assert pauses == []


def test_it_gives_up_after_some_tries_without_revealing_the_key() -> None:
    pauses: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("down", request=request)

    with pytest.raises(GeminiUnavailableError) as error:
        _client(handler, pauses).call("m", "x", {})
    assert pauses == [2.0, 4.0]
    assert "s3cret" not in repr(error.value) + repr(error.value.__cause__)
