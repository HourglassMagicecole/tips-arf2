"""add kolas overhead llm time

머리·꼬리 구간에서도 LLM 대기 시간을 뺀다(설계 2.3의 framework_ms 정의). 채점 기준이
첫 케이스 전에 LLM을 부르는데(실측 14.2초), 빼지 않으면 그 대기가 프레임워크 시간으로
계상된다.

뺀 값을 버리지 않고 남기는 것은 검산 5번 때문이다 --
실행 전체 = 건별 합 + 머리 + 꼬리 + 이 값.

Revision ID: f62c9d3a1b70
Revises: e51f8a2b73c4
Create Date: 2026-08-20 02:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f62c9d3a1b70"
down_revision: str | None = "e51f8a2b73c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("kolas_measurements", sa.Column("overhead_llm_api_ms", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("kolas_measurements", "overhead_llm_api_ms")
