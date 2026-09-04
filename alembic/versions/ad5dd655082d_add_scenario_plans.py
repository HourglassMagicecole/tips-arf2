"""add scenario plans

축별 생성 계획(SPEC_m1-generation-plan): 회차 수·회차당 건수를 입력해 회차별 재료(단위·조문·힌트)를
미리 짜고, 회차가 잠길 때 재배분한다. 회차엔 계획의 몇 번째인지(plan_round_no)를 남긴다.

Revision ID: ad5dd655082d
Revises: f6a7b8c9d0e1
Create Date: 2026-09-05 00:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "ad5dd655082d"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scenario_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("axis", sa.String(length=50), nullable=False),
        sa.Column("rounds", sa.Integer(), nullable=False),
        sa.Column("per_round", sa.Integer(), nullable=False),
        sa.Column("profile_hashes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("targets", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("hint_pool", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("history", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "axis", name="uq_scenario_plans_template_axis"),
    )
    op.create_index("ix_scenario_plans_template_id", "scenario_plans", ["template_id"])
    op.add_column("scenario_rounds", sa.Column("plan_round_no", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenario_rounds", "plan_round_no")
    op.drop_index("ix_scenario_plans_template_id", table_name="scenario_plans")
    op.drop_table("scenario_plans")
