"""create evaluation_runs table

Revision ID: 005
Revises: 004
Create Date: 2026-03-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "experiment_id",
            sa.Uuid(),
            sa.ForeignKey("experiments.id"),
            nullable=False,
        ),
        sa.Column(
            "suite_id",
            sa.Uuid(),
            sa.ForeignKey("test_suites.id"),
            nullable=False,
        ),
        sa.Column("agent_endpoint", sa.String(2048), nullable=False),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("aggregate_metrics", JSONB, nullable=True),
        sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "security_findings_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("artifact_path", sa.String(1024), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_evaluation_runs_experiment_id",
        "evaluation_runs",
        ["experiment_id"],
    )
    op.create_index(
        "ix_evaluation_runs_suite_id",
        "evaluation_runs",
        ["suite_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_evaluation_runs_suite_id", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_experiment_id", table_name="evaluation_runs")
    op.drop_table("evaluation_runs")
