"""Records what AI providers charged for, whether or not the result was used."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.usage.models import UsageRecord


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
        )
    )
