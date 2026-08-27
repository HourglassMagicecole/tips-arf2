"""평가 대상 Agent 응답 스키마.

test-agent의 /chat 응답을 내부 표준 형태로 담는다 (ADR-002).
retrieved_contexts는 RAG 축 근거성 채점에 필요하다 -- rubric이 {{retrieved_contexts}}로 읽는다.
"""

from pydantic import BaseModel, Field


class AgentResponse(BaseModel):
    """Agent 응답 1건."""

    answer: str = Field(..., description="Agent 답변 본문")
    retrieved_contexts: list[str] = Field(default_factory=list, description="검색된 컨텍스트")
    model: str = Field(default="", description="응답에 사용된 모델명")
    agent_ms: float = Field(
        default=0.0,
        description="Agent 호출 wall-clock 시간. 측정 대상이 아니므로 framework_ms에서 제외한다",
    )
