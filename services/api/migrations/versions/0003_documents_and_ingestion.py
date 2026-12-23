"""Documents, chunks, ingestion jobs and usage records, isolated by RLS."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.infrastructure.database.vector import Vector

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("documents", "document_chunks", "ingestion_jobs", "usage_records")


def _tenant_id() -> sa.Column[object]:
    return sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False)


def _timestamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _document_fk() -> sa.ForeignKeyConstraint:
    """Includes the tenant, so a row can never point at another tenant's document."""
    return sa.ForeignKeyConstraint(
        ["document_id", "tenant_id"], ["documents.id", "documents.tenant_id"], ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("uploaded_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("media_type", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_sha256", sa.String(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_code", sa.String()),
        sa.Column("page_count", sa.Integer()),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("indexed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("id", "tenant_id"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'indexed', 'failed', 'deleting')", name="status"
        ),
    )
    op.create_index("ix_documents_tenant_id_created_at", "documents", ["tenant_id", "created_at"])
    op.create_index(
        "uq_documents_content",
        "documents",
        ["tenant_id", "content_sha256"],
        unique=True,
        postgresql_where=sa.text("status <> 'deleting'"),
    )
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer()),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column("embedding_model", sa.String(), nullable=False),
        _timestamp("created_at"),
        _document_fk(),
        sa.UniqueConstraint("document_id", "chunk_index"),
    )
    op.create_index("ix_document_chunks_tenant_id", "document_chunks", ["tenant_id"])
    op.create_table(
        "ingestion_jobs",
        sa.Column("document_id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("claim_id", sa.Uuid()),
        _timestamp("available_at"),
        _document_fk(),
        sa.CheckConstraint("kind IN ('index', 'delete')", name="kind"),
    )
    op.create_index("ix_ingestion_jobs_available_at", "ingestion_jobs", ["available_at"])
    op.create_table(
        "usage_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        _timestamp("created_at"),
    )
    op.create_index(
        "ix_usage_records_tenant_id_created_at", "usage_records", ["tenant_id", "created_at"]
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY current_tenant ON {table} USING (tenant_id = {TENANT})")
    # The dispatcher must find due jobs of every tenant. This table holds only IDs
    # and times, so that is all the exception reveals.
    op.execute(
        "CREATE POLICY dispatcher ON ingestion_jobs FOR SELECT "
        "USING (current_setting('app.job_dispatch', true) = 'on')"
    )

    op.execute(
        """
        GRANT SELECT, INSERT, DELETE,
              UPDATE (status, error_code, page_count, indexed_at, updated_at)
              ON documents TO app_user;
        GRANT SELECT, INSERT, DELETE ON document_chunks TO app_user;
        GRANT SELECT, INSERT, DELETE, UPDATE (kind, attempts, claim_id, available_at)
              ON ingestion_jobs TO app_user;
        GRANT SELECT, INSERT ON usage_records TO app_user;
        """
    )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
