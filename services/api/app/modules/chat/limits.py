"""Limits on questions and searches, which cost money and database time."""

from dataclasses import dataclass
from http import HTTPStatus

from app.core.errors import AppError
from app.core.permissions import TenantActor
from app.infrastructure.queue.rate_limit import DAY, RateLimiter


class QuestionTooLongError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "QUESTION_TOO_LONG"

    def __init__(self, limit: int) -> None:
        super().__init__(f"Use at most {limit} characters.")


@dataclass(frozen=True, slots=True)
class ChatLimits:
    limiter: RateLimiter
    max_question_chars: int
    searches_per_minute_per_user: int
    questions_per_minute_per_user: int
    questions_per_day_per_tenant: int

    def check_text(self, text: str) -> None:
        if len(text) > self.max_question_chars:
            raise QuestionTooLongError(self.max_question_chars)

    def count_search(self, actor: TenantActor) -> None:
        self.limiter.check(f"search:user:{actor.user_id}", limit=self.searches_per_minute_per_user)

    def count_question(self, actor: TenantActor) -> None:
        self.limiter.check(
            f"question:user:{actor.user_id}", limit=self.questions_per_minute_per_user
        )
        self.limiter.check(
            f"question:tenant:{actor.tenant_id}",
            limit=self.questions_per_day_per_tenant,
            window=DAY,
        )
