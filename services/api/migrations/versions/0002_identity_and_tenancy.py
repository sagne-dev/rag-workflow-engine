"""Users, tenants, memberships, invitations and audit events, isolated by RLS."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = "'owner', 'admin', 'member', 'viewer'"
STATUSES = "'active', 'suspended'"


def _setting(name: str) -> str:
    # A setting reads as '' (not NULL) on a connection that used it before, and
    # ''::uuid raises. NULLIF makes missing context match no rows instead.
    return f"NULLIF(current_setting('app.{name}', true), '')"


TENANT = f"{_setting('tenant_id')}::uuid"
USER = f"{_setting('user_id')}::uuid"


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _timestamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _optional_timestamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True))


def _ref(name: str, target: str) -> sa.Column[object]:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{target}.id"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "users",
        _id(),
        sa.Column("issuer", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("display_name", sa.String()),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.UniqueConstraint("issuer", "subject"),
    )
    op.create_table(
        "tenants",
        _id(),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False, unique=True),
        sa.Column("status", sa.String(32), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="status"),
    )
    op.create_table(
        "memberships",
        _id(),
        _ref("tenant_id", "tenants"),
        _ref("user_id", "users"),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        _timestamp("created_at"),
        sa.UniqueConstraint("tenant_id", "user_id"),
        sa.CheckConstraint(f"role IN ({ROLES})", name="role"),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="status"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    op.create_table(
        "invitations",
        _id(),
        _ref("tenant_id", "tenants"),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        _optional_timestamp("accepted_at"),
        _optional_timestamp("revoked_at"),
        _ref("created_by", "users"),
        _timestamp("created_at"),
        sa.CheckConstraint(f"role IN ({ROLES})", name="role"),
    )
    op.create_index(
        "uq_invitations_open_email",
        "invitations",
        ["tenant_id", "email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )
    op.create_table(
        "audit_events",
        _id(),
        _ref("tenant_id", "tenants"),
        _ref("actor_user_id", "users"),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("resource_type", sa.String(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("request_id", sa.String()),
        sa.Column("metadata", postgresql.JSONB(), nullable=False),
        _timestamp("created_at"),
    )
    op.create_index(
        "ix_audit_events_tenant_id_created_at", "audit_events", ["tenant_id", "created_at"]
    )

    for table in ("users", "tenants", "memberships", "invitations", "audit_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # USING also acts as WITH CHECK when the latter is omitted.
    op.execute(
        f"""
        CREATE POLICY own_login ON users
            USING (issuer = {_setting("auth_issuer")} AND subject = {_setting("auth_subject")});
        CREATE POLICY fellow_members ON users FOR SELECT
            USING (EXISTS (SELECT 1 FROM memberships m
                           WHERE m.user_id = users.id AND m.tenant_id = {TENANT}));

        CREATE POLICY current_tenant ON tenants USING (id = {TENANT});
        CREATE POLICY own_tenants ON tenants FOR SELECT
            USING (EXISTS (SELECT 1 FROM memberships m
                           WHERE m.tenant_id = tenants.id AND m.user_id = {USER}));

        CREATE POLICY current_tenant ON memberships USING (tenant_id = {TENANT});
        CREATE POLICY own_memberships ON memberships FOR SELECT USING (user_id = {USER});

        CREATE POLICY current_tenant ON invitations USING (tenant_id = {TENANT});
        CREATE POLICY token_holder ON invitations FOR SELECT
            USING (token_hash = {_setting("invitation_hash")});

        CREATE POLICY current_tenant ON audit_events USING (tenant_id = {TENANT});
        """  # noqa: S608  # built only from the constants above
    )

    # Least privilege: only the columns the application changes are updatable.
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE (email, display_name, updated_at) ON users TO app_user;
        GRANT SELECT, INSERT, UPDATE (name, updated_at) ON tenants TO app_user;
        GRANT SELECT, INSERT, UPDATE (role), DELETE ON memberships TO app_user;
        GRANT SELECT, INSERT, UPDATE (accepted_at, revoked_at) ON invitations TO app_user;
        GRANT SELECT, INSERT ON audit_events TO app_user;
        """
    )


def downgrade() -> None:
    # The tenants and users policies refer to memberships, so drop them first.
    op.execute("DROP POLICY own_tenants ON tenants")
    op.execute("DROP POLICY fellow_members ON users")
    for table in ("audit_events", "invitations", "memberships", "tenants", "users"):
        op.drop_table(table)
