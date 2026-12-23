"""Workflow settings, requests ("runs") and the durable list of their work."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk, text_enum
from app.modules.integrations.models import Provider
from app.modules.workflows.status import RunStatus, can_become, is_settled


def _integration_fk() -> ForeignKeyConstraint:
    """Includes the tenant, so a row can never use another tenant's connection."""
    return ForeignKeyConstraint(
        ["integration_id", "tenant_id"],
        ["integrations.id", "integrations.tenant_id"],
        ondelete="SET NULL (integration_id)",
    )


class WorkflowSettings(Base):
    """How one organization uses one action. Without a connection, it is switched off."""

    __tablename__ = "workflow_settings"
    __table_args__ = (_integration_fk(), UniqueConstraint("tenant_id", "action"))

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    action: Mapped[str] = mapped_column(String(64))
    integration_id: Mapped[UUID | None]
    approval_required: Mapped[bool] = mapped_column(default=True)
    admins_can_approve: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class WorkflowRun(Base):
    """One request. The database refuses changes to what was asked, by whom and for where."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        _integration_fk(),
        UniqueConstraint("id", "tenant_id"),
        UniqueConstraint("tenant_id", "requested_by", "idempotency_key"),
        Index(None, "tenant_id", "created_at"),
        CheckConstraint("decided_by <> requested_by", name="not_decided_by_requester"),
        CheckConstraint(
            "status IN ('waiting', 'rejected', 'cancelled', 'expired') "
            "OR NOT approval_required OR decided_by IS NOT NULL",
            name="approved",
        ),
    )

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    action: Mapped[str] = mapped_column(String(64))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[UUID]
    # The form as filled in, and the ticket made from it, which is what gets sent.
    input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    ticket: Mapped[dict[str, Any]] = mapped_column(JSONB)
    integration_id: Mapped[UUID | None]
    # Copies, so the history stays readable after the connection was removed.
    provider: Mapped[Provider] = mapped_column(text_enum(Provider, "provider"))
    destination: Mapped[str]
    approval_required: Mapped[bool]
    status: Mapped[RunStatus] = mapped_column(text_enum(RunStatus, "status"))
    error_code: Mapped[str | None]
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    # Saved just before sending. While set, look for the ticket before sending again.
    sent_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    external_id: Mapped[str | None]
    external_url: Mapped[str | None]
    expires_at: Mapped[datetime]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    def become(self, status: RunStatus, error_code: str | None = None) -> None:
        if not can_become(self.status, status):
            raise ValueError(f"A request cannot go from {self.status} to {status}")
        self.status = status
        self.error_code = error_code
        self.finished_at = datetime.now(UTC) if is_settled(status) else None


class WorkflowJob(Base):
    """Exists while something remains to be done: expire a waiting request, or send it."""

    __tablename__ = "workflow_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "tenant_id"],
            ["workflow_runs.id", "workflow_runs.tenant_id"],
            ondelete="CASCADE",
        ),
    )

    run_id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    attempts: Mapped[int] = mapped_column(default=0)
    claim_id: Mapped[UUID | None]
    available_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
