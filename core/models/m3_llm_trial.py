"""M3LlmTrialRecord ORM 모델.

m3_llm_trials 테이블 — LLM 트랙 판에서 조합 1건 시험의 결과를 건별로 저장한다
(docs/plans/PLAN_m3-kolas-stage3.md Task E). 조합이 끝날 때마다 바로 저장해
중간에 죽어도 그 지점까지의 증적이 남는다 (M2 건별 커밋과 같은 철학).

데이터 보존 정책: 무기한 보존, 자동 삭제 없음 (ADR-008).
"""

from uuid import UUID

from sqlalchemy import Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from core.models.base import Base, TimestampMixin


class M3LlmTrialRecord(TimestampMixin, Base):
    """LLM 트랙 조합(Trial) 1건의 결과."""

    __tablename__ = "m3_llm_trials"

    optimization_run_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("optimization_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    combo_index: Mapped[int] = mapped_column(Integer, nullable=False)
    # 조합 설정 (LLMCandidate 직렬화 — 모델·effort·변형 이름·프롬프트)
    combo_config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    # 결과 칸은 nullable — 실패한 조합도 행이 남아야 한다
    pass_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fail_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 조합 1건 시험 시간 (Celery task received~succeeded, PLAN §6)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 건별 판정 [{scenario_id, passed, reason, answer}] — 뒤집힘 재검토의 재료
    verdicts: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # passive_deletes: run 삭제 시 ORM이 FK를 NULL로 만들지 않고 DB의 ON DELETE CASCADE에 맡긴다
    optimization_run = relationship(
        "OptimizationRunRecord",
        backref=backref("llm_trials", passive_deletes=True),
    )

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return (
            f"<M3LlmTrialRecord(run={self.optimization_run_id!r}, combo={self.combo_index!r}, "
            f"status={self.status!r}, pass={self.pass_count!r})>"
        )
