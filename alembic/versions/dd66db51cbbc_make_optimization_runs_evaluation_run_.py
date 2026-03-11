"""make optimization_runs.evaluation_run_id nullable

Revision ID: dd66db51cbbc
Revises: a7b8c9d0e1f2
Create Date: 2026-03-11 09:57:11.714813

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "dd66db51cbbc"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("optimization_runs", "evaluation_run_id", existing_type=sa.UUID(), nullable=True)


def downgrade() -> None:
    op.alter_column("optimization_runs", "evaluation_run_id", existing_type=sa.UUID(), nullable=False)
