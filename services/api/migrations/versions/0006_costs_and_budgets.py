"""What AI use costs, and how much each organization may spend."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column("usage_records", sa.Column("cost_nano_usd", sa.BigInteger()))
    # Without this, the policies would hide every row even from the owner.
    op.execute("ALTER TABLE usage_records NO FORCE ROW LEVEL SECURITY")
    op.execute("UPDATE usage_records SET cost_nano_usd = 0 WHERE provider = 'fake'")
    op.execute("ALTER TABLE usage_records FORCE ROW LEVEL SECURITY")
    op.create_index("ix_usage_records_created_at", "usage_records", ["created_at"])

    op.create_table(
        "tenant_budgets",
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("monthly_nano_usd", sa.BigInteger(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("monthly_nano_usd >= 0", name="not_negative"),
    )
    op.execute("ALTER TABLE tenant_budgets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenant_budgets FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY current_tenant ON tenant_budgets USING (tenant_id = {TENANT})")
    # Read only: nobody can raise a budget through the application.
    op.execute("GRANT SELECT ON tenant_budgets TO app_user")

    # The operator uses the schema owner's role, which the API and worker never have.
    op.execute("CREATE POLICY operator ON tenant_budgets TO CURRENT_USER USING (true)")
    for table in ("tenants", "usage_records"):
        op.execute(f"CREATE POLICY operator ON {table} FOR SELECT TO CURRENT_USER USING (true)")

    # The runtime role learns one number about all organizations together, and no more.
    op.execute(
        """
        CREATE FUNCTION total_cost_since(since timestamptz) RETURNS bigint
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
            SELECT coalesce(sum(cost_nano_usd), 0)::bigint
            FROM public.usage_records WHERE created_at >= since
        $$;
        REVOKE ALL ON FUNCTION total_cost_since FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION total_cost_since TO app_user;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION total_cost_since")
    for table in ("tenants", "usage_records"):
        op.execute(f"DROP POLICY operator ON {table}")
    op.drop_table("tenant_budgets")
    op.drop_index("ix_usage_records_created_at", "usage_records")
    op.drop_column("usage_records", "cost_nano_usd")
