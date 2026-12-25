"""Embeddings from Google."""

from collections.abc import Sequence

from app.infrastructure.providers.gemini_client import (
    GeminiClient,
    GeminiLimitError,
    GeminiRejectedError,
    GeminiUnavailableError,
)
from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingLimitReachedError,
    EmbeddingRejectedError,
    EmbeddingResult,
    EmbeddingUnavailableError,
)


class GeminiEmbeddings:
    name = "gemini"
    model = "gemini-embedding-2"

    def __init__(self, client: GeminiClient) -> None:
        self._client = client

    def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
        # Google's recommended wording. Changing it means processing all documents again.
        start = "task: search result | query: " if is_question else "title: none | text: "
        requests = [
            {
                "model": f"models/{self.model}",
                "content": {"parts": [{"text": start + text}]},
                "outputDimensionality": EMBEDDING_DIMENSIONS,
            }
            for text in texts
        ]
        try:
            reply = self._client.call(self.model, "batchEmbedContents", {"requests": requests})
        except GeminiRejectedError as exc:
            raise EmbeddingRejectedError from exc
        except GeminiLimitError as exc:
            raise EmbeddingLimitReachedError from exc
        except GeminiUnavailableError as exc:
            raise EmbeddingUnavailableError from exc
        try:
            vectors = [item["values"] for item in reply["embeddings"]]
        except (KeyError, TypeError):
            raise EmbeddingUnavailableError("Unexpected response shape") from None
        usage = reply.get("usageMetadata") or {}
        return EmbeddingResult(vectors=vectors, input_tokens=usage.get("promptTokenCount", 0))
