"""Records what AI providers charged for, whether or not the result was used."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.telemetry import count_ai_call
from app.modules.usage.models import UsageRecord
from app.modules.usage.prices import price_of, to_usd


def record(
    session: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    operation: str,
    provider: str,
    model: str,
    input_tokens: int,
    latency_ms: int,
    output_tokens: int = 0,
) -> None:
    price = price_of(provider, model)
    cost = price.cost(input_tokens, output_tokens) if price else None
    session.add(
        UsageRecord(
            tenant_id=tenant_id,
            user_id=user_id,
            operation=operation,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost_nano_usd=cost,
        )
    )
    count_ai_call(
        operation=operation,
        provider=provider,
        model=model,
        seconds=latency_ms / 1000,
        cost_usd=to_usd(cost or 0),
    )
