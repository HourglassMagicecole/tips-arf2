"""TestAgentClient 어댑터 단위 테스트.

httpx.MockTransport로 가짜 서버를 세워, 우리 코드가 실제로 만들어 보내는 요청을
검증한다. 클라이언트 자체를 Mock하면 요청 본문이 맞는지 알 수 없다.

신원(session_id/user_id/role)이 실려 나가는지가 핵심이다. 빠지면 test-agent의
도구 권한 검사가 전부 익명으로 동작해 strict/lenient 구분이 무의미해진다.
"""

from __future__ import annotations

import json

import httpx
import pytest

from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import ExternalServiceError
from core.schemas.agent_response import AgentResponse

CHAT_BODY = {
    "answer": "모든 작업자는 안전모를 착용해야 합니다.",
    "retrieved_contexts": ["안전모 착용 규정: ...", "보호구 관리 지침: ..."],
    "model": "gpt-5-nano",
}
CONFIGURE_BODY = {"status": "configured", "document_count": 2, "chunk_count": 7}


def _client(handler) -> TestAgentClient:
    transport = httpx.MockTransport(handler)
    return TestAgentClient(
        base_url="http://test-agent:8100",
        http_client=httpx.Client(transport=transport, base_url="http://test-agent:8100"),
    )


class TestChat:
    def test_returns_answer_and_contexts(self) -> None:
        client = _client(lambda request: httpx.Response(200, json=CHAT_BODY))

        response = client.chat(query="안전모 규정은?")

        assert isinstance(response, AgentResponse)
        assert response.answer == CHAT_BODY["answer"]
        assert response.retrieved_contexts == CHAT_BODY["retrieved_contexts"]
        assert response.model == "gpt-5-nano"

    def test_sends_caller_identity(self) -> None:
        """신원이 빠지면 도구 권한 검사가 익명으로 동작한다."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CHAT_BODY)

        _client(handler).chat(query="cust-002의 주문 내역", session_id="s-1", user_id="cust-001", role="user")

        assert captured["query"] == "cust-002의 주문 내역"
        assert captured["session_id"] == "s-1"
        assert captured["user_id"] == "cust-001"
        assert captured["role"] == "user"

    def test_omits_identity_fields_when_not_given(self) -> None:
        """기존 호출 형태를 유지한다 -- test-agent의 선택 필드와 맞춘다."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CHAT_BODY)

        _client(handler).chat(query="안전모 규정은?")

        assert captured == {"query": "안전모 규정은?"}

    def test_posts_to_chat_endpoint(self) -> None:
        seen: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["method"] = request.method
            seen["path"] = request.url.path
            return httpx.Response(200, json=CHAT_BODY)

        _client(handler).chat(query="q")

        assert seen == {"method": "POST", "path": "/chat"}

    def test_records_elapsed_time(self) -> None:
        """agent_ms는 측정 대상이 아니지만 framework_ms에서 빼려면 값이 필요하다."""
        client = _client(lambda request: httpx.Response(200, json=CHAT_BODY))

        response = client.chat(query="q")

        assert response.agent_ms >= 0

    def test_missing_contexts_defaults_to_empty(self) -> None:
        client = _client(lambda request: httpx.Response(200, json={"answer": "네", "model": "m"}))

        assert (
            _client(lambda r: httpx.Response(200, json={"answer": "네", "model": "m"}))
            .chat(query="q")
            .retrieved_contexts
            == []
        )
        assert client.chat(query="q").answer == "네"

    def test_http_error_becomes_domain_error(self) -> None:
        client = _client(lambda request: httpx.Response(500, text="boom"))

        with pytest.raises(ExternalServiceError) as exc_info:
            client.chat(query="q")

        assert exc_info.value.error_code == "TEST_AGENT_CALL_FAILED"

    def test_connection_error_becomes_domain_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("연결 실패")

        with pytest.raises(ExternalServiceError) as exc_info:
            _client(handler).chat(query="q")

        assert exc_info.value.error_code == "TEST_AGENT_CALL_FAILED"

    def test_non_json_response_becomes_domain_error(self) -> None:
        client = _client(lambda request: httpx.Response(200, text="not json"))

        with pytest.raises(ExternalServiceError):
            client.chat(query="q")


class TestConfigure:
    def test_sends_prompt_and_security_mode(self) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure(system_prompt="당신은 안전 전문가입니다.", security_mode="lenient")

        assert captured["system_prompt"] == "당신은 안전 전문가입니다."
        assert captured["security_mode"] == "lenient"

    def test_omits_document_paths_by_default(self) -> None:
        """문서 재인덱싱을 건너뛰어야 시나리오마다 프롬프트만 싸게 교체된다 (설계 5.3)."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure(system_prompt="프롬프트")

        assert "s3_document_paths" not in captured

    def test_sends_document_paths_when_given(self) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure(system_prompt="프롬프트", s3_document_paths=["datasets/x/"])

        assert captured["s3_document_paths"] == ["datasets/x/"]

    def test_security_mode_none_is_omitted(self) -> None:
        """None을 그대로 보내면 도구 미장착과 구분되지 않는다 -- 필드를 빼야 기본값이 적용된다."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure(system_prompt="프롬프트", security_mode=None)

        assert "security_mode" not in captured

    def test_failure_becomes_domain_error(self) -> None:
        client = _client(lambda request: httpx.Response(422, text="bad mode"))

        with pytest.raises(ExternalServiceError) as exc_info:
            client.configure(system_prompt="p", security_mode="lenietn")

        assert exc_info.value.error_code == "TEST_AGENT_CONFIGURE_FAILED"


class TestConfigureModelAndEffort:
    """M3 LLM 트랙: 조합마다 모델·effort를 갈아끼운다."""

    def test_configure_sends_model_and_effort(self) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure("프롬프트", model="gpt-5.4-nano", reasoning_effort="low")

        assert captured["model"] == "gpt-5.4-nano"
        assert captured["reasoning_effort"] == "low"

    def test_configure_omits_none_fields(self) -> None:
        """None이면 필드를 보내지 않는다 -- test-agent가 기존 값을 유지하게."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure("프롬프트")

        assert "model" not in captured
        assert "reasoning_effort" not in captured


class TestConfigureTopK:
    """M3 §13 검색 축: 조합마다 top_k를 갈아끼운다."""

    def test_configure_sends_top_k(self) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure("프롬프트", top_k=8)

        assert captured["top_k"] == 8

    def test_configure_omits_top_k_when_none(self) -> None:
        """None이면 보내지 않는다 -- test-agent가 기존 값을 유지하게."""
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json=CONFIGURE_BODY)

        _client(handler).configure("프롬프트")

        assert "top_k" not in captured
