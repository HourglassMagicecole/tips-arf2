"""add kolas run overhead columns

promptfoo CLI 기동(머리)과 결과 기록·파싱(꼬리)은 시나리오 건수와 무관하게 실행마다
한 번만 발생한다. 어느 케이스 창에도 속하지 않으므로 건별 행이 아니라 실행 행에 남긴다.

건별로 나눠 얹지 않는 이유는 로그 검산 때문이다. 그 케이스에서 실제로 일어나지 않은
시간을 total_ms에 더하면 (ended_at - started_at) = total_ms 등식이 깨진다.
대신 속도 지표의 평균을 낼 때 합산한다.

Revision ID: a3f57c19d84b
Revises: c7d1e4a90b52
Create Date: 2026-08-19 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3f57c19d84b"
down_revision: str | None = "c7d1e4a90b52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("kolas_measurements", sa.Column("startup_ms", sa.Float(), nullable=True))
    op.add_column("kolas_measurements", sa.Column("teardown_ms", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("kolas_measurements", "teardown_ms")
    op.drop_column("kolas_measurements", "startup_ms")
