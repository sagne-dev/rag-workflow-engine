"""Celery application. Run with `celery -A app.workers.celery_app worker` or `beat`."""

from celery.signals import setup_logging

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.infrastructure.queue.celery_factory import create_celery

celery_app = create_celery(get_settings())


@setup_logging.connect  # type: ignore[untyped-decorator]
def _configure_logging(**_: object) -> None:
    """Use the application's JSON logs, which emit only approved fields."""
    configure_logging(get_settings().log_level)


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Proves the broker, worker and result backend work together."""
    return "pong"
