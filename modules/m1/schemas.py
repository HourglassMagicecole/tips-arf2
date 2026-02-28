"""M1 모듈 전용 요청/응답 Pydantic v2 스키마.

TemplateResponse: Template ORM 모델 → API 응답 변환용.
TemplateListResponse: 템플릿 목록 응답용.
GenerationRequest: 합성 테스트케이스 생성 요청.
GenerationResponse: 합성 테스트케이스 생성 응답.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.schemas.test_case import TestCase, TestType


class TemplateResponse(BaseModel):
    """템플릿 조회 응답 스키마.

    Template ORM 모델에서 model_validate()로 직접 변환 가능.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    agent_type: str
    category: str
    prompt_template: str
    parameters: dict | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class TemplateListResponse(BaseModel):
    """템플릿 목록 응답 스키마."""

    templates: list[TemplateResponse]
    total: int


class GenerationRequest(BaseModel):
    """합성 테스트케이스 생성 요청 스키마.

    Args:
        template_id: 사용할 템플릿 ID.
        test_type: 테스트 타입 (testing/training/security).
        num_questions: 생성할 질문 수 (1~1000, 기본값 50).
        difficulty_distribution: 난이도 분포 (합이 1.0, 허용 오차 0.01).
        domain: 도메인 카테고리 (선택).
        domain_description: 도메인 설명 텍스트 (선택).
        seed_data_path: 시드 데이터 S3 경로.
        language: 생성 언어 (기본값 "ko").
    """

    template_id: UUID
    test_type: TestType
    num_questions: int = Field(default=50, ge=1, le=1000)
    difficulty_distribution: dict[str, float] | None = None
    domain: str | None = None
    domain_description: str | None = None
    seed_data_path: str
    language: str = "ko"

    @field_validator("difficulty_distribution")
    @classmethod
    def validate_difficulty_distribution(
        cls, v: dict[str, float] | None
    ) -> dict[str, float] | None:
        """difficulty_distribution 값의 합이 1.0이어야 한다 (허용 오차 0.01)."""
        if v is None:
            return v
        total = sum(v.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(
                f"difficulty_distribution 합이 1.0이어야 합니다 (현재: {total})"
            )
        return v


class GenerationResponse(BaseModel):
    """합성 테스트케이스 생성 응답 스키마.

    Args:
        test_cases: 생성된 테스트케이스 목록.
        total_generated: 생성된 총 건수.
        generation_time_seconds: 시스템 처리 시간 (LLM 호출 시간 제외).
        llm_time_seconds: LLM API 호출 시간.
        estimated_cost_usd: 추정 비용 (USD).
    """

    test_cases: list[TestCase]
    total_generated: int
    generation_time_seconds: float
    llm_time_seconds: float | None = None
    estimated_cost_usd: float | None = None
