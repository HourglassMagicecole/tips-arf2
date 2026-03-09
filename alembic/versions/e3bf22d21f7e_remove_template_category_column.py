"""remove_template_category_column

Revision ID: e3bf22d21f7e
Revises: 008
Create Date: 2026-03-09 13:38:16.873535

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3bf22d21f7e"
down_revision: str | None = "008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_templates_category"), table_name="templates")
    op.drop_column("templates", "category")


def downgrade() -> None:
    op.add_column(
        "templates",
        sa.Column("category", sa.VARCHAR(length=100), autoincrement=False, nullable=False, server_default="testing"),
    )
    op.create_index(op.f("ix_templates_category"), "templates", ["category"], unique=False)
