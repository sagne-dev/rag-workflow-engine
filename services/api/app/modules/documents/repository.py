"""Persistence for documents. Documents being deleted are treated as gone."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.modules.documents.models import Document, DocumentStatus


def _visible(tenant_id: UUID) -> Select[Document]:
    return select(Document).where(
        Document.tenant_id == tenant_id, Document.status != DocumentStatus.DELETING
    )


def get(
    session: Session, *, tenant_id: UUID, document_id: UUID, lock: bool = False
) -> Document | None:
    query = _visible(tenant_id).where(Document.id == document_id)
    return session.scalars(query.with_for_update() if lock else query).one_or_none()


def exists_with_content(session: Session, *, tenant_id: UUID, sha256: str) -> bool:
    query = _visible(tenant_id).where(Document.content_sha256 == sha256)
    return session.scalar(query.with_only_columns(Document.id)) is not None


def count(session: Session, tenant_id: UUID) -> int:
    query = _visible(tenant_id).with_only_columns(func.count(Document.id))
    return session.scalar(query) or 0


def list_page(
    session: Session, *, tenant_id: UUID, status: DocumentStatus | None, page: PageParams
) -> tuple[Sequence[Document], int]:
    query = _visible(tenant_id)
    if status is not None:
        query = query.where(Document.status == status)
    rows = session.scalars(
        query.order_by(Document.created_at.desc(), Document.id)
        .limit(page.limit)
        .offset(page.offset)
    ).all()
    total = session.scalar(query.with_only_columns(func.count(Document.id))) or 0
    return rows, total
