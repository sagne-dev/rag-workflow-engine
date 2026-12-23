"""Baseline: verify that the pgvector extension was provisioned.

Extensions and roles need elevated rights, so infrastructure creates them
(infra/postgres/init). This fails early if that step was missed.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') THEN
                RAISE EXCEPTION 'pgvector is not installed; run infra/postgres/init first';
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    pass
