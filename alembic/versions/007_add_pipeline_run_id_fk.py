"""add pipeline_run_id FK to llm_cost_tracking

Revision ID: 007
Revises: 006
Create Date: 2026-03-03

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "007"
down_revision: str | None = "006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_llm_cost_tracking_pipeline_run_id",
        "llm_cost_tracking",
        "pipeline_runs",
        ["pipeline_run_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_llm_cost_tracking_pipeline_run_id",
        "llm_cost_tracking",
        type_="foreignkey",
    )
