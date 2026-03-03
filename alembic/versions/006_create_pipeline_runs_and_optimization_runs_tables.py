"""create pipeline_runs and optimization_runs tables

Revision ID: 006
Revises: 005
Create Date: 2026-03-03

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "006"
down_revision: str | None = "005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # pipeline_runs 테이블 생성
    op.create_table(
        "pipeline_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "experiment_id",
            sa.Uuid(),
            sa.ForeignKey("experiments.id"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("current_stage", sa.String(20), nullable=True),
        sa.Column("m1_task_id", sa.String(255), nullable=True),
        sa.Column("m2_task_id", sa.String(255), nullable=True),
        sa.Column("m3_task_id", sa.String(255), nullable=True),
        sa.Column(
            "m1_progress", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "m2_progress", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "m3_progress", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("config", JSONB, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "retry_from_run_id",
            sa.Uuid(),
            sa.ForeignKey("pipeline_runs.id"),
            nullable=True,
        ),
        sa.Column("retry_from_stage", sa.String(20), nullable=True),
        sa.Column("result_metadata", JSONB, nullable=True),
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
        "ix_pipeline_runs_experiment_id",
        "pipeline_runs",
        ["experiment_id"],
    )

    # optimization_runs 테이블 생성
    op.create_table(
        "optimization_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "experiment_id",
            sa.Uuid(),
            sa.ForeignKey("experiments.id"),
            nullable=False,
        ),
        sa.Column(
            "evaluation_run_id",
            sa.Uuid(),
            sa.ForeignKey("evaluation_runs.id"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "total_trials", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("best_trial_id", sa.Integer(), nullable=True),
        sa.Column("improvement_rate", sa.Float(), nullable=True),
        sa.Column("best_config", JSONB, nullable=True),
        sa.Column("weak_points", JSONB, nullable=True),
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
        "ix_optimization_runs_experiment_id",
        "optimization_runs",
        ["experiment_id"],
    )
    op.create_index(
        "ix_optimization_runs_evaluation_run_id",
        "optimization_runs",
        ["evaluation_run_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_optimization_runs_evaluation_run_id",
        table_name="optimization_runs",
    )
    op.drop_index(
        "ix_optimization_runs_experiment_id",
        table_name="optimization_runs",
    )
    op.drop_table("optimization_runs")
    op.drop_index(
        "ix_pipeline_runs_experiment_id", table_name="pipeline_runs"
    )
    op.drop_table("pipeline_runs")
