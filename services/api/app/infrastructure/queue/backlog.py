"""How much work is due but not taken yet."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.infrastructure.database.session import set_job_dispatch_context


@dataclass(frozen=True, slots=True)
class Backlog:
    due: int
    oldest_seconds: float


def measure_backlog(session: Session, available_at: InstrumentedAttribute[Any]) -> Backlog:
    """In every tenant together. Healthy jobs wait for seconds."""
    set_job_dispatch_context(session)
    waited = func.extract("epoch", func.now() - func.min(available_at))
    due, oldest = session.execute(
        select(func.count(), waited).where(available_at <= func.now())
    ).one()
    return Backlog(due, float(oldest or 0))
