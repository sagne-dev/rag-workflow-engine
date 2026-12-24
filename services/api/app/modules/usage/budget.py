"""Stops AI use once the month's money is spent."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.usage import repository
from app.modules.usage.exceptions import BudgetReachedError, ServiceBudgetReachedError


@dataclass(frozen=True, slots=True)
class Budget:
    """Ask before calling a provider and record the cost afterwards.

    What a request will cost is unknown until it is answered, so requests that are under
    way when the budget runs out still finish. Few can be, so the excess is small.
    """

    default_nano_usd: int
    # For all organizations together. Unset means no such limit.
    total_nano_usd: int | None

    def of(self, session: Session, tenant_id: UUID) -> int:
        own = repository.own_budget(session, tenant_id)
        return self.default_nano_usd if own is None else own

    def require(self, session: Session, tenant_id: UUID) -> None:
        since = month_start(datetime.now(UTC))
        budget = self.of(session, tenant_id)
        if repository.spent_since(session, tenant_id, since) >= budget:
            raise BudgetReachedError
        total = self.total_nano_usd
        if total is not None and repository.total_since(session, since) >= total:
            raise ServiceBudgetReachedError


def month_start(moment: datetime) -> datetime:
    """Months follow UTC, so that they begin at the same time for everyone."""
    return moment.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month(start: datetime) -> datetime:
    year, month = divmod(start.year * 12 + start.month, 12)
    return start.replace(year=year, month=month + 1)
