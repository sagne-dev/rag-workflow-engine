"""Background tasks. Thin: the work itself is in the modules."""

import logging
from collections.abc import Callable
from functools import lru_cache
from uuid import UUID

# Foreign keys resolve only if every model is loaded, including unused ones.
import app.infrastructure.database.registry  # noqa: F401
from app.core.config import get_settings
from app.infrastructure.database.engine import build_engine
from app.infrastructure.database.session import Database
from app.infrastructure.integrations.factory import build_connector
from app.infrastructure.providers.factory import build_budget, build_embeddings
from app.infrastructure.queue.publisher import CeleryJobPublisher
from app.infrastructure.storage.local import LocalFileStorage
from app.modules.ingestion import jobs as ingestion_jobs
from app.modules.ingestion.pipeline import IngestionPipeline
from app.modules.workflows import jobs as workflow_jobs
from app.modules.workflows.runner import WorkflowRunner
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

_DISPATCH_LIMIT = 100


def _guard(work: Callable[[], None]) -> None:
    """Log only the type of an unexpected error; Celery would log its message.

    Nothing is lost: the job stays in the database and is sent again.
    """
    try:
        work()
    except Exception as exc:
        logger.error("Task failed", extra={"error_type": type(exc).__name__})


@lru_cache
def _database() -> Database:
    # On first use, not on import: connections must not be shared between the
    # worker's forked processes.
    return Database(build_engine(get_settings()))


@lru_cache
def _pipeline() -> IngestionPipeline:
    settings = get_settings()
    return IngestionPipeline(
        database=_database(),
        storage=LocalFileStorage(settings.local_storage_path),
        embedder=build_embeddings(settings),
        max_pdf_pages=settings.max_pdf_pages,
        budget=build_budget(settings),
    )


@lru_cache
def _runner() -> WorkflowRunner:
    return WorkflowRunner(database=_database(), connector=build_connector(get_settings()))


@celery_app.task(name="ingestion.process", ignore_result=True)  # type: ignore[untyped-decorator]
def process_document(tenant_id: str, document_id: str) -> None:
    _guard(lambda: _pipeline().process(UUID(tenant_id), UUID(document_id)))


@celery_app.task(name="ingestion.dispatch", ignore_result=True)  # type: ignore[untyped-decorator]
def dispatch_jobs() -> None:
    """Send every due job: new ones whose message was lost, retries and dead runs."""
    _guard(_dispatch)


def _dispatch() -> None:
    with _database().transaction() as session:
        due = ingestion_jobs.list_due(session, limit=_DISPATCH_LIMIT)
    publisher = CeleryJobPublisher(celery_app)
    for tenant_id, document_id in due:
        publisher.publish(tenant_id, document_id)


@celery_app.task(name="workflows.process", ignore_result=True)  # type: ignore[untyped-decorator]
def process_run(tenant_id: str, run_id: str) -> None:
    _guard(lambda: _runner().process(UUID(tenant_id), UUID(run_id)))


@celery_app.task(name="workflows.dispatch", ignore_result=True)  # type: ignore[untyped-decorator]
def dispatch_runs() -> None:
    """The same for requests, including those whose time to be approved is over."""
    _guard(_dispatch_runs)


def _dispatch_runs() -> None:
    with _database().transaction() as session:
        due = workflow_jobs.list_due(session, limit=_DISPATCH_LIMIT)
    publisher = CeleryJobPublisher(celery_app)
    for tenant_id, run_id in due:
        publisher.publish_run(tenant_id, run_id)
