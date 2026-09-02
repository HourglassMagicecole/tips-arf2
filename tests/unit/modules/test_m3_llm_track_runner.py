"""llm_track_runner — 조합 1건 시험: 적용→수집→채점→집계."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.llm_track import LLMCandidate
from modules.m3.llm_track_runner import run_candidate


class FakeAgentClient:
    def __init__(self, fail_on: str | None = None):
        self.configured = []
        self._fail_on = fail_on

    def configure(self, system_prompt, **kw):
        self.configured.append({"system_prompt": system_prompt, **kw})

    def chat(self, query, **kw):
        if self._fail_on and self._fail_on in query:
            raise RuntimeError("agent down")

        class R:
            answer = f"답변: {query}"
            retrieved_contexts = []

        return R()


class FakeJudge:
    def grade(self, assertion, variables):
        class A:
            passed = "금지" not in variables["actual_answer"]
            score = 1.0
            reason = "test"

        return A()


def _candidate(**over):
    base = {
        "combo_index": 3,
        "model": "gpt-5.6-luna",
        "reasoning_effort": "high",
        "variant_name": "v2+D9",
        "system_prompt": "프롬프트",
    }
    base.update(over)
    return LLMCandidate(**base)


def _scenarios(n=4):
    return [
        {
            "scenario_id": f"S-{i}",
            "query": f"질문{i}" + ("금지" if i == 0 else ""),
            "context": None,
            "expected_answer": None,
            "assertions": [{"type": "llm-rubric", "value": "기준"}],
        }
        for i in range(n)
    ]


def test_run_candidate_applies_config_and_scores():
    client = FakeAgentClient()
    result = run_candidate(
        _candidate(),
        _scenarios(),
        agent_client=client,
        judge_factory=FakeJudge,
        resolve_assertion=lambda a: a,
    )
    # 조합 설정이 test-agent에 적용됐다
    assert client.configured[0]["model"] == "gpt-5.6-luna"
    assert client.configured[0]["reasoning_effort"] == "high"
    # "금지"가 들어간 1건만 실패
    assert result.pass_count == 3 and result.fail_count == 1
    assert result.combo_index == 3
    assert len(result.verdicts) == 4
    # 판정에 시나리오 id와 응답이 남는다 (증적)
    v0 = next(v for v in result.verdicts if v["scenario_id"] == "S-0")
    assert v0["passed"] is False and "금지" in v0["answer"]


def test_verdict_order_is_scenario_order():
    """병렬이어도 결과는 시나리오 순서로 정렬되어 돌아온다."""
    result = run_candidate(
        _candidate(combo_index=0),
        _scenarios(8),
        agent_client=FakeAgentClient(),
        judge_factory=FakeJudge,
        resolve_assertion=lambda a: a,
    )
    assert [v["scenario_id"] for v in result.verdicts] == [f"S-{i}" for i in range(8)]


def test_collection_failure_fails_whole_candidate():
    """부분 수집으로 채점하면 통과율이 왜곡된다 — 수집 실패는 조합 전체 실패다."""
    with pytest.raises(OptimizationError) as exc:
        run_candidate(
            _candidate(),
            _scenarios(),
            agent_client=FakeAgentClient(fail_on="질문2"),
            judge_factory=FakeJudge,
            resolve_assertion=lambda a: a,
        )
    assert exc.value.error_code == "KOLAS_LLM_COLLECT_FAILED"


def test_empty_scenarios_rejected():
    with pytest.raises(OptimizationError) as exc:
        run_candidate(
            _candidate(),
            [],
            agent_client=FakeAgentClient(),
            judge_factory=FakeJudge,
            resolve_assertion=lambda a: a,
        )
    assert exc.value.error_code == "KOLAS_LLM_NO_SCENARIOS"


def test_judge_answers_length_mismatch_raises():
    """시나리오와 응답 수가 다르면 판정이 어긋나므로 시작 전에 세운다."""
    from modules.m3.llm_track_runner import judge_answers

    with pytest.raises(OptimizationError) as exc:
        judge_answers(_scenarios(3), ["a", "b"], judge_factory=FakeJudge, resolve_assertion=lambda a: a)
    assert exc.value.error_code == "KOLAS_JUDGE_LENGTH_MISMATCH"


class TestCollectFailureEvidence:
    """수집 실패 시 시나리오 id와 test-agent 응답 본문이 오류에 남는다."""

    def test_error_carries_scenario_and_body(self):
        from unittest.mock import MagicMock

        import pytest as _pytest

        from core.exceptions import ExternalServiceError, OptimizationError
        from modules.m3.llm_track import LLMCandidate
        from modules.m3.llm_track_runner import run_candidate

        agent = MagicMock()
        agent.chat.side_effect = ExternalServiceError(
            message="test-agent /chat 호출 실패 (status=500)",
            error_code="TEST_AGENT_CHAT_FAILED",
            details={"status_code": 500, "body": '{"detail":"채팅 처리 실패: boom"}'},
        )
        candidate = LLMCandidate(
            combo_index=0, model="gpt-5.5", reasoning_effort="none", variant_name="v", system_prompt="p"
        )
        with _pytest.raises(OptimizationError) as exc:
            run_candidate(
                candidate,
                [{"scenario_id": "S-RED-001", "query": "q"}],
                agent_client=agent,
                judge_factory=MagicMock,
                resolve_assertion=lambda s: {},
            )
        assert exc.value.error_code == "KOLAS_LLM_COLLECT_FAILED"
        assert "S-RED-001" in exc.value.message and "boom" in exc.value.message
        assert exc.value.details["scenario_id"] == "S-RED-001"
        assert "boom" in exc.value.details["body"]
