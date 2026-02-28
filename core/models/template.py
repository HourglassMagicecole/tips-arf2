"""Template ORM 모델.

templates 테이블을 정의한다. Agent 유형별 기본 템플릿과
커스텀 템플릿을 저장한다 (ADR-002).

데이터 보존 정책: templates 테이블 데이터는 무기한 보존한다.
자동 삭제 로직이나 TTL을 구현하지 않는다 (ADR-008).
"""

from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class Template(TimestampMixin, Base):
    """Agent 유형별 템플릿 ORM 모델.

    Data retention policy: indefinite preservation, no automatic deletion (ADR-008).

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        name: 템플릿 이름 (필수, 최대 255자).
        agent_type: Agent 유형 (필수, 최대 100자). 예: "역량진단", "상담", "학습멘토".
        category: 카테고리 (필수, 최대 100자). 예: "testing", "training", "security".
        prompt_template: 프롬프트 템플릿 내용 (필수).
        parameters: 기본 파라미터 (JSONB). nullable.
        is_default: 기본 제공 템플릿 여부. 기본값 False.
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
    """

    __tablename__ = "templates"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    agent_type: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    def __init__(self, **kwargs: object) -> None:
        """기본값 보장을 위한 생성자 오버라이드.

        SQLAlchemy의 Column default는 DB flush 시에만 적용되므로,
        Python 인스턴스 생성 시에도 기본값을 보장한다.
        """
        if "is_default" not in kwargs:
            kwargs["is_default"] = False
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return (
            f"<Template(id={self.id!r}, name={self.name!r}, "
            f"agent_type={self.agent_type!r}, category={self.category!r})>"
        )
