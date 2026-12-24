"""Processes one document: extract, chunk, embed and save, or erase.

No database connection is held while a file is parsed or a provider is called.
"""

import logging
import time
from array import array
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.core.telemetry import count_job
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.queue.timing import retry_delay
from app.infrastructure.storage.base import FileStorage
from app.modules.documents.models import Document, DocumentStatus
from app.modules.ingestion import jobs
from app.modules.ingestion.chunking import Chunk, split_pages
from app.modules.ingestion.exceptions import ClaimLostError, IngestionError
from app.modules.ingestion.extraction import extract_pages
from app.modules.ingestion.jobs import Claim
from app.modules.ingestion.models import DocumentChunk, JobKind
from app.modules.llm.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingProvider,
    EmbeddingRejectedError,
    EmbeddingUnavailableError,
)
from app.modules.usage import service as usage
from app.modules.usage.budget import Budget
from app.modules.usage.exceptions import BudgetReachedError, ServiceBudgetReachedError

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
# Keeps a request below providers' token limits even for scripts that use several
# tokens per character.
_EMBED_BATCH = 48
_INSERT_BATCH = 100

type Vectors = dict[str, Sequence[float]]


@dataclass(frozen=True, slots=True)
class IngestionPipeline:
    database: Database
    storage: FileStorage
    embedder: EmbeddingProvider
    max_pdf_pages: int
    budget: Budget

    def process(self, tenant_id: UUID, document_id: UUID) -> None:
        """Do the document's waiting work, if any. Safe to call repeatedly."""
        started = self._start(tenant_id, document_id)
        if started is None:
            return
        claim, document = started
        log = {"document_id": str(document_id)}
        try:
            if claim.kind is JobKind.DELETE:
                self._erase(claim, document)
            elif claim.attempts > MAX_ATTEMPTS:  # Earlier runs died without reporting.
                raise IngestionError("PROCESSING_FAILED")
            else:
                self._index(claim, document)
            count_job(claim.kind, "done")
        except ClaimLostError:
            logger.info("Job was superseded", extra=log)
        except IngestionError as exc:
            logger.warning("Document failed", extra={**log, "error_code": exc.code})
            count_job(claim.kind, exc.code)
            self._fail(claim, exc.code)
        except Exception as exc:
            # The type only: a message could quote the document.
            cause = type(exc.__cause__ or exc).__name__
            logger.warning("Job will be retried", extra={**log, "error_type": cause})
            count_job(claim.kind, "interrupted")
            self._retry(claim)

    def _start(self, tenant_id: UUID, document_id: UUID) -> tuple[Claim, Document] | None:
        with self.database.transaction() as session:
            set_tenant_context(session, tenant_id)
            document = _lock_document(session, tenant_id, document_id)
            claim = jobs.claim(session, tenant_id=tenant_id, document_id=document_id)
            if document is None or claim is None:
                return None
            if claim.kind is JobKind.INDEX:
                document.status = DocumentStatus.PROCESSING
        return claim, document

    @contextmanager
    def _owned(self, claim: Claim) -> Iterator[tuple[Session, Document]]:
        """A transaction in which this run reports its outcome, if it still may."""
        with self.database.transaction() as session:
            set_tenant_context(session, claim.tenant_id)
            document = _lock_document(session, claim.tenant_id, claim.document_id)
            if document is None:
                raise ClaimLostError
            yield session, document

    def _erase(self, claim: Claim, document: Document) -> None:
        # The file first: if this fails, the row remains and the job is retried.
        self.storage.delete(document.storage_key)
        with self._owned(claim) as (session, locked):
            jobs.finish(session, claim)
            session.delete(locked)

    def _index(self, claim: Claim, document: Document) -> None:
        pages = extract_pages(
            self.storage.read(document.storage_key),
            document.media_type,
            max_pages=self.max_pdf_pages,
        )
        chunks = split_pages(pages)
        vectors = self._known_vectors(claim)
        self._embed_missing(document, chunks, vectors)

        with self._owned(claim) as (session, locked):
            jobs.finish(session, claim)
            session.execute(
                delete(DocumentChunk).where(DocumentChunk.document_id == claim.document_id)
            )
            for batch in batched(enumerate(chunks), _INSERT_BATCH):
                rows = [self._row(claim, index, chunk, vectors) for index, chunk in batch]
                session.execute(insert(DocumentChunk), rows)
            locked.status = DocumentStatus.INDEXED
            locked.error_code = None
            locked.page_count = pages[-1].number
            locked.indexed_at = datetime.now(UTC)

    def _row(self, claim: Claim, index: int, chunk: Chunk, vectors: Vectors) -> dict[str, object]:
        return {
            "id": uuid4(),
            "tenant_id": claim.tenant_id,
            "document_id": claim.document_id,
            "chunk_index": index,
            "page_number": chunk.page_number,
            "content": chunk.content,
            "content_hash": chunk.content_hash,
            "embedding": vectors[chunk.content_hash],
            "embedding_model": self._model_id,
        }

    @property
    def _model_id(self) -> str:
        return f"{self.embedder.name}/{self.embedder.model}"

    def _known_vectors(self, claim: Claim) -> Vectors:
        """Embeddings this document already has for unchanged text and model."""
        with self.database.transaction() as session:
            set_tenant_context(session, claim.tenant_id)
            rows = session.execute(
                select(DocumentChunk.content_hash, DocumentChunk.embedding).where(
                    DocumentChunk.tenant_id == claim.tenant_id,
                    DocumentChunk.document_id == claim.document_id,
                    DocumentChunk.embedding_model == self._model_id,
                )
            )
            return {content_hash: array("f", vector) for content_hash, vector in rows}

    def _embed_missing(self, document: Document, chunks: list[Chunk], vectors: Vectors) -> None:
        missing = {
            chunk.content_hash: chunk.content
            for chunk in chunks
            if chunk.content_hash not in vectors
        }
        for batch in batched(missing.items(), _EMBED_BATCH):
            self._require_budget(document)
            started = time.perf_counter()
            try:
                result = self.embedder.embed([content for _, content in batch])
            except EmbeddingRejectedError:
                raise IngestionError("EMBEDDING_REJECTED") from None
            latency_ms = round((time.perf_counter() - started) * 1000)
            with self.database.transaction() as session:
                set_tenant_context(session, document.tenant_id)
                usage.record(
                    session,
                    tenant_id=document.tenant_id,
                    user_id=document.uploaded_by,
                    operation="embedding",
                    provider=self.embedder.name,
                    model=self.embedder.model,
                    input_tokens=result.input_tokens,
                    latency_ms=latency_ms,
                )
            if len(result.vectors) != len(batch) or any(
                len(vector) != EMBEDDING_DIMENSIONS for vector in result.vectors
            ):
                raise EmbeddingUnavailableError("Unexpected response shape")
            for (content_hash, _), vector in zip(batch, result.vectors, strict=True):
                vectors[content_hash] = array("f", vector)

    def _require_budget(self, document: Document) -> None:
        """Fail at once: trying again soon would not help, and a person can do it later."""
        with self.database.transaction() as session:
            set_tenant_context(session, document.tenant_id)
            try:
                self.budget.require(session, document.tenant_id)
            except (BudgetReachedError, ServiceBudgetReachedError) as exc:
                raise IngestionError(exc.code) from None

    def _fail(self, claim: Claim, code: str) -> None:
        try:
            with self._owned(claim) as (session, document):
                jobs.finish(session, claim)
                document.status = DocumentStatus.FAILED
                document.error_code = code
        except ClaimLostError:
            logger.info("Job was superseded", extra={"document_id": str(claim.document_id)})

    def _retry(self, claim: Claim) -> None:
        # Deletion is never given up: the user was told the document is gone.
        if claim.kind is JobKind.INDEX and claim.attempts >= MAX_ATTEMPTS:
            self._fail(claim, "PROCESSING_FAILED")
            return
        try:
            with self._owned(claim) as (session, document):
                jobs.retry_later(session, claim, retry_delay(claim.attempts))
                if claim.kind is JobKind.INDEX:
                    document.status = DocumentStatus.QUEUED
        except ClaimLostError:
            logger.info("Job was superseded", extra={"document_id": str(claim.document_id)})


def _lock_document(session: Session, tenant_id: UUID, document_id: UUID) -> Document | None:
    return session.scalars(
        select(Document)
        .where(Document.tenant_id == tenant_id, Document.id == document_id)
        .with_for_update()
    ).one_or_none()
