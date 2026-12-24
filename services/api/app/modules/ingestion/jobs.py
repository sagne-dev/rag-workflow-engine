"""The durable list of work. A row exists for as long as work remains.

Lock the document before touching its job, everywhere, so that a request and a
worker can never wait for each other.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import Row, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.infrastructure.database.session import set_job_dispatch_context
from app.infrastructure.queue.backlog import Backlog, measure_backlog
from app.infrastructure.queue.timing import LEASE
from app.modules.documents.models import Document
from app.modules.ingestion.exceptions import ClaimLostError
from app.modules.ingestion.models import IngestionJob, JobKind


@dataclass(frozen=True, slots=True)
class Claim:
    id: UUID
    tenant_id: UUID
    document_id: UUID
    kind: JobKind
    attempts: int


def enqueue(session: Session, document: Document, kind: JobKind) -> None:
    """Request work, replacing any for the same document.

    Clearing the claim makes a run already in progress discard its result.
    """
    fresh = {"kind": kind, "attempts": 0, "claim_id": None, "available_at": func.now()}
    session.execute(
        insert(IngestionJob)
        .values(document_id=document.id, tenant_id=document.tenant_id, **fresh)
        .on_conflict_do_update(index_elements=[IngestionJob.document_id], set_=fresh)
    )


def claim(session: Session, *, tenant_id: UUID, document_id: UUID) -> Claim | None:
    """Take the job if it is due. Of several simultaneous callers, one succeeds."""
    row = session.execute(
        update(IngestionJob)
        .where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.document_id == document_id,
            IngestionJob.available_at <= func.now(),
        )
        .values(
            claim_id=uuid4(),
            attempts=IngestionJob.attempts + 1,
            available_at=func.now() + LEASE,
        )
        .returning(IngestionJob.claim_id, IngestionJob.kind, IngestionJob.attempts)
    ).one_or_none()
    if row is None or row[0] is None:
        return None
    return Claim(row[0], tenant_id, document_id, row[1], row[2])


def finish(session: Session, claim: Claim) -> None:
    """Remove the job, or raise if this run no longer owns it."""
    query = delete(IngestionJob).where(
        IngestionJob.document_id == claim.document_id, IngestionJob.claim_id == claim.id
    )
    if session.scalar(query.returning(IngestionJob.document_id)) is None:
        raise ClaimLostError


def retry_later(session: Session, claim: Claim, delay: timedelta) -> None:
    query = (
        update(IngestionJob)
        .where(IngestionJob.document_id == claim.document_id, IngestionJob.claim_id == claim.id)
        .values(claim_id=None, available_at=func.now() + delay)
    )
    if session.scalar(query.returning(IngestionJob.document_id)) is None:
        raise ClaimLostError


def list_due(session: Session, *, limit: int) -> Sequence[Row[UUID, UUID]]:
    """Tenant and document IDs of due jobs in every tenant, longest-waiting first."""
    set_job_dispatch_context(session)
    return session.execute(
        select(IngestionJob.tenant_id, IngestionJob.document_id)
        .where(IngestionJob.available_at <= func.now())
        .order_by(IngestionJob.available_at)
        .limit(limit)
    ).all()


def backlog(session: Session) -> Backlog:
    return measure_backlog(session, IngestionJob.available_at)
