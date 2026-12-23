"""Uploaded documents. The file itself lives in private storage."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk, text_enum


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETING = "deleting"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id"),
        Index(None, "tenant_id", "created_at"),
        Index(
            "uq_documents_content",
            "tenant_id",
            "content_sha256",
            unique=True,
            postgresql_where=text("status <> 'deleting'"),
        ),
    )

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str]
    media_type: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_sha256: Mapped[str]
    status: Mapped[DocumentStatus] = mapped_column(
        text_enum(DocumentStatus, "status"), default=DocumentStatus.QUEUED
    )
    error_code: Mapped[str | None]
    page_count: Mapped[int | None]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    indexed_at: Mapped[datetime | None]

    @property
    def storage_key(self) -> str:
        """Built only from server-generated IDs, never from the uploaded filename."""
        return f"{self.tenant_id}/{self.id}"
