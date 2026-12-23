"""Celery application. Run with `celery -A app.workers.celery_app worker`."""

from celery import Celery

from app.core.config import Settings, get_settings


def create_celery(settings: Settings) -> Celery:
    redis_url = settings.redis_url.get_secret_value()
    celery = Celery(settings.app_name, broker=redis_url, backend=redis_url)
    celery.conf.update(
        # JSON only: pickle would let anyone who can write to Redis run code.
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        # Redeliver work if a worker dies mid-task. Tasks must be idempotent.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=300,
        task_time_limit=330,
        result_expires=3600,
        broker_connection_retry_on_startup=True,
    )
    return celery


celery_app = create_celery(get_settings())


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Proves the broker, worker and result backend work together."""
    return "pong"
