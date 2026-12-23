"""Redis connection used for health checks."""

from redis import Redis

from app.core.config import Settings


def build_redis(settings: Settings) -> Redis:
    return Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def check_redis(client: Redis) -> None:
    """Raise if Redis does not answer a ping."""
    client.ping()
