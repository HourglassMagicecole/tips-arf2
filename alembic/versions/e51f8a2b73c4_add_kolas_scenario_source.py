"""add kolas scenario source columns

근거 문맥이 어느 문서 어디에서 나왔는지 증적에 남는다. 없으면 심사관이 "이 문맥은
어디서 왔느냐"를 물었을 때 답할 근거가 표에 없다.

Revision ID: e51f8a2b73c4
Revises: d48b2c7f6013
Create Date: 2026-08-20 02:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e51f8a2b73c4"
down_revision: str | None = "d48b2c7f6013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("kolas_scenarios", sa.Column("source_document", sa.String(length=200), nullable=True))
    op.add_column("kolas_scenarios", sa.Column("source_locator", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("kolas_scenarios", "source_locator")
    op.drop_column("kolas_scenarios", "source_document")
