"""Reads usage. Nothing here returns who caused it."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, Select, cast, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.modules.usage.models import TenantBudget, UsageRecord


@dataclass(frozen=True, slots=True)
class Totals:
    calls: int
    input_tokens: int
    output_tokens: int
    cost_nano_usd: int
    # Calls whose price was unknown. The cost leaves them out.
    unpriced_calls: int


type Group = tuple[str, str, str]

_TOTALS = (
    func.count(),
    func.coalesce(func.sum(UsageRecord.input_tokens), 0),
    func.coalesce(func.sum(UsageRecord.output_tokens), 0),
    func.coalesce(func.sum(UsageRecord.cost_nano_usd), 0),
    func.count().filter(UsageRecord.cost_nano_usd.is_(None)),
)


def own_budget(session: Session, tenant_id: UUID) -> int | None:
    return session.scalar(
        select(TenantBudget.monthly_nano_usd).where(TenantBudget.tenant_id == tenant_id)
    )


def spent_since(session: Session, tenant_id: UUID, since: datetime) -> int:
    query = select(func.sum(UsageRecord.cost_nano_usd)).where(
        UsageRecord.tenant_id == tenant_id, UsageRecord.created_at >= since
    )
    return int(session.scalar(query) or 0)


def total_since(session: Session, since: datetime) -> int:
    """All organizations together, from a function that reveals only this number."""
    return int(session.scalar(select(func.total_cost_since(since))) or 0)


def _between(tenant_id: UUID, start: datetime, end: datetime) -> Select[UsageRecord]:
    return select(UsageRecord).where(
        UsageRecord.tenant_id == tenant_id,
        UsageRecord.created_at >= start,
        UsageRecord.created_at < end,
    )


def by_day(
    session: Session, tenant_id: UUID, start: datetime, end: datetime
) -> list[tuple[date, Totals]]:
    day = cast(func.timezone("UTC", UsageRecord.created_at), Date)
    query = _between(tenant_id, start, end).with_only_columns(day, *_TOTALS)
    rows = session.execute(query.group_by(day).order_by(day))
    return [(row[0], _totals(row[1:])) for row in rows]


def by_model(
    session: Session, tenant_id: UUID, start: datetime, end: datetime
) -> list[tuple[Group, Totals]]:
    """The most expensive first."""
    group = (UsageRecord.operation, UsageRecord.provider, UsageRecord.model)
    query = _between(tenant_id, start, end).with_only_columns(*group, *_TOTALS)
    rows = session.execute(query.group_by(*group).order_by(_TOTALS[3].desc(), *group))
    return [((row[0], row[1], row[2]), _totals(row[3:])) for row in rows]


def list_page(
    session: Session, tenant_id: UUID, start: datetime, end: datetime, page: PageParams
) -> tuple[Sequence[UsageRecord], int]:
    query = _between(tenant_id, start, end)
    rows = session.scalars(
        query.order_by(UsageRecord.created_at.desc(), UsageRecord.id)
        .limit(page.limit)
        .offset(page.offset)
    ).all()
    return rows, session.scalar(query.with_only_columns(func.count())) or 0


def _totals(values: Sequence[int]) -> Totals:
    # PostgreSQL returns sums as decimals.
    return Totals(*(int(value) for value in values))
