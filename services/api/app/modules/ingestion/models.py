"""Searchable chunks and the durable list of work waiting for a worker."""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Computed, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UuidPk, text_enum
from app.infrastructure.database.vector import Vector
from app.modules.llm.embeddings import EMBEDDING_DIMENSIONS


def _document_fk() -> ForeignKeyConstraint:
    """Includes the tenant, so a row can never point at another tenant's document."""
    return ForeignKeyConstraint(
        ["document_id", "tenant_id"], ["documents.id", "documents.tenant_id"], ondelete="CASCADE"
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (_document_fk(), UniqueConstraint("document_id", "chunk_index"))

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[UUID]
    chunk_index: Mapped[int]
    page_number: Mapped[int | None]
    content: Mapped[str]
    content_hash: Mapped[str]
    embedding: Mapped[Sequence[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    embedding_model: Mapped[str]
    # The words of `content`, maintained by the database.
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("strip(to_tsvector('simple'::regconfig, content))", persisted=True),
        nullable=True,
        deferred=True,
    )
    created_at: Mapped[CreatedAt]


class JobKind(StrEnum):
    INDEX = "index"
    DELETE = "delete"


class IngestionJob(Base):
    """At most one per document; the row is removed when the work is finished.

    `claim_id` identifies the worker run that owns the job. A run may only save its
    result while the job still carries its claim.
    """

    __tablename__ = "ingestion_jobs"
    __table_args__ = (_document_fk(),)

    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    kind: Mapped[JobKind] = mapped_column(text_enum(JobKind, "kind"))
    attempts: Mapped[int] = mapped_column(default=0)
    claim_id: Mapped[UUID | None]
    available_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
