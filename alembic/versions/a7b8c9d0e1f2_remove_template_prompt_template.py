"""remove_template_prompt_template

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
Create Date: 2026-03-09 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("templates", "prompt_template")


def downgrade() -> None:
    op.add_column(
        "templates",
        sa.Column("prompt_template", sa.Text(), autoincrement=False, nullable=False, server_default=""),
    )
