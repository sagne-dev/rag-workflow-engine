"""Request limits shared by all API processes through Redis."""

import time
from http import HTTPStatus

from redis import Redis
from redis.exceptions import RedisError

from app.core.errors import AppError

MINUTE = 60
DAY = 24 * 60 * MINUTE


class RateLimitedError(AppError):
    status_code = HTTPStatus.TOO_MANY_REQUESTS
    code = "RATE_LIMITED"

    def __init__(self, retry_after: int) -> None:
        when = "shortly" if retry_after <= MINUTE else "tomorrow"
        super().__init__(f"Too many requests. Try again {when}.")
        self.headers = {"Retry-After": str(retry_after)}


class RateLimitUnavailableError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "TEMPORARILY_UNAVAILABLE"

    def __init__(self) -> None:
        super().__init__("This action is temporarily unavailable. Try again shortly.")


class RateLimiter:
    """Counts per clock minute or UTC day.

    A burst across the boundary can therefore reach twice the limit.
    """

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def check(self, name: str, *, limit: int, window: int = MINUTE) -> None:
        """Count one request against `name`. Refuses when Redis cannot be asked."""
        now = int(time.time())
        key = f"rate:{name}:{window}:{now // window}"
        try:
            with self._redis.pipeline() as pipeline:
                pipeline.incr(key)
                pipeline.expire(key, 2 * window)
                count = int(pipeline.execute()[0])
        except RedisError:
            raise RateLimitUnavailableError from None
        if count > limit:
            raise RateLimitedError(retry_after=window - now % window)
