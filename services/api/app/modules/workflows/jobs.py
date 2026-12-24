"""The durable list of work for requests: expire those waiting, send the others.

As with documents, lock the request before touching its job, everywhere.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import Row, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.infrastructure.database.session import set_job_dispatch_context
from app.infrastructure.queue.backlog import Backlog, measure_backlog
from app.infrastructure.queue.timing import LEASE
from app.modules.workflows.exceptions import ClaimLostError
from app.modules.workflows.models import WorkflowJob, WorkflowRun


@dataclass(frozen=True, slots=True)
class Claim:
    id: UUID
    tenant_id: UUID
    run_id: UUID
    attempts: int


def enqueue(session: Session, run: WorkflowRun, at: datetime | None = None) -> None:
    """Plan work for now or for `at`, replacing what was planned."""
    fresh = {"attempts": 0, "claim_id": None, "available_at": at or func.now()}
    session.execute(
        insert(WorkflowJob)
        .values(run_id=run.id, tenant_id=run.tenant_id, **fresh)
        .on_conflict_do_update(index_elements=[WorkflowJob.run_id], set_=fresh)
    )


def remove(session: Session, run: WorkflowRun) -> None:
    session.execute(delete(WorkflowJob).where(WorkflowJob.run_id == run.id))


def claim(session: Session, *, tenant_id: UUID, run_id: UUID) -> Claim | None:
    """Take the job if it is due. Of several simultaneous callers, one succeeds."""
    row = session.execute(
        update(WorkflowJob)
        .where(
            WorkflowJob.tenant_id == tenant_id,
            WorkflowJob.run_id == run_id,
            WorkflowJob.available_at <= func.now(),
        )
        .values(
            claim_id=uuid4(),
            attempts=WorkflowJob.attempts + 1,
            available_at=func.now() + LEASE,
        )
        .returning(WorkflowJob.claim_id, WorkflowJob.attempts)
    ).one_or_none()
    if row is None or row[0] is None:
        return None
    return Claim(row[0], tenant_id, run_id, row[1])


def verify(session: Session, claim: Claim) -> None:
    """Raise if this run no longer owns the job."""
    query = select(WorkflowJob.run_id).where(
        WorkflowJob.run_id == claim.run_id, WorkflowJob.claim_id == claim.id
    )
    if session.scalar(query.with_for_update()) is None:
        raise ClaimLostError


def finish(session: Session, claim: Claim) -> None:
    session.execute(delete(WorkflowJob).where(WorkflowJob.run_id == claim.run_id))


def retry_later(session: Session, claim: Claim, delay: timedelta) -> None:
    session.execute(
        update(WorkflowJob)
        .where(WorkflowJob.run_id == claim.run_id)
        .values(claim_id=None, available_at=func.now() + delay)
    )


def list_due(session: Session, *, limit: int) -> Sequence[Row[UUID, UUID]]:
    """Tenant and request IDs of due jobs in every tenant, longest-waiting first."""
    set_job_dispatch_context(session)
    return session.execute(
        select(WorkflowJob.tenant_id, WorkflowJob.run_id)
        .where(WorkflowJob.available_at <= func.now())
        .order_by(WorkflowJob.available_at)
        .limit(limit)
    ).all()


def backlog(session: Session) -> Backlog:
    return measure_backlog(session, WorkflowJob.available_at)
