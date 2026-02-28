"""LLMCostRecord ORM 모델.

llm_cost_tracking 테이블을 정의한다. LLM API 호출 비용을 기록하고,
파이프라인별 비용 추적 및 상한 검사에 사용한다 (ADR-008).

데이터 보존 정책: llm_cost_tracking 테이블 데이터는 1년 보존한다 (ADR-008).
보존 기한이 지난 레코드는 운영 정책에 따라 주기적으로 삭제한다.

FK 보류 사유: pipeline_run_id는 pipeline_runs 테이블이 Epic 5에서 구현되면
FK 제약을 추가할 예정이다. 현 단계(Epic 1)에서는 FK 없이 UUID 컬럼으로만 저장한다.
"""

from uuid import UUID

from sqlalchemy import Float, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class LLMCostRecord(TimestampMixin, Base):
    """LLM API 호출 비용 기록 ORM 모델.

    Data retention policy: 1-year preservation, periodic cleanup by ops policy (ADR-008).

    FK note: pipeline_run_id will have a FK constraint to pipeline_runs.id
    once the pipeline_runs table is implemented in Epic 5. Currently stored
    as a plain UUID column without FK constraint.

    Attributes:
        id: UUID 기본 키 (TimestampMixin 상속).
        pipeline_run_id: 파이프라인 실행 ID (nullable, FK 보류).
        module: 호출 모듈명 (m1, m2, m3 등).
        operation: 수행 작업명.
        provider: LLM 제공자 (openai, anthropic 등).
        model: LLM 모델명 (gpt-4o, claude-3-5-sonnet 등).
        input_tokens: 입력 토큰 수.
        output_tokens: 출력 토큰 수.
        estimated_cost_usd: 추정 비용 (USD).
        created_at: 생성 시각 (TimestampMixin 상속).
        updated_at: 수정 시각 (TimestampMixin 상속).
    """

    __tablename__ = "llm_cost_tracking"

    pipeline_run_id: Mapped[UUID | None] = mapped_column(
        Uuid, nullable=True, index=True
    )
    module: Mapped[str] = mapped_column(String(50), nullable=False)
    operation: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False)

    def __repr__(self) -> str:
        """디버깅용 문자열 표현."""
        return (
            f"<LLMCostRecord("
            f"id={self.id!r}, "
            f"module={self.module!r}, "
            f"model={self.model!r}, "
            f"cost=${self.estimated_cost_usd:.6f}"
            f")>"
        )
