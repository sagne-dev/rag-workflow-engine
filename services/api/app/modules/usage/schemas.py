"""Response shapes for usage. They deliberately do not say who caused it."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field

# For example "2026-12".
Month = Annotated[str, Field(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")]


class UsageTotals(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced_calls: int


class DayUsage(UsageTotals):
    day: date


class ModelUsage(UsageTotals):
    operation: str
    provider: str
    model: str


class StorageUsage(BaseModel):
    used_bytes: int
    limit_bytes: int
    documents: int
    document_limit: int


class UsageSummary(BaseModel):
    """Costs are estimates in US dollars. Months and days follow UTC."""

    month: str
    resets_at: datetime
    budget_usd: float
    spent_usd: float
    unpriced_calls: int
    days: list[DayUsage]
    models: list[ModelUsage]
    storage: StorageUsage


class UsageEvent(BaseModel):
    created_at: datetime
    operation: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float | None
