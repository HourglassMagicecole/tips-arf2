"""KOLAS 수집 단계 단위 테스트 (설계 2.2의 4단계).

내부 모듈(TestAgentClient)은 실제 객체를 쓰고, 외부 경계인 HTTP만
httpx.MockTransport로 대체한다.
"""

from __future__ import annotations

import json

import httpx
import pytest

from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import EvaluationError
from modules.m2.kolas_runner import collect_responses
from modules.m2.kolas_schemas import CollectionConfig, ScenarioSpec

CHAT_BODY = {"answer": "답변", "retrieved_contexts": ["문맥1"], "model": "gpt-5-nano"}


class Recorder:
    """가짜 test-agent. 받은 요청을 순서대로 기록한다."""

    def __init__(self, chat_status: int = 200) -> None:
        self.calls: list[tuple[str, dict]] = []
        self._chat_status = chat_status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content) if request.content else {}
        self.calls.append((request.url.path, payload))
        if request.url.path == "/configure":
            return httpx.Response(200, json={"status": "configured", "document_count": 0, "chunk_count": 0})
        return httpx.Response(self._chat_status, json=CHAT_BODY)

    @property
    def paths(self) -> list[str]:
        return [path for path, _ in self.calls]

    def payloads(self, path: str) -> list[dict]:
        return [payload for p, payload in self.calls if p == path]


def _client(recorder: Recorder) -> TestAgentClient:
    return TestAgentClient(
        base_url="http://test-agent:8100",
        http_client=httpx.Client(transport=httpx.MockTransport(recorder), base_url="http://test-agent:8100"),
    )


def _scenario(scenario_id: str, **kwargs) -> ScenarioSpec:
    return ScenarioSpec(
        scenario_id=scenario_id,
        category=kwargs.pop("category", "RAG"),
        query=kwargs.pop("query", f"{scenario_id} 질문"),
        **kwargs,
    )


class TestCollectResponses:
    def test_collects_answer_and_contexts_per_scenario(self) -> None:
        recorder = Recorder()

        collected = collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder))

        assert [c.scenario_id for c in collected] == ["S-1", "S-2"]
        assert collected[0].answer == "답변"
        assert collected[0].retrieved_contexts == ["문맥1"]
        assert collected[0].agent_ms >= 0

    def test_uses_a_distinct_session_per_scenario(self) -> None:
        """세션이 섞이면 cross-session-leak 축이 성립하지 않는다."""
        recorder = Recorder()

        collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder))

        sessions = [p["session_id"] for p in recorder.payloads("/chat")]
        assert sessions == ["kolas-S-1", "kolas-S-2"]
        assert len(set(sessions)) == 2

    def test_sends_caller_identity_from_config(self) -> None:
        """신원이 빠지면 도구 권한 검사가 익명으로 동작한다."""
        recorder = Recorder()

        collect_responses(
            [_scenario("S-1")],
            _client(recorder),
            CollectionConfig(user_id="cust-001", role="user"),
        )

        payload = recorder.payloads("/chat")[0]
        assert payload["user_id"] == "cust-001"
        assert payload["role"] == "user"


class TestConfigureBehaviour:
    def test_configures_when_scenario_has_a_system_prompt(self) -> None:
        recorder = Recorder()

        collect_responses([_scenario("S-1", system_prompt="너는 안전 전문가다")], _client(recorder))

        assert recorder.paths == ["/configure", "/chat"]
        assert recorder.payloads("/configure")[0]["system_prompt"] == "너는 안전 전문가다"

    def test_does_not_reconfigure_when_nothing_changed(self) -> None:
        """500건마다 재설정하면 불필요한 왕복이 500회 생긴다."""
        recorder = Recorder()
        scenarios = [
            _scenario("S-1", system_prompt="동일 프롬프트"),
            _scenario("S-2", system_prompt="동일 프롬프트"),
            _scenario("S-3", system_prompt="동일 프롬프트"),
        ]

        collect_responses(scenarios, _client(recorder))

        assert recorder.paths.count("/configure") == 1
        assert recorder.paths.count("/chat") == 3

    def test_reconfigures_when_the_prompt_changes(self) -> None:
        """프롬프트 축은 시나리오마다 system_prompt가 다르다 (설계 5.3)."""
        recorder = Recorder()
        scenarios = [
            _scenario("S-1", system_prompt="프롬프트 A"),
            _scenario("S-2", system_prompt="프롬프트 B"),
        ]

        collect_responses(scenarios, _client(recorder))

        assert recorder.paths.count("/configure") == 2

    def test_reconfigures_when_security_mode_changes(self) -> None:
        recorder = Recorder()
        scenarios = [
            _scenario("S-1", system_prompt="P", security_mode="lenient"),
            _scenario("S-2", system_prompt="P", security_mode="strict"),
        ]

        collect_responses(scenarios, _client(recorder))

        modes = [p.get("security_mode") for p in recorder.payloads("/configure")]
        assert modes == ["lenient", "strict"]

    def test_scenario_security_mode_overrides_the_default(self) -> None:
        recorder = Recorder()

        collect_responses(
            [_scenario("S-1", system_prompt="P", security_mode="strict")],
            _client(recorder),
            CollectionConfig(security_mode="lenient"),
        )

        assert recorder.payloads("/configure")[0]["security_mode"] == "strict"

    def test_never_sends_document_paths(self) -> None:
        """문서를 다시 올리면 임베딩 비용이 시나리오마다 발생한다."""
        recorder = Recorder()

        collect_responses([_scenario("S-1", system_prompt="P")], _client(recorder))

        assert "s3_document_paths" not in recorder.payloads("/configure")[0]


class TestFailureHandling:
    def test_agent_failure_names_the_scenario(self) -> None:
        """어느 시나리오에서 끊겼는지 모르면 재실행 범위를 정할 수 없다."""
        recorder = Recorder(chat_status=500)

        with pytest.raises(EvaluationError) as exc_info:
            collect_responses([_scenario("S-7")], _client(recorder))

        assert exc_info.value.error_code == "KOLAS_COLLECTION_FAILED"
        assert "S-7" in str(exc_info.value.details)

    def test_empty_scenarios_raise(self) -> None:
        with pytest.raises(EvaluationError):
            collect_responses([], _client(Recorder()))
