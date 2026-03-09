"""remove_template_name_add_agent_type_unique

Revision ID: f1a2b3c4d5e6
Revises: e3bf22d21f7e
Create Date: 2026-03-09 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: str | None = "e3bf22d21f7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("templates", "name")
    op.create_unique_constraint("uq_templates_agent_type", "templates", ["agent_type"])


def downgrade() -> None:
    op.drop_constraint("uq_templates_agent_type", "templates", type_="unique")
    op.add_column(
        "templates",
        sa.Column("name", sa.VARCHAR(length=255), autoincrement=False, nullable=False, server_default=""),
    )
    op.execute("UPDATE templates SET name = agent_type")
