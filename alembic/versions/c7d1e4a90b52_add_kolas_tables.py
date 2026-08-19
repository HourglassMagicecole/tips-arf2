"""add kolas measurement tables

Revision ID: c7d1e4a90b52
Revises: 1ba94e09dacc
Create Date: 2026-08-19 07:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7d1e4a90b52"
down_revision: str | None = "1ba94e09dacc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kolas_datasets",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("version", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "version", name="uq_kolas_dataset_name_version"),
    )

    op.create_table(
        "kolas_scenarios",
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.String(length=50), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("sub_category", sa.String(length=100), nullable=True),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("expected_answer", sa.Text(), nullable=True),
        sa.Column("assertions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("security_mode", sa.String(length=20), nullable=True),
        sa.Column("review_status", sa.String(length=20), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id"], ["kolas_datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "scenario_id", name="uq_kolas_scenario_dataset_scenario"),
    )
    op.create_index(op.f("ix_kolas_scenarios_dataset_id"), "kolas_scenarios", ["dataset_id"], unique=False)

    op.create_table(
        "kolas_measurements",
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_ms", sa.Float(), nullable=True),
        sa.Column("llm_api_ms", sa.Float(), nullable=True),
        sa.Column("framework_ms", sa.Float(), nullable=True),
        sa.Column("verdict_completed", sa.Integer(), nullable=False),
        sa.Column("total_scenarios", sa.Integer(), nullable=False),
        sa.Column("loss_overall", sa.Float(), nullable=True),
        sa.Column("loss_by_category", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        # RESTRICT: 측정 증적이 남은 데이터셋이 사라지면 심사관이 검산할 수 없다
        sa.ForeignKeyConstraint(["dataset_id"], ["kolas_datasets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_kolas_measurements_dataset_id"), "kolas_measurements", ["dataset_id"], unique=False)

    op.create_table(
        "kolas_measurement_items",
        sa.Column("measurement_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.Uuid(), nullable=False),
        sa.Column("agent_response", sa.Text(), nullable=True),
        sa.Column("retrieved_contexts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        # null = 미판정. 기본값을 주면 검토를 건너뛰어도 Loss가 0으로 나온다
        sa.Column("expert_verdict", sa.String(length=10), nullable=True),
        sa.Column("verdict_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("system_verdict", sa.String(length=10), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=True),
        sa.Column("total_ms", sa.Float(), nullable=True),
        sa.Column("llm_api_ms", sa.Float(), nullable=True),
        sa.Column("framework_ms", sa.Float(), nullable=True),
        sa.Column("agent_ms", sa.Float(), nullable=True),
        sa.Column("raw_result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["measurement_id"], ["kolas_measurements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["scenario_id"], ["kolas_scenarios.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        # 재채점은 덮어쓰기다. 이력을 남기지 않는다
        sa.UniqueConstraint("measurement_id", "scenario_id", name="uq_kolas_item_measurement_scenario"),
    )
    op.create_index(
        op.f("ix_kolas_measurement_items_measurement_id"),
        "kolas_measurement_items",
        ["measurement_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_kolas_measurement_items_scenario_id"), "kolas_measurement_items", ["scenario_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_kolas_measurement_items_scenario_id"), table_name="kolas_measurement_items")
    op.drop_index(op.f("ix_kolas_measurement_items_measurement_id"), table_name="kolas_measurement_items")
    op.drop_table("kolas_measurement_items")
    op.drop_index(op.f("ix_kolas_measurements_dataset_id"), table_name="kolas_measurements")
    op.drop_table("kolas_measurements")
    op.drop_index(op.f("ix_kolas_scenarios_dataset_id"), table_name="kolas_scenarios")
    op.drop_table("kolas_scenarios")
    op.drop_table("kolas_datasets")
