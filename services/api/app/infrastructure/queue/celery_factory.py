"""Celery configuration shared by the API (sending) and the worker (running)."""

from celery import Celery

from app.core.config import Settings

DISPATCH_SECONDS = 15


def create_celery(settings: Settings) -> Celery:
    redis_url = settings.redis_url.get_secret_value()
    celery = Celery(settings.app_name, broker=redis_url, backend=redis_url)
    celery.conf.update(
        include=["app.workers.tasks"],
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
        broker_transport_options={"socket_connect_timeout": 2},
        beat_schedule={
            name: {
                "task": task,
                "schedule": DISPATCH_SECONDS,
                "options": {"expires": DISPATCH_SECONDS},
            }
            for name, task in (
                ("dispatch-ingestion-jobs", "ingestion.dispatch"),
                ("dispatch-workflow-jobs", "workflows.dispatch"),
            )
        },
    )
    return celery
