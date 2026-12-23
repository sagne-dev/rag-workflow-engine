"""Keeps account of requests to the chat provider."""

import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.permissions import TenantActor
from app.modules.llm.chat import ChatProvider, ChatUnavailableError
from app.modules.usage import service as usage

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ModelCall:
    """What one request to the provider cost."""

    operation: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


def record(
    session: Session, actor: TenantActor, chat: ChatProvider, calls: Iterable[ModelCall]
) -> None:
    for call in calls:
        usage.record(
            session,
            tenant_id=actor.tenant_id,
            user_id=actor.user_id,
            operation=call.operation,
            provider=chat.name,
            model=chat.model,
            input_tokens=call.input_tokens,
            output_tokens=call.output_tokens,
            latency_ms=call.latency_ms,
        )


def log_unavailable(exc: ChatUnavailableError) -> None:
    """Name the cause for operators. Its message may contain document text, so omit it."""
    logger.warning(
        "AI provider unavailable", extra={"error_type": type(exc.__cause__ or exc).__name__}
    )


def milliseconds_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
