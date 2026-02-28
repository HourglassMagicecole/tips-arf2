"""M1 모듈 전용 요청/응답 Pydantic v2 스키마.

TemplateResponse: Template ORM 모델 → API 응답 변환용.
TemplateListResponse: 템플릿 목록 응답용.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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
