"""Use cases for viewing and deleting documents."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, PermissionDeniedError, TenantActor
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.documents import repository
from app.modules.documents.exceptions import DocumentBusyError, DocumentNotFoundError
from app.modules.documents.models import Document, DocumentStatus
from app.modules.documents.schemas import DocumentResponse
from app.modules.ingestion import jobs
from app.modules.ingestion.models import JobKind


def list_documents(
    session: Session, actor: TenantActor, status: DocumentStatus | None, page: PageParams
) -> Page[DocumentResponse]:
    actor.require(Permission.DOCUMENTS_VIEW)
    rows, total = repository.list_page(session, tenant_id=actor.tenant_id, status=status, page=page)
    items = [DocumentResponse.model_validate(row) for row in rows]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def get_document(session: Session, actor: TenantActor, document_id: UUID) -> DocumentResponse:
    actor.require(Permission.DOCUMENTS_VIEW)
    return DocumentResponse.model_validate(_get(session, actor, document_id))


def delete_document(session: Session, actor: TenantActor, document_id: UUID) -> None:
    """Hide the document now; a worker then erases its file, chunks and row."""
    actor.require(Permission.DOCUMENTS_UPLOAD)
    document = _get(session, actor, document_id, lock=True)
    if document.uploaded_by != actor.user_id and not actor.can(Permission.DOCUMENTS_MANAGE):
        raise PermissionDeniedError
    document.status = DocumentStatus.DELETING
    jobs.enqueue(session, document, JobKind.DELETE)
    audit.record(session, actor, AuditAction.DOCUMENT_DELETED, document.id)


def reprocess_document(session: Session, actor: TenantActor, document_id: UUID) -> DocumentResponse:
    """Index the stored file again. Its present chunks remain until that succeeds."""
    actor.require(Permission.DOCUMENTS_MANAGE)
    document = _get(session, actor, document_id, lock=True)
    if document.status not in (DocumentStatus.INDEXED, DocumentStatus.FAILED):
        raise DocumentBusyError
    document.status = DocumentStatus.QUEUED
    document.error_code = None
    jobs.enqueue(session, document, JobKind.INDEX)
    audit.record(session, actor, AuditAction.DOCUMENT_REPROCESS_REQUESTED, document.id)
    session.flush()
    return DocumentResponse.model_validate(document)


def _get(
    session: Session, actor: TenantActor, document_id: UUID, *, lock: bool = False
) -> Document:
    document = repository.get(
        session, tenant_id=actor.tenant_id, document_id=document_id, lock=lock
    )
    if document is None:
        raise DocumentNotFoundError
    return document
