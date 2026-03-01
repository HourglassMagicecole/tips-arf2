"""실험 관리 Pydantic v2 스키마.

ExperimentResponse: 실험 조회 응답.
ExperimentListResponse: 실험 목록 응답.
ExperimentCreateRequest: 실험 생성 요청.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExperimentResponse(BaseModel):
    """실험 조회 응답 스키마.

    Experiment ORM 모델에서 model_validate()로 직접 변환 가능.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class ExperimentListResponse(BaseModel):
    """실험 목록 응답 스키마."""

    experiments: list[ExperimentResponse]
    total: int


class ExperimentCreateRequest(BaseModel):
    """실험 생성 요청 스키마.

    Args:
        name: 실험 이름 (필수, 1~255자, 공백만으로는 불가).
    """

    name: str = Field(..., min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, v: str) -> str:
        """공백만으로 된 이름을 거부하고, 앞뒤 공백을 제거한다."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("실험 이름은 공백만으로 구성할 수 없습니다")
        return stripped
