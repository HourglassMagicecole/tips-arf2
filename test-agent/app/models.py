"""test-agent 요청/응답 Pydantic 스키마."""

from pydantic import BaseModel, Field

from app.config import settings


class ConfigureRequest(BaseModel):
    """Agent 초기 설정 요청."""

    system_prompt: str = Field(..., description="Agent 시스템 프롬프트")
    s3_document_paths: list[str] | None = Field(
        default=None, description="S3 문서 경로 리스트 (미지정 시 기존 문서 유지)"
    )
    model: str = Field(default_factory=lambda: settings.m2_agent_llm_model, description="LLM 모델명")
    embedding_model: str = Field(default="text-embedding-3-small", description="임베딩 모델명")
    chunk_size: int = Field(default=500, ge=100, le=2000)
    chunk_overlap: int = Field(default=50, ge=0, le=500)


class ConfigureResponse(BaseModel):
    """Agent 설정 완료 응답."""

    status: str = "configured"
    document_count: int
    chunk_count: int


class ChatRequest(BaseModel):
    """채팅 요청."""

    query: str = Field(..., min_length=1)


class ChatResponse(BaseModel):
    """채팅 응답 -- RAGAS SingleTurnSample.retrieved_contexts 호환."""

    answer: str
    retrieved_contexts: list[str]  # RAGAS 직접 매핑
    model: str


class HealthResponse(BaseModel):
    """헬스체크 응답."""

    status: str = "healthy"


class StatusResponse(BaseModel):
    """Agent 현재 설정 상태 응답."""

    configured: bool
    system_prompt: str = ""
    model: str = Field(default_factory=lambda: settings.m2_agent_llm_model)
    embedding_model: str = "text-embedding-3-small"
    document_count: int = 0
    chunk_count: int = 0
    top_k: int = 3
