"""TestSuiteRecord ORM 모델.

test_suites 테이블을 정의한다. TestSuite 메타데이터를 저장하고,
실제 TestCase 데이터는 S3에 JSON으로 저장하는 원칙을 따른다 (ADR-002).

데이터 보존 정책: test_suites 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from uuid import UUID

from sqlalchemy import ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base, TimestampMixin


class TestSuiteRecord(TimestampMixin, Base):
    """TestSuite 메타데이터 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        experiment_id: 실험 FK (experiments.id). nullable=False, indexed.
        name: TestSuite 이름 (필수, 최대 255자).
        total_cases: 전체 TestCase 수 (기본값 0).
        artifact_path: S3 저장 경로 (test-suites/{suite_id}.json).
        system_prompt: test-agent에 적용할 시스템 프롬프트 (nullable, 기존 데이터 호환).
        source_document_path: 원본 문서 S3 경로 (nullable). M2에서 test-agent /configure 시 s3_document_paths로 전달.
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
        experiment: Experiment 관계.
    """

    __tablename__ = "test_suites"

    experiment_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("experiments.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    source_document_path: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)

    experiment = relationship("Experiment", backref="test_suites")

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return f"<TestSuiteRecord(id={self.id!r}, name={self.name!r}, " f"total_cases={self.total_cases!r})>"
