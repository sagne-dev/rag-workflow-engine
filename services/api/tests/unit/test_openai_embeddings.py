import json
from collections.abc import Callable

import httpx2
import pytest
from openai import OpenAI

from app.infrastructure.providers.openai_embeddings import OpenAIEmbeddings
from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingRejectedError,
    EmbeddingUnavailableError,
)


def _provider(handler: Callable[[httpx2.Request], httpx2.Response]) -> OpenAIEmbeddings:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return OpenAIEmbeddings(OpenAI(api_key="test", http_client=client, max_retries=0))


def test_vectors_are_returned_in_input_order() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert (body["model"], body["input"]) == ("text-embedding-3-small", ["a", "b"])
        assert body["dimensions"] == EMBEDDING_DIMENSIONS
        data = [
            {"object": "embedding", "index": index, "embedding": [float(index)]} for index in (1, 0)
        ]
        usage = {"prompt_tokens": 7, "total_tokens": 7}
        return httpx2.Response(
            200, json={"object": "list", "model": "m", "data": data, "usage": usage}
        )

    result = _provider(handler).embed(["a", "b"])
    assert result.vectors == [[0.0], [1.0]]
    assert result.input_tokens == 7


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, EmbeddingRejectedError),
        (401, EmbeddingUnavailableError),
        (429, EmbeddingUnavailableError),
        (500, EmbeddingUnavailableError),
    ],
)
def test_errors_are_temporary_unless_the_text_was_refused(
    status: int, error: type[Exception]
) -> None:
    provider = _provider(lambda _: httpx2.Response(status, json={"error": {"message": "x"}}))
    with pytest.raises(error):
        provider.embed(["a"])


def test_connection_failure_is_temporary() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("down", request=request)

    with pytest.raises(EmbeddingUnavailableError):
        _provider(handler).embed(["a"])
