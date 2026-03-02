"""PipelineRunRecord ORM 모델.

pipeline_runs 테이블을 정의한다. M1->M2->M3 파이프라인 실행 상태와 진행률을 저장한다.

데이터 보존 정책: pipeline_runs 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base, TimestampMixin


class PipelineRunRecord(TimestampMixin, Base):
    """파이프라인 실행 기록 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        experiment_id: 실험 FK (experiments.id). nullable=False.
        status: 파이프라인 상태 (pending/running/completed/failed). 기본값 'pending'.
        current_stage: 현재 실행 단계 (m1/m2/m3/completed). nullable.
        m1_task_id: M1 Celery task ID. nullable.
        m2_task_id: M2 Celery task ID. nullable.
        m3_task_id: M3 Celery task ID. nullable.
        m1_progress: M1 진행률 (0~100). 기본값 0.
        m2_progress: M2 진행률 (0~100). 기본값 0.
        m3_progress: M3 진행률 (0~100). 기본값 0.
        config: 파이프라인 설정 (JSONB). nullable.
        started_at: 실행 시작 시각. nullable.
        completed_at: 실행 완료 시각. nullable.
        error_message: 에러 메시지. nullable.
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
        experiment: Experiment 관계.
    """

    __tablename__ = "pipeline_runs"

    experiment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("experiments.id"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )
    current_stage: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )
    m1_task_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    m2_task_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    m3_task_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    m1_progress: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    m2_progress: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    m3_progress: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    retry_from_run_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("pipeline_runs.id"),
        nullable=True,
    )
    retry_from_stage: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )
    result_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    experiment = relationship("Experiment", backref="pipeline_runs")
    original_run = relationship("PipelineRunRecord", remote_side="PipelineRunRecord.id")

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return f"<PipelineRunRecord(id={self.id!r}, status={self.status!r}, " f"current_stage={self.current_stage!r})>"
