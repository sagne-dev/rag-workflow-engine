"""Connections to other systems, workflow settings, requests and their jobs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("integrations", "workflow_settings", "workflow_runs", "workflow_jobs")


def _tenant_id() -> sa.Column[object]:
    return sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False)


def _timestamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _moment(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True))


def _integration_fk() -> sa.ForeignKeyConstraint:
    """Removing a connection leaves the row, which then has none."""
    return sa.ForeignKeyConstraint(
        ["integration_id", "tenant_id"],
        ["integrations.id", "integrations.tenant_id"],
        ondelete="SET NULL (integration_id)",
    )


def upgrade() -> None:
    op.create_table(
        "integrations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("target", sa.String(), nullable=False),
        sa.Column("encrypted_token", sa.LargeBinary()),
        _timestamp("next_send_at"),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.UniqueConstraint("id", "tenant_id"),
        sa.UniqueConstraint("tenant_id", "provider", "target"),
        sa.CheckConstraint("provider IN ('github', 'fake')", name="provider"),
        sa.CheckConstraint("provider = 'fake' OR encrypted_token IS NOT NULL", name="token"),
    )
    op.create_table(
        "workflow_settings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("integration_id", sa.Uuid()),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column("admins_can_approve", sa.Boolean(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _integration_fk(),
        sa.UniqueConstraint("tenant_id", "action"),
    )
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("input", postgresql.JSONB(), nullable=False),
        sa.Column("ticket", postgresql.JSONB(), nullable=False),
        sa.Column("integration_id", sa.Uuid()),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("destination", sa.String(), nullable=False),
        sa.Column("approval_required", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_code", sa.String()),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id")),
        _moment("decided_at"),
        _moment("sent_at"),
        _moment("finished_at"),
        sa.Column("external_id", sa.String()),
        sa.Column("external_url", sa.String()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _integration_fk(),
        sa.UniqueConstraint("id", "tenant_id"),
        sa.UniqueConstraint("tenant_id", "requested_by", "idempotency_key"),
        sa.CheckConstraint("provider IN ('github', 'fake')", name="provider"),
        sa.CheckConstraint(
            "status IN ('waiting', 'queued', 'running', 'succeeded', 'failed', 'unclear', "
            "'rejected', 'cancelled', 'expired')",
            name="status",
        ),
        # The last line of defence should the application ever be wrong.
        sa.CheckConstraint("decided_by <> requested_by", name="not_decided_by_requester"),
        sa.CheckConstraint(
            "status IN ('waiting', 'rejected', 'cancelled', 'expired') "
            "OR NOT approval_required OR decided_by IS NOT NULL",
            name="approved",
        ),
    )
    op.create_index(
        "ix_workflow_runs_tenant_id_created_at", "workflow_runs", ["tenant_id", "created_at"]
    )
    op.create_table(
        "workflow_jobs",
        sa.Column("run_id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("claim_id", sa.Uuid()),
        _timestamp("available_at"),
        sa.ForeignKeyConstraint(
            ["run_id", "tenant_id"],
            ["workflow_runs.id", "workflow_runs.tenant_id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_workflow_jobs_available_at", "workflow_jobs", ["available_at"])

    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY current_tenant ON {table} USING (tenant_id = {TENANT})")
    # As for `ingestion_jobs`: this table holds only IDs and times.
    op.execute(
        "CREATE POLICY dispatcher ON workflow_jobs FOR SELECT "
        "USING (current_setting('app.job_dispatch', true) = 'on')"
    )
    # What was requested, by whom and for where can never be changed afterwards, and
    # neither can the place a connection leads to.
    op.execute(
        """
        GRANT SELECT, INSERT, DELETE, UPDATE (encrypted_token, next_send_at, updated_at)
              ON integrations TO app_user;
        GRANT SELECT, INSERT,
              UPDATE (integration_id, approval_required, admins_can_approve, updated_at)
              ON workflow_settings TO app_user;
        GRANT SELECT, INSERT,
              UPDATE (status, error_code, decided_by, decided_at, sent_at, finished_at,
                      external_id, external_url, updated_at)
              ON workflow_runs TO app_user;
        GRANT SELECT, INSERT, DELETE, UPDATE (attempts, claim_id, available_at)
              ON workflow_jobs TO app_user;
        """
    )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
