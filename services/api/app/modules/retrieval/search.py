"""Finds the passages of one organization that best match a text."""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import TenantActor
from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingLimitReachedError,
    EmbeddingProvider,
    EmbeddingRejectedError,
    EmbeddingUnavailableError,
)
from app.modules.llm.exceptions import AIUnavailableError
from app.modules.retrieval import repository
from app.modules.retrieval.schemas import Passage
from app.modules.usage import service as usage

# How many passages each of the two rankings contributes.
_CANDIDATES = 40
# The usual constant for reciprocal rank fusion: it keeps first places from dominating.
_RRF_K = 60


@dataclass(frozen=True, slots=True)
class PreparedQuery:
    """A text with its embedding, obtained before a database connection is taken."""

    text: str
    vector: Sequence[float]
    input_tokens: int
    latency_ms: int


@dataclass(frozen=True, slots=True)
class Searcher:
    embedder: EmbeddingProvider

    def prepare(self, text: str) -> PreparedQuery:
        """Ask the provider. Call outside a transaction: this can take seconds."""
        started = time.perf_counter()
        try:
            result = self.embedder.embed([text], is_question=True)
        except (EmbeddingUnavailableError, EmbeddingRejectedError) as exc:
            raise AIUnavailableError(
                limit_reached=isinstance(exc, EmbeddingLimitReachedError)
            ) from exc
        if [len(vector) for vector in result.vectors] != [EMBEDDING_DIMENSIONS]:
            raise AIUnavailableError
        latency_ms = round((time.perf_counter() - started) * 1000)
        return PreparedQuery(text, result.vectors[0], result.input_tokens, latency_ms)

    def find(
        self, session: Session, actor: TenantActor, query: PreparedQuery, *, limit: int
    ) -> list[Passage]:
        """Search by meaning and by words, and record what preparing the query cost."""
        usage.record(
            session,
            tenant_id=actor.tenant_id,
            user_id=actor.user_id,
            operation="query_embedding",
            provider=self.embedder.name,
            model=self.embedder.model,
            input_tokens=query.input_tokens,
            latency_ms=query.latency_ms,
        )
        model = f"{self.embedder.name}/{self.embedder.model}"
        by_meaning = repository.rank_by_meaning(
            session,
            tenant_id=actor.tenant_id,
            embedding_model=model,
            vector=query.vector,
            limit=_CANDIDATES,
        )
        by_words = repository.rank_by_words(
            session,
            tenant_id=actor.tenant_id,
            embedding_model=model,
            text=query.text,
            limit=_CANDIDATES,
        )
        best = fuse(by_meaning, by_words)[:limit]
        found = repository.load(session, tenant_id=actor.tenant_id, chunk_ids=best)
        # A passage can disappear between two queries when its document is replaced.
        return [
            Passage(
                document_id=chunk.document_id,
                filename=filename,
                page_number=chunk.page_number,
                content=chunk.content,
            )
            for chunk, filename in (found[chunk_id] for chunk_id in best if chunk_id in found)
        ]


def fuse(*rankings: Sequence[UUID]) -> list[UUID]:
    """Reciprocal rank fusion: combines rankings whose scores are not comparable."""
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (_RRF_K + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))
