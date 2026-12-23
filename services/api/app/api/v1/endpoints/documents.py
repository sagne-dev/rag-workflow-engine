"""Documents of the organization named in the X-Tenant-ID header."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.api.dependencies import SelectedTenantActorDep, SessionDep, TenantAccessDep
from app.core.pagination import Page, PageDep
from app.infrastructure.queue.publisher import JobPublisher
from app.modules.documents import service
from app.modules.documents.exceptions import FileMissingError
from app.modules.documents.models import DocumentStatus
from app.modules.documents.schemas import DocumentResponse
from app.modules.documents.upload import DocumentUploader

router = APIRouter(prefix="/documents", tags=["documents"])

_UPLOAD_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


def get_uploader(request: Request) -> DocumentUploader:
    uploader: DocumentUploader = request.app.state.document_uploader
    return uploader


UploaderDep = Annotated[DocumentUploader, Depends(get_uploader)]


def get_publisher(request: Request) -> JobPublisher:
    publisher: JobPublisher = request.app.state.job_publisher
    return publisher


# Background tasks run after the transaction has committed and the response was sent,
# so a worker always finds the job it is told about.
PublisherDep = Annotated[JobPublisher, Depends(get_publisher)]


@router.post("", status_code=HTTPStatus.ACCEPTED, openapi_extra=_UPLOAD_SCHEMA)
async def upload_document(
    request: Request,
    access: TenantAccessDep,
    uploader: UploaderDep,
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> DocumentResponse:
    """Accept a file for processing. Poll the document's status for the outcome."""
    # An `UploadFile` parameter would read the whole body before these checks.
    await run_in_threadpool(uploader.authorize, access)
    async with request.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise FileMissingError
        document = await run_in_threadpool(uploader.store, access, upload.filename, upload.file)
    background.add_task(publisher.publish, access.tenant_id, document.id)
    return document


@router.get("")
def list_documents(
    page: PageDep,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    status: DocumentStatus | None = None,
) -> Page[DocumentResponse]:
    return service.list_documents(session, actor, status, page)


@router.get("/{document_id}")
def get_document(
    document_id: UUID, session: SessionDep, actor: SelectedTenantActorDep
) -> DocumentResponse:
    return service.get_document(session, actor, document_id)


@router.delete("/{document_id}", status_code=HTTPStatus.NO_CONTENT)
def delete_document(
    document_id: UUID,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> None:
    """Delete permanently. The file and its chunks are erased shortly afterwards."""
    service.delete_document(session, actor, document_id)
    background.add_task(publisher.publish, actor.tenant_id, document_id)


@router.post("/{document_id}/reprocess", status_code=HTTPStatus.ACCEPTED)
def reprocess_document(
    document_id: UUID,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    uploader: UploaderDep,
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> DocumentResponse:
    """Index a finished or failed document again, for example after an outage."""
    document = service.reprocess_document(session, actor, document_id)
    uploader.count_request(actor)  # Refusing here also undoes the change above.
    background.add_task(publisher.publish, actor.tenant_id, document_id)
    return document
