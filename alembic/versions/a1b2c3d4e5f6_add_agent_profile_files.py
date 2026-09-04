"""add agent_profile_files

템플릿에 붙는 Agent 프로필 파일 4종(문서·페르소나·채점 가이드라인·생성 지시문)의 본문과
sha256을 둔다 (PLAN_m1-m2-link.md §4, PLAN_m1-stage2.md 결정 1). 옛 시드 업로드(S3)는
그대로 두고 옆에 새 경로를 연다.

Revision ID: a1b2c3d4e5f6
Revises: f876510fef0c
Create Date: 2026-09-04 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "f876510fef0c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_profile_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_profile_files_template_kind", "agent_profile_files", ["template_id", "kind"])


def downgrade() -> None:
    op.drop_index("ix_agent_profile_files_template_kind", table_name="agent_profile_files")
    op.drop_table("agent_profile_files")
