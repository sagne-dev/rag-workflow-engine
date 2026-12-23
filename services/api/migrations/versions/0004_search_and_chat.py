"""Word search on chunks; private conversations, messages and citations."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
TABLES = ("conversations", "messages", "message_citations")


def _tenant_id() -> sa.Column[object]:
    return sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False)


def _timestamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _parent_fk(column: str, table: str) -> sa.ForeignKeyConstraint:
    """Includes the tenant, so a row can never point into another tenant."""
    return sa.ForeignKeyConstraint(
        [column, "tenant_id"], [f"{table}.id", f"{table}.tenant_id"], ondelete="CASCADE"
    )


def upgrade() -> None:
    # `simple` has no language rules. `strip` drops word positions, which are not used.
    # There is deliberately no GIN index: PostgreSQL will not use one here, because
    # `@@` may not run before a row-level security check.
    op.add_column(
        "document_chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("strip(to_tsvector('simple'::regconfig, content))", persisted=True),
        ),
    )
    # Keeps the words in the row itself: reading them from side storage is slow.
    op.execute("ALTER TABLE document_chunks ALTER COLUMN search_vector SET STORAGE MAIN")

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.UniqueConstraint("id", "tenant_id"),
    )
    op.create_index(
        "ix_conversations_tenant_id_user_id_updated_at",
        "conversations",
        ["tenant_id", "user_id", "updated_at"],
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_id(),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("outcome", sa.String(32)),
        sa.Column("parts", postgresql.JSONB(), nullable=False),
        _timestamp("created_at"),
        _parent_fk("conversation_id", "conversations"),
        sa.UniqueConstraint("id", "tenant_id"),
        sa.UniqueConstraint("conversation_id", "position"),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="role"),
        sa.CheckConstraint("outcome IN ('answered', 'not_found', 'unverified')", name="outcome"),
    )
    op.create_table(
        "message_citations",
        sa.Column("message_id", sa.Uuid(), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        _tenant_id(),
        sa.Column("part_index", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer()),
        sa.Column("quote", sa.String(), nullable=False),
        _parent_fk("message_id", "messages"),
        # Erasing a document also erases everything quoted from it.
        _parent_fk("document_id", "documents"),
    )
    op.create_index("ix_message_citations_document_id", "message_citations", ["document_id"])

    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    # A conversation is visible only to its creator. The other two follow from it,
    # because these subqueries are themselves subject to row-level security.
    op.execute(
        f"""
        CREATE POLICY creator ON conversations
            USING (tenant_id = {TENANT} AND user_id = {USER});
        CREATE POLICY creator ON messages
            USING (tenant_id = {TENANT} AND EXISTS (
                SELECT FROM conversations WHERE conversations.id = conversation_id));
        CREATE POLICY creator ON message_citations
            USING (tenant_id = {TENANT} AND EXISTS (
                SELECT FROM messages WHERE messages.id = message_id));
        GRANT SELECT, INSERT, DELETE, UPDATE (updated_at) ON conversations TO app_user;
        GRANT SELECT, INSERT ON messages, message_citations TO app_user;
        """  # noqa: S608  # only the constants above are inserted
    )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_column("document_chunks", "search_vector")
