"""Response shapes for documents."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.documents.models import DocumentStatus


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    status: DocumentStatus
    error_code: str | None
    page_count: int | None
    uploaded_by: UUID
    created_at: datetime
    indexed_at: datetime | None
