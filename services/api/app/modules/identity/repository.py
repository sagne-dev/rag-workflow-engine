"""Persistence for user accounts."""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.identity.models import User


def find_by_login(session: Session, *, issuer: str, subject: str) -> User | None:
    return session.scalar(select(User).where(User.issuer == issuer, User.subject == subject))


def insert_if_absent(
    session: Session, *, issuer: str, subject: str, email: str, display_name: str | None
) -> None:
    """Safe when a new user's first requests arrive at the same time."""
    session.execute(
        insert(User)
        .values(id=uuid4(), issuer=issuer, subject=subject, email=email, display_name=display_name)
        .on_conflict_do_nothing(index_elements=["issuer", "subject"])
    )
