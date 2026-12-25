"""The worker pipeline against a real database, without Celery."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.providers.factory import build_budget
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.infrastructure.queue.timing import retry_delay
from app.infrastructure.storage.local import LocalFileStorage
from app.modules.documents.models import Document
from app.modules.ingestion import jobs
from app.modules.ingestion.models import DocumentChunk, IngestionJob
from app.modules.ingestion.pipeline import MAX_ATTEMPTS, IngestionPipeline
from app.modules.llm.embeddings import (
    EmbeddingRejectedError,
    EmbeddingResult,
    EmbeddingUnavailableError,
)
from app.modules.usage.models import UsageRecord
from tests.api_client import ApiUser, error_of
from tests.pdf import make_pdf

pytestmark = pytest.mark.integration


@dataclass
class ScriptedEmbeddings(FakeEmbeddings):
    """The fake provider, recording its input and optionally interrupted."""

    texts: list[str] = field(default_factory=list)
    before: Callable[[], None] | None = None

    def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
        self.texts.extend(texts)
        if self.before is not None:
            self.before()
        return super().embed(texts)


@dataclass
class Worker:
    database: Database
    embedder: ScriptedEmbeddings
    pipeline: IngestionPipeline
    tenant_id: str
    owner: ApiUser

    def upload(self, content: bytes = b"hello world", name: str = "note.txt") -> str:
        response = self.owner.upload(self.tenant_id, content, name)
        assert response.status_code == 202, response.text
        return str(response.json()["id"])

    def run(self, document_id: str) -> None:
        self.pipeline.process(UUID(self.tenant_id), UUID(document_id))

    def delete(self, document_id: str) -> None:
        response = self.owner.documents("DELETE", self.tenant_id, f"/{document_id}")
        assert response.status_code == 204, response.text

    def reprocess(self, document_id: str) -> Response:
        return self.owner.documents("POST", self.tenant_id, f"/{document_id}/reprocess")

    def state(self, document_id: str) -> tuple[str, str | None]:
        body = self.owner.documents("GET", self.tenant_id, f"/{document_id}").json()
        return body["status"], body["error_code"]

    def rows[T](self, model: type[T]) -> list[T]:
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            return list(session.scalars(select(model)))

    def make_due(self) -> None:
        """Skip the waiting time of a retry or an abandoned run."""
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            session.execute(update(IngestionJob).values(available_at=func.now()))


def _raise(error: Exception) -> Callable[[], None]:
    def raiser() -> None:
        raise error

    return raiser


@pytest.fixture
def worker(client: TestClient, database: Database, test_settings: Settings) -> Worker:
    owner = ApiUser(client, "owner")
    embedder = ScriptedEmbeddings()
    storage = LocalFileStorage(test_settings.local_storage_path)
    pipeline = IngestionPipeline(
        database, storage, embedder, max_pdf_pages=3, budget=build_budget(test_settings)
    )
    return Worker(database, embedder, pipeline, owner.create_tenant("acme"), owner)


def test_pdf_becomes_searchable_chunks(worker: Worker) -> None:
    document_id = worker.upload(make_pdf(["First page", "", "Third page"]), "a.pdf")
    worker.run(document_id)
    assert worker.state(document_id) == ("indexed", None)
    chunks = sorted(worker.rows(DocumentChunk), key=lambda chunk: chunk.chunk_index)
    assert [(c.chunk_index, c.page_number, c.content) for c in chunks] == [
        (0, 1, "First page"),
        (1, 3, "Third page"),
    ]
    assert {(str(c.tenant_id), c.embedding_model) for c in chunks} == {
        (worker.tenant_id, "fake/shared-words-v1")
    }
    [document] = worker.rows(Document)
    assert document.page_count == 3
    assert document.indexed_at is not None
    [record] = worker.rows(UsageRecord)
    assert (record.operation, record.input_tokens) == ("embedding", 4)
    assert worker.rows(IngestionJob) == []


def test_repeated_messages_do_the_work_once(worker: Worker) -> None:
    document_id = worker.upload()
    worker.embedder.before = lambda: worker.run(document_id)  # Arrives mid-run.
    worker.run(document_id)
    worker.run(document_id)
    assert worker.embedder.texts == ["hello world"]
    assert len(worker.rows(DocumentChunk)) == 1


def test_repeated_text_is_embedded_once(worker: Worker) -> None:
    worker.run(worker.upload(make_pdf(["Same", "Same", "Other"]), "a.pdf"))
    assert worker.embedder.texts == ["Same", "Other"]
    assert len(worker.rows(DocumentChunk)) == 3


def test_unusable_file_fails_at_once(worker: Worker) -> None:
    document_id = worker.upload(make_pdf([""]), "scan.pdf")
    worker.run(document_id)
    assert worker.state(document_id) == ("failed", "NO_TEXT_FOUND")
    assert worker.rows(IngestionJob) == []


def test_rejected_text_fails_at_once(worker: Worker) -> None:
    worker.embedder.before = _raise(EmbeddingRejectedError())
    document_id = worker.upload()
    worker.run(document_id)
    assert worker.state(document_id) == ("failed", "EMBEDDING_REJECTED")


def test_temporary_errors_are_retried_later_then_given_up(worker: Worker) -> None:
    worker.embedder.before = _raise(EmbeddingUnavailableError())
    document_id = worker.upload()
    worker.run(document_id)
    assert worker.state(document_id) == ("queued", None)
    worker.run(document_id)  # Too early: nothing happens.
    assert len(worker.embedder.texts) == 1
    for _ in range(MAX_ATTEMPTS - 1):
        worker.make_due()
        worker.run(document_id)
    assert len(worker.embedder.texts) == MAX_ATTEMPTS
    assert worker.state(document_id) == ("failed", "PROCESSING_FAILED")
    assert worker.rows(DocumentChunk) == []


def test_recovery_after_a_temporary_error(worker: Worker) -> None:
    worker.embedder.before = _raise(EmbeddingUnavailableError())
    document_id = worker.upload()
    worker.run(document_id)
    worker.embedder.before = None
    worker.make_due()
    worker.run(document_id)
    assert worker.state(document_id) == ("indexed", None)


def test_a_crashed_run_is_taken_over_and_cannot_save_late(worker: Worker) -> None:
    document_id = worker.upload()

    def lease_expires_and_another_worker_finishes() -> None:
        worker.embedder.before = None
        worker.make_due()
        worker.run(document_id)

    worker.embedder.before = lease_expires_and_another_worker_finishes
    worker.run(document_id)  # The slow first run returns last and is ignored.
    assert worker.state(document_id) == ("indexed", None)
    assert len(worker.rows(DocumentChunk)) == 1


def test_a_document_that_keeps_killing_workers_is_failed(worker: Worker) -> None:
    document_id = worker.upload()
    worker.embedder.before = _raise(KeyboardInterrupt())  # type: ignore[arg-type]
    for _ in range(MAX_ATTEMPTS):
        with pytest.raises(KeyboardInterrupt):
            worker.run(document_id)
        worker.make_due()
    worker.run(document_id)
    assert worker.state(document_id) == ("failed", "PROCESSING_FAILED")


def test_delete_erases_file_chunks_and_row(worker: Worker, test_settings: Settings) -> None:
    document_id = worker.upload()
    worker.run(document_id)
    path = test_settings.local_storage_path / worker.tenant_id / document_id
    assert path.exists()
    worker.delete(document_id)
    worker.run(document_id)
    assert not path.exists()
    for model in (Document, DocumentChunk, IngestionJob):
        assert worker.rows(model) == []


def test_delete_during_processing_wins(worker: Worker) -> None:
    document_id = worker.upload()
    worker.embedder.before = lambda: worker.delete(document_id)
    worker.run(document_id)
    assert worker.rows(DocumentChunk) == []
    worker.run(document_id)
    assert worker.rows(Document) == []


def test_delete_is_never_given_up(worker: Worker, monkeypatch: pytest.MonkeyPatch) -> None:
    document_id = worker.upload()
    worker.delete(document_id)
    with monkeypatch.context() as patch:
        patch.setattr(LocalFileStorage, "delete", lambda *_: _raise(OSError("disk"))())
        for _ in range(MAX_ATTEMPTS + 2):
            worker.run(document_id)
            worker.make_due()
    assert len(worker.rows(Document)) == 1
    worker.run(document_id)
    assert worker.rows(Document) == []


def test_reprocessing_reuses_embeddings_and_replaces_chunks(worker: Worker) -> None:
    document_id = worker.upload()
    assert error_of(worker.reprocess(document_id)) == (409, "DOCUMENT_BUSY")
    worker.run(document_id)
    [before] = worker.rows(DocumentChunk)
    response = worker.reprocess(document_id)
    assert (response.status_code, response.json()["status"]) == (202, "queued")
    worker.run(document_id)
    [after] = worker.rows(DocumentChunk)
    assert after.id != before.id
    assert list(after.embedding) == list(before.embedding)
    assert worker.embedder.texts == ["hello world"]  # Paid for once.
    assert len(worker.rows(UsageRecord)) == 1


def test_reprocessing_counts_against_the_rate_limit(worker: Worker) -> None:
    document_id = worker.upload()
    worker.run(document_id)
    state = worker.owner.client.app.state  # type: ignore[attr-defined]
    uploader = state.document_uploader
    limits = replace(uploader.limits, per_minute_per_user=0)
    state.document_uploader = replace(uploader, limits=limits)
    assert error_of(worker.reprocess(document_id)) == (429, "RATE_LIMITED")
    assert worker.state(document_id) == ("indexed", None)
    assert worker.rows(IngestionJob) == []


def test_reprocessing_with_another_model_embeds_again(worker: Worker) -> None:
    document_id = worker.upload()
    worker.run(document_id)
    worker.embedder.model = "newer"
    worker.reprocess(document_id)
    worker.run(document_id)
    assert worker.embedder.texts == ["hello world"] * 2
    assert [chunk.embedding_model for chunk in worker.rows(DocumentChunk)] == ["fake/newer"]


def test_reprocessing_recovers_a_failed_document(worker: Worker) -> None:
    worker.embedder.before = _raise(EmbeddingRejectedError())
    document_id = worker.upload()
    worker.run(document_id)
    worker.embedder.before = None
    assert worker.reprocess(document_id).json()["error_code"] is None
    worker.run(document_id)
    assert worker.state(document_id) == ("indexed", None)


def test_failed_reprocessing_keeps_the_old_chunks(worker: Worker) -> None:
    document_id = worker.upload()
    worker.run(document_id)
    worker.embedder.model = "newer"
    worker.embedder.before = _raise(EmbeddingRejectedError())
    worker.reprocess(document_id)
    worker.run(document_id)
    assert worker.state(document_id)[0] == "failed"
    assert len(worker.rows(DocumentChunk)) == 1


def test_dispatcher_lists_due_jobs_of_every_tenant(worker: Worker) -> None:
    waiting = worker.upload(b"one")
    other_tenant = worker.owner.create_tenant("beta")
    other = worker.owner.upload(other_tenant, b"two").json()["id"]
    worker.run(worker.upload(b"done"))
    with worker.database.transaction() as session:
        due = [(str(tenant), str(document)) for tenant, document in jobs.list_due(session, limit=9)]
    assert due == [(worker.tenant_id, waiting), (other_tenant, other)]


def test_a_job_cannot_be_run_through_another_tenant(worker: Worker) -> None:
    document_id = worker.upload()
    other = worker.owner.create_tenant("beta")
    worker.pipeline.process(UUID(other), UUID(document_id))
    assert worker.state(document_id) == ("queued", None)


def test_logs_contain_no_content_or_names(worker: Worker, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    worker.embedder.before = _raise(EmbeddingUnavailableError("hello world"))
    worker.run(worker.upload(b"hello world", "private-name.txt"))
    worker.run(worker.upload(make_pdf([""]), "private-name.pdf"))
    logged = " ".join(str(record.__dict__) for record in caplog.records)
    assert "Job will be retried" in logged
    assert "hello world" not in logged
    assert "private-name" not in logged


def test_retry_delay_grows_to_an_hour() -> None:
    assert timedelta(seconds=22) < retry_delay(1) < timedelta(seconds=38)
    assert timedelta(minutes=2) < retry_delay(4) < timedelta(minutes=6)
    assert retry_delay(500) <= timedelta(minutes=75)
