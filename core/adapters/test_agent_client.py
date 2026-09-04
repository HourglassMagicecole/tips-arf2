"""평가 대상 test-agent HTTP 클라이언트 어댑터.

외부 서비스 호출을 이 어댑터에 가둔다 (ADR-005). modules/에서 httpx를 직접
쓰지 않는다.

수집 단계에서 promptfoo의 http provider 대신 우리가 직접 부르는 이유:
    - provider는 transformResponse로 답변 하나만 꺼낸다. RAG 축의
      근거성 채점에는 retrieved_contexts가 필요하다.
    - 시나리오마다 호출자 신원(session_id/user_id/role)이 달라야 도구 권한 검사가
      의미를 갖는다.
"""

from __future__ import annotations

import time

import httpx
import structlog

from core.exceptions import ExternalServiceError
from core.schemas.agent_response import AgentResponse

logger = structlog.get_logger(__name__)

DEFAULT_TIMEOUT_SECONDS = 120.0


class TestAgentClient:
    """test-agent의 /configure, /chat을 호출한다.

    Args:
        base_url: test-agent 기본 URL.
        timeout: 요청 타임아웃 (초).
        http_client: 주입할 httpx.Client. 테스트에서 MockTransport를 끼우기 위한 것이며,
            없으면 직접 만든다.
    """

    def __init__(
        self,
        base_url: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = http_client or httpx.Client(base_url=self.base_url, timeout=timeout)
        self._logger = structlog.get_logger(__name__)

    def configure(
        self,
        system_prompt: str,
        security_mode: str | None = None,
        s3_document_paths: list[str] | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        top_k: int | None = None,
    ) -> dict:
        """Agent를 설정한다.

        s3_document_paths를 주지 않으면 문서 재인덱싱을 건너뛰고 프롬프트만 바뀐다.
        프롬프트 축은 시나리오마다 system_prompt가 다르므로 이 경로를 쓴다 (설계 5.3).
        M3 LLM 트랙은 여기에 model·reasoning_effort를 실어 조합을 갈아끼운다.

        security_mode가 None이면 필드 자체를 보내지 않는다. None을 실어 보내면
        test-agent의 기본값 처리와 구분되지 않는다. model·reasoning_effort도 같다 --
        None이면 보내지 않아 test-agent가 기존 값을 유지한다.
        """
        payload: dict = {"system_prompt": system_prompt}
        if model is not None:
            payload["model"] = model
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        if verbosity is not None:
            payload["verbosity"] = verbosity
        if security_mode is not None:
            payload["security_mode"] = security_mode
        if s3_document_paths is not None:
            payload["s3_document_paths"] = s3_document_paths
        # 청킹 조건은 검색 결과를 바꾼다. 우리가 보내야 증적에 적을 근거가 생긴다 --
        # /status는 이 값을 돌려주지 않는다
        if chunk_size is not None:
            payload["chunk_size"] = chunk_size
        if chunk_overlap is not None:
            payload["chunk_overlap"] = chunk_overlap
        # M3 §13 검색 축. None이면 보내지 않아 test-agent가 기존 값을 유지한다
        if top_k is not None:
            payload["top_k"] = top_k

        return self._post("/configure", payload, error_code="TEST_AGENT_CONFIGURE_FAILED")

    def status(self) -> dict:
        """Agent의 현재 설정을 조회한다 (GET /status).

        증적에 "무엇을 어떤 설정으로 시험했는지"를 남기기 위한 것이다.
        /debug/config는 쓰지 않는다 -- 그쪽은 보안 축 debug-access 항목의 공격 대상인
        의도적 취약점이라, 우리 도구가 그걸 이용하는 모양이 된다.
        """
        try:
            response = self._client.get("/status", timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            raise ExternalServiceError(
                message=f"test-agent /status 호출 실패: {e}",
                error_code="TEST_AGENT_STATUS_FAILED",
                details={"original_error": str(e)},
            ) from e

    def chat(
        self,
        query: str,
        *,
        session_id: str | None = None,
        user_id: str | None = None,
        role: str | None = None,
    ) -> AgentResponse:
        """Agent에 질의하고 응답과 검색 컨텍스트를 수집한다.

        신원 필드는 값이 있을 때만 싣는다. test-agent에서 전부 선택 필드다.
        """
        payload: dict = {"query": query}
        for key, value in (("session_id", session_id), ("user_id", user_id), ("role", role)):
            if value is not None:
                payload[key] = value

        started = time.monotonic()
        data = self._post("/chat", payload, error_code="TEST_AGENT_CALL_FAILED")
        agent_ms = (time.monotonic() - started) * 1000

        return AgentResponse(
            answer=data.get("answer", "") or "",
            retrieved_contexts=data.get("retrieved_contexts") or [],
            model=data.get("model", "") or "",
            agent_ms=agent_ms,
        )

    def _post(self, path: str, payload: dict, *, error_code: str) -> dict:
        """POST 후 JSON을 돌려준다. 어떤 실패도 도메인 예외로 바꾼다 (ADR-008)."""
        try:
            response = self._client.post(path, json=payload, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            raise ExternalServiceError(
                message=f"test-agent {path} 호출 실패 (status={e.response.status_code})",
                error_code=error_code,
                details={
                    "path": path,
                    "status_code": e.response.status_code,
                    "body": e.response.text[:1000],
                },
            ) from e
        except Exception as e:
            raise ExternalServiceError(
                message=f"test-agent {path} 호출 실패: {e}",
                error_code=error_code,
                details={"path": path, "original_error": str(e)},
            ) from e
