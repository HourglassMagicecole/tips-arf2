"""add kolas item window timestamps

증적 표와 서버로그가 대조 가능해야 한다. kolas_scenario_measured 로그에는 창 경계가
남는데 kolas_measurement_items에는 없어서, 심사관이 표만으로는 검산 1번
(ended_at - started_at = total_ms)을 할 수 없었다.

러너가 계산한 창 경계를 그대로 넣는다. 저장 시점의 시각을 찍으면 안 된다 --
그 지연만큼 total_ms와 어긋나고 500건을 순회하며 쓰면 누적된다.

Revision ID: d48b2c7f6013
Revises: a3f57c19d84b
Create Date: 2026-08-20 01:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d48b2c7f6013"
down_revision: str | None = "a3f57c19d84b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "kolas_measurement_items",
        sa.Column("measured_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "kolas_measurement_items",
        sa.Column("measured_ended_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("kolas_measurement_items", "measured_ended_at")
    op.drop_column("kolas_measurement_items", "measured_started_at")
