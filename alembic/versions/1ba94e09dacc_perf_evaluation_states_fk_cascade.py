"""perf_evaluation_states FK cascade

Revision ID: 1ba94e09dacc
Revises: b60858308afa
Create Date: 2026-03-25 19:13:26.839766

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1ba94e09dacc"
down_revision: Union[str, None] = "b60858308afa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("perf_evaluation_states_experiment_id_fkey", "perf_evaluation_states", type_="foreignkey")
    op.create_foreign_key(
        "perf_evaluation_states_experiment_id_fkey",
        "perf_evaluation_states",
        "experiments",
        ["experiment_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("perf_evaluation_states_experiment_id_fkey", "perf_evaluation_states", type_="foreignkey")
    op.create_foreign_key(
        "perf_evaluation_states_experiment_id_fkey", "perf_evaluation_states", "experiments", ["experiment_id"], ["id"]
    )
