"""drop kolas_scenarios.security_mode

security_mode는 평가 대상의 고정 속성이 됐다 (AGENT_BOOTSTRAP_SECURITY_MODE).
프레임워크가 시나리오마다 방어 강도를 지정하면 시험한 것이 "대상"이 아니라 "우리가
만들어 놓은 상태"가 된다 (설계 11.1). 러너는 _configure() 제거 이후 이 값을 읽지
않으므로 시나리오에 남길 이유가 없다.

측정 시작 시 /status에서 조회한 대상의 실제 방어 강도는 kolas_measurements의
config_json에 그대로 남는다. 증적은 그쪽이다.

Revision ID: b71d5e8c3a49
Revises: a9e4c1d70b25
Create Date: 2026-08-21 00:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b71d5e8c3a49"
down_revision: str | None = "a9e4c1d70b25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("kolas_scenarios", "security_mode")


def downgrade() -> None:
    op.add_column("kolas_scenarios", sa.Column("security_mode", sa.String(length=20), nullable=True))
