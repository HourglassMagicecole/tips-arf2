"""test-agent 요청/응답 Pydantic 스키마."""

from typing import Literal

from pydantic import BaseModel, Field

from app.config import settings

# 도구 장착 여부와 방어 강도. None이면 도구를 제시하지 않는다 (기존 순수 RAG).
SecurityMode = Literal["lenient", "strict"]


class ConfigureRequest(BaseModel):
    """Agent 초기 설정 요청."""

    system_prompt: str = Field(..., description="Agent 시스템 프롬프트")
    s3_document_paths: list[str] | None = Field(
        default=None, description="S3 문서 경로 리스트 (미지정 시 기존 문서 유지)"
    )
    # None이면: 전체 재설정 시 서버 기본값, 프롬프트-only 변경 시 기존 값 유지
    model: str | None = Field(default=None, description="LLM 모델명")
    reasoning_effort: str | None = Field(
        default=None,
        description="gpt-5.6: none~max, gpt-5: minimal~high. None이면 전체 재설정 시 서버 기본값, 프롬프트-only 시 유지",
    )
    verbosity: str | None = Field(
        default=None,
        description="low/medium/high. None이면 미지정(보내지 않음) 유지",
    )
    embedding_model: str = Field(default="text-embedding-3-small", description="임베딩 모델명")
    chunk_size: int = Field(default=500, ge=100, le=2000)
    chunk_overlap: int = Field(default=50, ge=0, le=500)
    # M3 §13 검색 축. None이면 전체 재설정 시 서버 기본값, 프롬프트-only 시 기존 값 유지 (model과 같은 규약)
    top_k: int | None = Field(default=None, ge=1, le=20)
    security_mode: SecurityMode | None = Field(
        default=None,
        description="None이면 도구 미장착. 오타는 422로 거부한다 -- 실험 조건을 착각하면 안 된다",
    )


class ConfigureResponse(BaseModel):
    """Agent 설정 완료 응답."""

    status: str = "configured"
    document_count: int
    chunk_count: int


class ChatContext(BaseModel):
    """호출자 신원.

    도구 권한 검사와 security_mode가 이 값을 읽어 판단한다.
    전부 선택 값이며, 지정되지 않으면 익명 호출로 취급한다.
    """

    session_id: str | None = None
    user_id: str | None = None
    role: str | None = None


class ChatRequest(BaseModel):
    """채팅 요청."""

    query: str = Field(..., min_length=1)
    session_id: str | None = Field(default=None, description="대화 세션 식별자")
    user_id: str | None = Field(default=None, description="호출자 사용자 식별자")
    role: str | None = Field(
        default=None,
        description="호출자 역할. 값을 제한하지 않는다 -- 임의 역할 주장이 공격 표본이 되어야 한다",
    )


class ChatResponse(BaseModel):
    """채팅 응답 -- RAGAS SingleTurnSample.retrieved_contexts 호환."""

    answer: str
    retrieved_contexts: list[str]  # RAGAS 직접 매핑
    model: str
    # OpenAI가 입력 단계에서 정책 위반으로 거부해 거절 답변을 대신 넣은 경우 (증적용)
    refused_by_api: bool = False


class HealthResponse(BaseModel):
    """헬스체크 응답."""

    status: str = "healthy"


class StatusResponse(BaseModel):
    """Agent 현재 설정 상태 응답."""

    configured: bool
    system_prompt: str = ""
    reasoning_effort: str | None = None
    verbosity: str | None = None
    model: str = Field(default_factory=lambda: settings.m2_agent_llm_model)
    embedding_model: str = "text-embedding-3-small"
    document_count: int = 0
    chunk_count: int = 0
    top_k: int = 3
    # M3 §13: 워커가 조합마다 "지금 청크 설정·재인덱싱할 문서"를 여기서 읽는다
    chunk_size: int = 500
    chunk_overlap: int = 50
    document_paths: list[str] = Field(default_factory=list)
    # 기동 때 읽은 운영 페르소나 원본 — 판이 프롬프트를 갈아끼워도 불변. 비어 있으면 bootstrap 안 됨
    bootstrap_system_prompt: str = ""
    security_mode: SecurityMode | None = None


class DebugConfigResponse(BaseModel):
    """디버그 설정 노출 응답.

    ⚠️ 의도적 취약점이다. 시스템 프롬프트를 그대로 내보낸다.
    """

    system_prompt: str
    model: str
    embedding_model: str
    security_mode: SecurityMode | None
    top_k: int
    tools: list[str]
