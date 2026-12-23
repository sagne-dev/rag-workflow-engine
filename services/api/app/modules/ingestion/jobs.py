"""The durable list of work. A row exists for as long as work remains."""

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.documents.models import Document
from app.modules.ingestion.models import IngestionJob, JobKind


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
