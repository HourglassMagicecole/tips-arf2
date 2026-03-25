"""EvaluationRunRecord ORM 모델.

evaluation_runs 테이블을 정의한다. 평가 실행 메타데이터와 집계 메트릭을 저장한다.

데이터 보존 정책: evaluation_runs 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base, TimestampMixin


class EvaluationRunRecord(TimestampMixin, Base):
    """평가 실행 기록 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        experiment_id: 실험 FK (experiments.id). nullable=False.
        suite_id: TestSuite FK (test_suites.id). nullable=False.
        agent_endpoint: 평가 대상 Agent URL.
        status: 실행 상태 (pending/running/completed/failed). 기본값 "pending".
        aggregate_metrics: 집계 메트릭 (JSONB, MetricScores 직렬화).
        total_cases: 전체 TestCase 수. 기본값 0.
        passed_cases: 통과 TestCase 수. 기본값 0.
        security_findings_count: 보안 이슈 건수. 기본값 0.
        artifact_path: S3 결과 저장 경로.
        started_at: 실행 시작 시각.
        completed_at: 실행 완료 시각.
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
        experiment: Experiment 관계.
        test_suite: TestSuiteRecord 관계.
    """

    __tablename__ = "evaluation_runs"

    experiment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("experiments.id"),
        nullable=False,
    )
    suite_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("test_suites.id"),
        nullable=False,
    )
    agent_endpoint: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )
    aggregate_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    security_findings_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    artifact_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    transferred_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    experiment = relationship("Experiment", backref="evaluation_runs")
    test_suite = relationship("TestSuiteRecord", backref="evaluation_runs")

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return f"<EvaluationRunRecord(id={self.id!r}, status={self.status!r}, " f"total_cases={self.total_cases!r})>"
