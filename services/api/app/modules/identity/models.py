"""User accounts. Global: a user can belong to several tenants."""

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk


class User(Base):
    __tablename__ = "users"
    # Email is not unique: two login providers can report the same address.
    __table_args__ = (UniqueConstraint("issuer", "subject"),)

    id: Mapped[UuidPk]
    issuer: Mapped[str]
    subject: Mapped[str]
    email: Mapped[str]
    display_name: Mapped[str | None]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
