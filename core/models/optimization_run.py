"""OptimizationRunRecord ORM 모델.

optimization_runs 테이블을 정의한다. 최적화 실행 메타데이터와 결과를 저장한다.

데이터 보존 정책: optimization_runs 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base, TimestampMixin


class OptimizationRunRecord(TimestampMixin, Base):
    """최적화 실행 기록 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).
    """

    __tablename__ = "optimization_runs"

    experiment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("experiments.id"),
        nullable=False,
    )
    evaluation_run_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("evaluation_runs.id"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )
    total_trials: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    best_trial_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    improvement_rate: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    best_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    weak_points: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    experiment = relationship("Experiment", backref="optimization_runs")
    evaluation_run = relationship("EvaluationRunRecord", backref="optimization_runs")

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return (
            f"<OptimizationRunRecord(id={self.id!r}, status={self.status!r}, "
            f"total_trials={self.total_trials!r})>"
        )
