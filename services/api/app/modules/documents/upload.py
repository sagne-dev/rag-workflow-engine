"""Receives a file: permission and limits first, then the file, then the record."""

from contextlib import suppress
from dataclasses import dataclass
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.permissions import Permission, TenantActor
from app.infrastructure.queue.rate_limit import RateLimiter
from app.infrastructure.storage.base import FileStorage
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.documents import repository
from app.modules.documents.exceptions import (
    DocumentExistsError,
    DocumentLimitError,
    StorageLimitError,
)
from app.modules.documents.file_check import CheckedFile, check_file
from app.modules.documents.models import Document
from app.modules.documents.schemas import DocumentResponse
from app.modules.ingestion import jobs
from app.modules.ingestion.models import JobKind
from app.modules.tenants.access import TenantAccess
from app.modules.tenants.repository import lock_tenant
from app.modules.usage.budget import Budget


@dataclass(frozen=True, slots=True)
class UploadLimits:
    max_bytes: int
    per_minute_per_user: int
    per_minute_per_tenant: int
    documents_per_tenant: int
    bytes_per_tenant: int


@dataclass(frozen=True, slots=True)
class DocumentUploader:
    storage: FileStorage
    limiter: RateLimiter
    limits: UploadLimits
    budget: Budget

    def authorize(self, access: TenantAccess) -> None:
        """Call before reading the request body."""
        with access.transaction() as (session, actor):
            actor.require(Permission.DOCUMENTS_UPLOAD)
            # Without a budget the file could only be stored, not processed.
            self.budget.require(session, actor.tenant_id)
        self.count_request(actor)

    def count_request(self, actor: TenantActor) -> None:
        """Count work that costs money, whether a new file or a repeat."""
        self.limiter.check(f"upload:user:{actor.user_id}", limit=self.limits.per_minute_per_user)
        self.limiter.check(
            f"upload:tenant:{actor.tenant_id}", limit=self.limits.per_minute_per_tenant
        )

    def store(self, access: TenantAccess, name: str | None, file: BinaryIO) -> DocumentResponse:
        checked = check_file(name, file, max_bytes=self.limits.max_bytes)
        document = Document(
            id=uuid4(),
            tenant_id=access.tenant_id,
            filename=checked.filename,
            media_type=checked.media_type,
            size_bytes=checked.size_bytes,
            content_sha256=checked.sha256,
        )
        saved = False
        try:
            with access.transaction() as (session, actor):
                self._reserve(session, actor, checked)
                document.uploaded_by = actor.user_id
                session.add(document)
                session.flush()
                jobs.enqueue(session, document, JobKind.INDEX)
                audit.record(session, actor, AuditAction.DOCUMENT_UPLOADED, document.id)
                response = DocumentResponse.model_validate(document)
                # Last, so that a refused upload never writes a file.
                saved = True
                self.storage.save(document.storage_key, file)
        except Exception:
            if saved:
                with suppress(OSError):
                    self.storage.delete(document.storage_key)
            raise
        return response

    def _reserve(self, session: Session, actor: TenantActor, checked: CheckedFile) -> None:
        actor.require(Permission.DOCUMENTS_UPLOAD)
        # Simultaneous uploads must not both pass the checks below.
        lock_tenant(session, actor.tenant_id)
        if repository.exists_with_content(
            session, tenant_id=actor.tenant_id, sha256=checked.sha256
        ):
            raise DocumentExistsError
        if repository.count(session, actor.tenant_id) >= self.limits.documents_per_tenant:
            raise DocumentLimitError
        stored = repository.stored_bytes(session, actor.tenant_id)
        if stored + checked.size_bytes > self.limits.bytes_per_tenant:
            raise StorageLimitError
