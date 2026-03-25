"""add_transferred_at_to_evaluation_runs

Revision ID: 6555ba92f338
Revises: dd66db51cbbc
Create Date: 2026-03-24 15:42:32.521796

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6555ba92f338'
down_revision: Union[str, None] = 'dd66db51cbbc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('evaluation_runs', sa.Column('transferred_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('evaluation_runs', 'transferred_at')
