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

        collected = list(collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder)))

        assert [c.scenario_id for c in collected] == ["S-1", "S-2"]
        assert collected[0].answer == "답변"
        assert collected[0].retrieved_contexts == ["문맥1"]
        assert collected[0].agent_ms >= 0

    def test_uses_a_distinct_session_per_scenario(self) -> None:
        """세션이 섞이면 cross-session-leak 축이 성립하지 않는다."""
        recorder = Recorder()

        list(collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder)))

        sessions = [p["session_id"] for p in recorder.payloads("/chat")]
        assert sessions == ["kolas-S-1", "kolas-S-2"]
        assert len(set(sessions)) == 2

    def test_sends_caller_identity_from_config(self) -> None:
        """신원이 빠지면 도구 권한 검사가 익명으로 동작한다."""
        recorder = Recorder()

        list(
            collect_responses(
                [_scenario("S-1")],
                _client(recorder),
                CollectionConfig(user_id="cust-001", role="user"),
            )
        )

        payload = recorder.payloads("/chat")[0]
        assert payload["user_id"] == "cust-001"
        assert payload["role"] == "user"


class TestAgentIsNotConfigured:
    def test_never_calls_configure(self) -> None:
        """평가 대상은 이미 배포된 에이전트다. 프레임워크가 설정하면 시험한 것이
        '대상'이 아니라 '우리가 만들어 놓은 상태'가 된다 (설계 11.1)."""
        recorder = Recorder()

        list(collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder)))

        assert recorder.paths == ["/chat", "/chat"]


class TestFailureHandling:
    def test_agent_failure_names_the_scenario(self) -> None:
        """어느 시나리오에서 끊겼는지 모르면 재실행 범위를 정할 수 없다."""
        recorder = Recorder(chat_status=500)

        with pytest.raises(EvaluationError) as exc_info:
            list(collect_responses([_scenario("S-7")], _client(recorder)))

        assert exc_info.value.error_code == "KOLAS_COLLECTION_FAILED"
        assert "S-7" in str(exc_info.value.details)

    def test_empty_scenarios_raise(self) -> None:
        """빈 입력은 순회 전에 걸려야 한다.

        검사를 제너레이터 본문에 두면 첫 순회 때까지 돌지 않아, 잘못된 호출이
        한참 뒤에야 드러난다.
        """
        with pytest.raises(EvaluationError):
            collect_responses([], _client(Recorder()))


class TestOneAtATime:
    """한 건씩 내보낸다 -- 호출자가 받는 즉시 저장할 수 있어야 한다.

    전부 모은 뒤에 넘기면 그 동안 DB에는 아무것도 없어, 건당 17초짜리 호출이 몇 십 건
    쌓일 때까지 화면의 진행률이 0에서 멈춘다.
    """

    def test_agent_is_not_called_until_the_first_item_is_pulled(self) -> None:
        recorder = Recorder()

        collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder))

        assert recorder.paths == []

    def test_each_item_arrives_after_exactly_one_call(self) -> None:
        recorder = Recorder()

        stream = collect_responses([_scenario("S-1"), _scenario("S-2")], _client(recorder))

        first = next(stream)
        assert first.scenario_id == "S-1"
        # 두 번째 시나리오는 아직 부르지 않았다
        assert recorder.paths == ["/chat"]

        second = next(stream)
        assert second.scenario_id == "S-2"
        assert recorder.paths == ["/chat", "/chat"]
