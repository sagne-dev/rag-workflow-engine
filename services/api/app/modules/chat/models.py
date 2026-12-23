"""Private conversations. Only the creator can see one, not even an owner or admin."""

from enum import StrEnum
from typing import TypedDict
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk, text_enum


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class Outcome(StrEnum):
    ANSWERED = "answered"
    NOT_FOUND = "not_found"  # The documents do not contain the answer.
    UNVERIFIED = "unverified"  # The provider's citations did not match the documents.


class Part(TypedDict):
    """A question, or one statement of an answer.

    `citations` is the number saved with it. Fewer rows later means that a source
    was deleted.
    """

    text: str
    citations: int


def _parent_fk(column: str, table: str) -> ForeignKeyConstraint:
    """Includes the tenant, so a row can never point into another tenant."""
    return ForeignKeyConstraint(
        [column, "tenant_id"], [f"{table}.id", f"{table}.tenant_id"], ondelete="CASCADE"
    )


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id"),
        Index(None, "tenant_id", "user_id", "updated_at"),
    )

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        _parent_fk("conversation_id", "conversations"),
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("conversation_id", "position"),
    )

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    conversation_id: Mapped[UUID]
    position: Mapped[int]
    role: Mapped[MessageRole] = mapped_column(text_enum(MessageRole, "role"))
    outcome: Mapped[Outcome | None] = mapped_column(text_enum(Outcome, "outcome"))
    parts: Mapped[list[Part]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]


class MessageCitation(Base):
    """An exact quote behind one part of an answer. Erased together with its document."""

    __tablename__ = "message_citations"
    __table_args__ = (
        _parent_fk("message_id", "messages"),
        _parent_fk("document_id", "documents"),
    )

    message_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    part_index: Mapped[int]
    document_id: Mapped[UUID] = mapped_column(index=True)
    page_number: Mapped[int | None]
    quote: Mapped[str]
