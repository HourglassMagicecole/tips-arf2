"""Experiment ORM 모델.

experiments 테이블을 정의한다. 실험 메타데이터를 저장하고,
상세 아티팩트는 S3에 저장하는 원칙을 따른다 (ADR-002).

데이터 보존 정책: experiments 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class Experiment(TimestampMixin, Base):
    """실험 메타데이터 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        name: 실험 이름 (필수, 최대 255자).
        description: 실험 설명 (선택).
        status: 실험 상태 (created, running, completed, failed). 기본값 'created'.
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
    """

    __tablename__ = "experiments"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="created")

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return f"<Experiment(id={self.id!r}, name={self.name!r}, status={self.status!r})>"
