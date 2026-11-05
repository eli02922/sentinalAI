"""Add shared per-source rate-limit counters."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_source_rate_limits"
down_revision: str | None = "0001_initial_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_rate_limits",
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("source_id"),
    )


def downgrade() -> None:
    op.drop_table("source_rate_limits")
