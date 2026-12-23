"""Tells workers that a document has work waiting."""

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


class CeleryJobPublisher:
    """A hint, not the record of the work: that is the `ingestion_jobs` table.

    A lost message is sent again by the dispatcher, so failing to send is harmless.
    Messages expire quickly to keep repeats from piling up behind a busy worker.
    """

    def __init__(self, celery: Celery) -> None:
        self._celery = celery

    def publish(self, tenant_id: UUID, document_id: UUID) -> None:
        try:
            self._celery.send_task(
                "ingestion.process",
                args=[str(tenant_id), str(document_id)],
                expires=DISPATCH_SECONDS,
                retry=False,
                ignore_result=True,
            )
        except (OperationalError, RedisError) as exc:
            logger.warning("Could not notify workers", extra={"error_type": type(exc).__name__})
