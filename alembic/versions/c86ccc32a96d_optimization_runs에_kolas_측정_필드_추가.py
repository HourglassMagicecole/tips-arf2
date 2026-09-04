"""optimization_runs에 KOLAS 측정 필드 추가

Revision ID: c86ccc32a96d
Revises: c3f8a1e29d64
Create Date: 2026-09-01 01:04:01.365264

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c86ccc32a96d"
down_revision: str | None = "c3f8a1e29d64"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 무관한 인덱스 드리프트(autogenerate가 주운 것)는 제거했다 — KOLAS 컬럼 추가만 남긴다.
    op.add_column("optimization_runs", sa.Column("category", sa.String(length=20), nullable=True))
    op.add_column("optimization_runs", sa.Column("track", sa.String(length=10), nullable=True))
    op.add_column("optimization_runs", sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("optimization_runs", sa.Column("baseline_fail_count", sa.Integer(), nullable=True))
    op.add_column("optimization_runs", sa.Column("final_fail_count", sa.Integer(), nullable=True))
    op.add_column("optimization_runs", sa.Column("improvement_basis", sa.String(length=20), nullable=True))
    op.add_column("optimization_runs", sa.Column("meets_improvement_target", sa.Boolean(), nullable=True))
    op.add_column("optimization_runs", sa.Column("avg_trial_seconds", sa.Float(), nullable=True))
    op.add_column("optimization_runs", sa.Column("meets_speed_target", sa.Boolean(), nullable=True))
    op.add_column("optimization_runs", sa.Column("flip_review", postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column("optimization_runs", "flip_review")
    op.drop_column("optimization_runs", "meets_speed_target")
    op.drop_column("optimization_runs", "avg_trial_seconds")
    op.drop_column("optimization_runs", "meets_improvement_target")
    op.drop_column("optimization_runs", "improvement_basis")
    op.drop_column("optimization_runs", "final_fail_count")
    op.drop_column("optimization_runs", "baseline_fail_count")
    op.drop_column("optimization_runs", "config_json")
    op.drop_column("optimization_runs", "track")
    op.drop_column("optimization_runs", "category")
