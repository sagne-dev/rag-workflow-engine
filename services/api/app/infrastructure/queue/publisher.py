"""Tells workers that a document or a request has work waiting."""

import logging
from typing import Protocol
from uuid import UUID

from celery import Celery
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from app.infrastructure.queue.celery_factory import DISPATCH_SECONDS

logger = logging.getLogger(__name__)


class JobPublisher(Protocol):
    def publish(self, tenant_id: UUID, document_id: UUID) -> None: ...

    def publish_run(self, tenant_id: UUID, run_id: UUID) -> None: ...


class CeleryJobPublisher:
    """A hint, not the record of the work: those are the tables of jobs.

    A lost message is sent again by the dispatcher, so failing to send is harmless.
    Messages expire quickly to keep repeats from piling up behind a busy worker.
    """

    def __init__(self, celery: Celery) -> None:
        self._celery = celery

    def publish(self, tenant_id: UUID, document_id: UUID) -> None:
        self._send("ingestion.process", tenant_id, document_id)

    def publish_run(self, tenant_id: UUID, run_id: UUID) -> None:
        self._send("workflows.process", tenant_id, run_id)

    def _send(self, task: str, *ids: UUID) -> None:
        try:
            self._celery.send_task(
                task,
                args=[str(item) for item in ids],
                expires=DISPATCH_SECONDS,
                retry=False,
                ignore_result=True,
            )
        except (OperationalError, RedisError) as exc:
            logger.warning("Could not notify workers", extra={"error_type": type(exc).__name__})
