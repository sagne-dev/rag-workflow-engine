"""Embeddings from OpenAI."""

from collections.abc import Sequence

import openai

from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingRejectedError,
    EmbeddingResult,
    EmbeddingUnavailableError,
)


class OpenAIEmbeddings:
    name = "openai"
    model = "text-embedding-3-small"

    def __init__(self, client: openai.OpenAI) -> None:
        self._client = client

    def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
        try:
            response = self._client.embeddings.create(
                model=self.model, input=list(texts), dimensions=EMBEDDING_DIMENSIONS
            )
        except (openai.BadRequestError, openai.UnprocessableEntityError) as exc:
            raise EmbeddingRejectedError from exc
        except openai.OpenAIError as exc:
            # Includes a wrong key or an empty balance: not the document's fault, and
            # worth retrying once an operator has fixed it.
            raise EmbeddingUnavailableError from exc
        ordered = sorted(response.data, key=lambda item: item.index)
        return EmbeddingResult(
            vectors=[item.embedding for item in ordered],
            input_tokens=response.usage.prompt_tokens,
        )
