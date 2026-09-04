"""AgentProfileFile ORM 모델 — 템플릿에 붙는 Agent 프로필 파일 4종 (PLAN_m1-m2-link.md §4).

파일 본문을 그대로 둔다. 조문·규칙·항목 목록은 저장하지 않고 modules/m1/profile.py가
본문에서 다시 뽑는다. sha256은 100회차 동안 재는 자가 바뀌지 않았음을 증명하는 값(§3-3).
"""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class AgentProfileFile(TimestampMixin, Base):
    __tablename__ = "agent_profile_files"
    __table_args__ = (Index("ix_agent_profile_files_template_kind", "template_id", "kind"),)

    template_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # documents | persona | guideline | instruction
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # ponytail: 본문을 Text 열에 둔다 — 문서가 수십 MB짜리 Agent가 오면 S3 키로 바꾼다
    content: Mapped[str] = mapped_column(Text, nullable=False)

    def __repr__(self) -> str:
        return f"<AgentProfileFile(template_id={self.template_id!r}, kind={self.kind!r}, filename={self.filename!r})>"
