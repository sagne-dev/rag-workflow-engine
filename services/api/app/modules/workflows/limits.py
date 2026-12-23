"""Limits on requests, each of which someone has to read."""

from dataclasses import dataclass

from app.core.permissions import TenantActor
from app.infrastructure.queue.rate_limit import RateLimiter


@dataclass(frozen=True, slots=True)
class WorkflowLimits:
    limiter: RateLimiter
    requests_per_minute_per_user: int

    def count_request(self, actor: TenantActor) -> None:
        self.limiter.check(
            f"workflow:user:{actor.user_id}", limit=self.requests_per_minute_per_user
        )
