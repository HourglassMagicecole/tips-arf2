"""add round item verdict columns

전문가 판정(PLAN_m1-m2-link.md §7, PLAN_m1-stage4.md): FAIL 이유·메모·판정 시각.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-09-04 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("scenario_round_items", sa.Column("expert_reason", sa.String(length=50), nullable=True))
    op.add_column("scenario_round_items", sa.Column("expert_memo", sa.Text(), nullable=True))
    op.add_column("scenario_round_items", sa.Column("verdict_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("scenario_round_items", "verdict_at")
    op.drop_column("scenario_round_items", "expert_memo")
    op.drop_column("scenario_round_items", "expert_reason")
