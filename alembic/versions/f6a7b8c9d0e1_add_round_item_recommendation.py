"""add round item recommendation

회차 항목에 LLM 추천 판정 {verdict, reason, rationale, model}. 전문가 판정 보조(확정 아님),
M3 뒤집힘 재검토의 추천과 같은 방식 (SPEC_m1-round-recommend).

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-09-04 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenario_round_items", sa.Column("recommendation", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("scenario_round_items", "recommendation")
