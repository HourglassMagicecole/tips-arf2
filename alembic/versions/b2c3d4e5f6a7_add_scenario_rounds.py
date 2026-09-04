"""add scenario_rounds / scenario_round_items

M1 회차(축별 10건)와 그 시나리오 행. 회차 결과를 S3가 아니라 표에 둔다
(PLAN_m1-stage3.md 결정 1). CSV·MD는 내려받을 때 만든다.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-09-04 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scenario_rounds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("axis", sa.String(length=50), nullable=False),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("allocation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("profile_hashes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("total_ms", sa.Float(), nullable=True),
        sa.Column("llm_ms", sa.Float(), nullable=True),
        sa.Column("per_item_ms", sa.Float(), nullable=True),
        sa.Column("task_id", sa.String(length=100), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "axis", "round_no", name="uq_scenario_round_no"),
    )
    op.create_index("ix_scenario_rounds_template_id", "scenario_rounds", ["template_id"])
    op.create_table(
        "scenario_round_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("round_id", sa.Uuid(), sa.ForeignKey("scenario_rounds.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("scenario_id", sa.String(length=50), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("sub_category", sa.String(length=100), nullable=False),
        sa.Column("unit", sa.String(length=100), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        sa.Column("expected_answer", sa.Text(), nullable=False),
        sa.Column("source_document", sa.String(length=300), nullable=False),
        sa.Column("source_locator", sa.String(length=300), nullable=False),
        sa.Column("assertions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("machine_ok", sa.Boolean(), nullable=False),
        sa.Column("machine_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generated", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expert_verdict", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scenario_round_items_round_id", "scenario_round_items", ["round_id"])


def downgrade() -> None:
    op.drop_index("ix_scenario_round_items_round_id", table_name="scenario_round_items")
    op.drop_table("scenario_round_items")
    op.drop_index("ix_scenario_rounds_template_id", table_name="scenario_rounds")
    op.drop_table("scenario_rounds")
