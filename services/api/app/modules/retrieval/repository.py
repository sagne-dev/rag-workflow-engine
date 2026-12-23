"""Ranks one organization's passages. Runs without an approximate index on purpose:
results are exact, and measured fast enough (see tests/performance).
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, Text, cast, func, literal, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from app.infrastructure.database.vector import Vector
from app.modules.documents.models import Document, DocumentStatus
from app.modules.ingestion.models import DocumentChunk
from app.modules.llm.embeddings import EMBEDDING_DIMENSIONS

# Each word is compared with every passage, so a long question must not add hundreds.
_MAX_WORDS = 16


def _searchable(tenant_id: UUID, embedding_model: str) -> tuple[ColumnElement[bool], ...]:
    """Passages stay searchable while their document is being processed again."""
    visible = select(Document.id).where(
        Document.tenant_id == tenant_id, Document.status != DocumentStatus.DELETING
    )
    return (
        DocumentChunk.tenant_id == tenant_id,
        DocumentChunk.embedding_model == embedding_model,
        DocumentChunk.document_id.in_(visible),
    )


def rank_by_meaning(
    session: Session,
    *,
    tenant_id: UUID,
    embedding_model: str,
    vector: Sequence[float],
    limit: int,
) -> Sequence[UUID]:
    distance = DocumentChunk.embedding.op("<=>")(cast(vector, Vector(EMBEDDING_DIMENSIONS)))
    return session.scalars(
        select(DocumentChunk.id)
        .where(*_searchable(tenant_id, embedding_model))
        .order_by(distance, DocumentChunk.id)
        .limit(limit)
    ).all()


def rank_by_words(
    session: Session, *, tenant_id: UUID, embedding_model: str, text: str, limit: int
) -> Sequence[UUID]:
    """Passages sharing the most, and the rarest, words with the text.

    PostgreSQL's own ranking ignores how common a word is, so "the" would count as
    much as "refund".
    """
    searchable = _searchable(tenant_id, embedding_model)
    word = func.unnest(func.tsvector_to_array(func.to_tsvector("simple", text))).column_valued(
        "word"
    )
    words = (
        select(word, _exact_word(word).label("query"))
        .order_by(func.length(word).desc(), word)
        .limit(_MAX_WORDS)
        .cte("words")
        .prefix_with("MATERIALIZED")  # Otherwise each query is built again per passage.
    )
    matches = (
        select(DocumentChunk.id.label("chunk_id"), words.c.word)
        .join(words, DocumentChunk.search_vector.op("@@")(words.c.query))
        .where(*searchable)
        .cte("matches")
        .prefix_with("MATERIALIZED")
    )
    total = select(func.count()).select_from(DocumentChunk).where(*searchable).scalar_subquery()
    rarity = (
        select(matches.c.word, func.ln(1 + total * 1.0 / func.count()).label("weight"))
        .group_by(matches.c.word)
        .cte("rarity")
    )
    return session.scalars(
        select(matches.c.chunk_id)
        .join(rarity, rarity.c.word == matches.c.word)
        .group_by(matches.c.chunk_id)
        .order_by(func.sum(rarity.c.weight).desc(), matches.c.chunk_id)
        .limit(limit)
    ).all()


def _exact_word(word: ColumnElement[str]) -> ColumnElement[str]:
    """Quoted, so that no character in the word acts as a search operator."""
    escaped = func.replace(func.replace(word, "\\", "\\\\"), "'", "''")
    return cast(literal("'", Text) + escaped + literal("'", Text), TSQUERY)


def load(
    session: Session, *, tenant_id: UUID, chunk_ids: Sequence[UUID]
) -> dict[UUID, tuple[DocumentChunk, str]]:
    rows = session.execute(
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.tenant_id == tenant_id, DocumentChunk.id.in_(chunk_ids))
    )
    return {chunk.id: (chunk, filename) for chunk, filename in rows}
