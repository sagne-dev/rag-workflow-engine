"""Celery application. Run with `celery -A app.workers.celery_app worker` or `beat`."""

from collections.abc import Callable

from celery.signals import setup_logging, worker_process_init, worker_process_shutdown

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.telemetry import start_telemetry
from app.infrastructure.queue.celery_factory import create_celery

celery_app = create_celery(get_settings())
_stop_telemetry: Callable[[], None] | None = None


@setup_logging.connect  # type: ignore[untyped-decorator]
def _configure_logging(**_: object) -> None:
    """Use the application's JSON logs, which emit only approved fields."""
    configure_logging(get_settings().log_level)


@worker_process_init.connect  # type: ignore[untyped-decorator]
def _start_telemetry(**_: object) -> None:
    """In each forked process, because the thread that sends does not survive forking."""
    global _stop_telemetry
    _stop_telemetry = start_telemetry(get_settings(), "worker")


@worker_process_shutdown.connect  # type: ignore[untyped-decorator]
def _send_remaining_telemetry(**_: object) -> None:
    if _stop_telemetry:
        _stop_telemetry()


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Proves the broker, worker and result backend work together."""
    return "pong"
