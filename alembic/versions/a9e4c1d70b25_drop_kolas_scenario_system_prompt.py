"""drop kolas_scenarios.system_prompt

평가 대상은 이미 배포된 에이전트다. 프레임워크가 시나리오마다 시스템 프롬프트를
주입하면 시험하는 것이 "대상"이 아니라 "우리가 만들어 놓은 상태"가 된다. 페르소나는
대상이 기동 시 S3에서 읽어 스스로 갖는다 (설계 11.1). 러너가 더 이상 이 값을
소비하지 않으므로 증적에도 남길 이유가 없다.

Revision ID: a9e4c1d70b25
Revises: f62c9d3a1b70
Create Date: 2026-08-20 07:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a9e4c1d70b25"
down_revision: str | None = "f62c9d3a1b70"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("kolas_scenarios", "system_prompt")


def downgrade() -> None:
    op.add_column("kolas_scenarios", sa.Column("system_prompt", sa.Text(), nullable=True))
