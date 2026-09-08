"""add kolas measurement item recommendation

측정 항목에 LLM 추천 판정 {verdict, rationale, model}. 전문가 판정 보조(확정 아님),
M1 회차 추천과 같은 방식 (SPEC_m2-verdict-recommend).

Revision ID: b7c8d9e0f1a2
Revises: ad5dd655082d
Create Date: 2026-09-07 21:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b7c8d9e0f1a2"
down_revision: str | None = "ad5dd655082d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "kolas_measurement_items",
        sa.Column("recommendation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("kolas_measurement_items", "recommendation")
