"""Shows an organization what it used and what that cost."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, TenantActor
from app.modules.documents import repository as documents
from app.modules.documents.upload import UploadLimits
from app.modules.usage import repository
from app.modules.usage.budget import Budget, month_start, next_month
from app.modules.usage.prices import to_usd
from app.modules.usage.repository import Totals
from app.modules.usage.schemas import (
    DayUsage,
    ModelUsage,
    StorageUsage,
    UsageEvent,
    UsageSummary,
)


@dataclass(frozen=True, slots=True)
class UsageReports:
    budget: Budget
    limits: UploadLimits

    def summary(self, session: Session, actor: TenantActor, month: str | None) -> UsageSummary:
        actor.require(Permission.USAGE_VIEW)
        start, end = _period(month)
        tenant_id = actor.tenant_id
        days = repository.by_day(session, tenant_id, start, end)
        models = repository.by_model(session, tenant_id, start, end)
        return UsageSummary(
            month=start.strftime("%Y-%m"),
            resets_at=end,
            budget_usd=to_usd(self.budget.of(session, tenant_id)),
            spent_usd=to_usd(sum(totals.cost_nano_usd for _, totals in days)),
            unpriced_calls=sum(totals.unpriced_calls for _, totals in days),
            days=[DayUsage(day=day, **_shown(totals)) for day, totals in days],
            models=[
                ModelUsage(operation=operation, provider=provider, model=model, **_shown(totals))
                for (operation, provider, model), totals in models
            ],
            storage=StorageUsage(
                used_bytes=documents.stored_bytes(session, tenant_id),
                limit_bytes=self.limits.bytes_per_tenant,
                documents=documents.count(session, tenant_id),
                document_limit=self.limits.documents_per_tenant,
            ),
        )


def list_events(
    session: Session, actor: TenantActor, month: str | None, page: PageParams
) -> Page[UsageEvent]:
    actor.require(Permission.USAGE_VIEW)
    start, end = _period(month)
    rows, total = repository.list_page(session, actor.tenant_id, start, end, page)
    items = [
        UsageEvent(
            created_at=row.created_at,
            operation=row.operation,
            provider=row.provider,
            model=row.model,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            latency_ms=row.latency_ms,
            cost_usd=None if row.cost_nano_usd is None else to_usd(row.cost_nano_usd),
        )
        for row in rows
    ]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def _period(month: str | None) -> tuple[datetime, datetime]:
    if month is None:
        start = month_start(datetime.now(UTC))
    else:
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=UTC)
    return start, next_month(start)


def _shown(totals: Totals) -> dict[str, Any]:
    values = asdict(totals)
    return {**values, "cost_usd": to_usd(values.pop("cost_nano_usd"))}
