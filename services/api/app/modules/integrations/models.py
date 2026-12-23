"""Connections from an organization to the systems that receive its requests."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk, text_enum


class Provider(StrEnum):
    GITHUB = "github"
    # Sends nothing. For trying out the app and for tests; refused in production.
    FAKE = "fake"


class Integration(Base):
    """`target` can never change: another place needs another connection.

    So a request approved for one place cannot end up in a different one.
    """

    __tablename__ = "integrations"
    __table_args__ = (
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("tenant_id", "provider", "target"),
        CheckConstraint("provider = 'fake' OR encrypted_token IS NOT NULL", name="token"),
    )

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    provider: Mapped[Provider] = mapped_column(text_enum(Provider, "provider"))
    # For GitHub, `owner/repository`.
    target: Mapped[str]
    encrypted_token: Mapped[bytes | None]
    # Workers reserve their turn here, so that they never send too fast together.
    next_send_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
