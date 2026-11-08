"""Add incident investigation and approval-gated recovery records."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_incident_recovery"
down_revision: str | None = "0002_source_rate_limits"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "incidents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_type", sa.String(length=128), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("pipeline_id", sa.String(length=128), nullable=True),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("summary", sa.String(length=512), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name="ck_incident_severity"),
        sa.CheckConstraint("status IN ('open', 'investigating', 'resolved')", name="ck_incident_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_incident_status_created", "incidents", ["status", "created_at"])
    op.create_table(
        "investigation_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("observed_facts", sa.JSON(), nullable=False),
        sa.Column("hypotheses", sa.JSON(), nullable=False),
        sa.Column("recommended_actions", sa.JSON(), nullable=False),
        sa.Column("recovery_steps", sa.JSON(), nullable=False),
        sa.Column("affected_record_count", sa.Integer(), nullable=False),
        sa.Column("requires_human_approval", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "recovery_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("investigation_id", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("rationale", sa.String(length=512), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("batch_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=False),
        sa.Column("approved_by", sa.String(length=128), nullable=True),
        sa.Column("decision_note", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "action IN ('replay_dead_letter', 'retry_dataflow_job')", name="ck_recovery_action"
        ),
        sa.CheckConstraint(
            "status IN ('pending_approval', 'approved', 'rejected', 'completed', 'failed')",
            name="ck_recovery_status",
        ),
        sa.CheckConstraint("max_attempts BETWEEN 1 AND 5", name="ck_recovery_attempts"),
        sa.CheckConstraint("batch_size BETWEEN 1 AND 1000", name="ck_recovery_batch_size"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigation_reports.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recovery_incident_created", "recovery_executions", ["incident_id", "created_at"])
    op.create_table(
        "audit_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=36), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("audit_records")
    op.drop_index("ix_recovery_incident_created", table_name="recovery_executions")
    op.drop_table("recovery_executions")
    op.drop_table("investigation_reports")
    op.drop_index("ix_incident_status_created", table_name="incidents")
    op.drop_table("incidents")