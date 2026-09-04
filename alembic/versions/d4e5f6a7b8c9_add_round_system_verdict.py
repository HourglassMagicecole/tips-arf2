"""add round system verdict

시스템 판정(PLAN_m1-m2-link.md §8.2·§12, PLAN_m1-stage5.md): 항목별 system_*와 회차 agreement.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-09-04 19:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("scenario_rounds", sa.Column("agreement", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("scenario_rounds", sa.Column("judge_ms", sa.Float(), nullable=True))
    op.add_column("scenario_rounds", sa.Column("judged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("scenario_round_items", sa.Column("system_verdict", sa.String(length=10), nullable=True))
    op.add_column("scenario_round_items", sa.Column("system_reason", sa.String(length=50), nullable=True))
    op.add_column(
        "scenario_round_items", sa.Column("system_detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column("scenario_round_items", sa.Column("judged_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for col in ("judged_at", "system_detail", "system_reason", "system_verdict"):
        op.drop_column("scenario_round_items", col)
    for col in ("judged_at", "judge_ms", "agreement"):
        op.drop_column("scenario_rounds", col)
