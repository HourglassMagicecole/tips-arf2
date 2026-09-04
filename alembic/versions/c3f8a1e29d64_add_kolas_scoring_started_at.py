"""kolas_measurements에 채점 시작 시각을 더한다

started_at은 측정을 연 시각이라 채점 시작과 다르다. 설계 8장의 "전문가 판정이
시스템 판정보다 먼저"를 심사관이 증적 표로 검증하려면 채점 시각이 있어야 한다.
지금까지는 서버로그에만 있어 판정 시각과 대조하려면 로그를 뒤져야 했다.

Revision ID: c3f8a1e29d64
Revises: b71d5e8c3a49
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3f8a1e29d64"
down_revision: str | Sequence[str] | None = "b71d5e8c3a49"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "kolas_measurements",
        sa.Column("scoring_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("kolas_measurements", "scoring_started_at")
