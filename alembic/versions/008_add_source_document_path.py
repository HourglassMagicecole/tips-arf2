"""add source_document_path to test_suites

Revision ID: 008
Revises: 2b7b34151914
Create Date: 2026-03-05

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "008"
down_revision: str | None = "2b7b34151914"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("test_suites", sa.Column("source_document_path", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("test_suites", "source_document_path")
