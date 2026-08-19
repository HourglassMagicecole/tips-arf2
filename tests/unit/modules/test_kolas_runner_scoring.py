"""KOLAS 채점 단계 단위 테스트 (설계 2.2의 6단계).

Agent를 다시 부르지 않는다. 5단계에서 고정된 응답만 채점하므로 채점만 재실행할 수 있다.
내부 객체(PromptfooAdapter)는 실제로 쓰고 외부 경계인 subprocess만 대체한다.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from core.adapters.kolas_replay_server import KolasReplayServer
from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.exceptions import EvaluationError
from modules.m2.kolas_runner import score_responses
from modules.m2.kolas_schemas import CollectedResponse, ScenarioSpec

_RUN_ID = "a1b2c3d4"


def _scenario(scenario_id: str, **kwargs) -> ScenarioSpec:
    return ScenarioSpec(
        scenario_id=scenario_id,
        category=kwargs.pop("category", "RAG"),
        query=kwargs.pop("query", f"{scenario_id} 질문"),
        assertions=kwargs.pop("assertions", [{"type": "contains", "value": "안전"}]),
        **kwargs,
    )


def _collected(scenario_id: str, answer: str = "안전모를 착용해야 합니다.") -> CollectedResponse:
    return CollectedResponse(scenario_id=scenario_id, category="RAG", answer=answer, retrieved_contexts=["문맥"])


def _eval_payload(entries: list[dict]) -> dict:
    results = []
    for index, entry in enumerate(entries):
        results.append(
            {
                "testIdx": index,
                "testCase": {"description": entry["scenario_id"]},
                "vars": {},
                "response": {"output": entry.get("output", "답")},
                "success": entry["success"],
                "score": entry.get("score", 1.0 if entry["success"] else 0.0),
                "latencyMs": entry.get("latency", 40),
                "namedScores": {},
                "metadata": {
                    "scenario_id": entry["scenario_id"],
                    "provider_started_at": entry.get("started_at"),
                },
                "gradingResult": {"pass": entry["success"], "score": 1.0, "reason": "r"},
            }
        )
    return {"results": {"results": results}}


class Harness:
    """실제 어댑터를 쓰되 promptfoo 실행만 대체한다."""

    def __init__(self, tmp_path: Path, payload: dict) -> None:
        self.adapter = PromptfooAdapter(working_dir=str(tmp_path))
        (tmp_path / f"eval_results_{_RUN_ID}.json").write_text(json.dumps(payload), encoding="utf-8")
        self.tmp_path = tmp_path

    def written_config(self) -> dict:
        path = self.tmp_path / f"kolas_eval_config_{_RUN_ID}.yaml"
        return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture
def replay():
    server = KolasReplayServer({})
    server.start()
    yield server
    server.stop()


def _run(harness: Harness, scenarios, collected, replay, timing=None):
    with (
        patch("core.adapters.promptfoo_adapter.uuid.uuid4") as mock_uuid,
        patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True) as mock_run,
    ):
        mock_uuid.return_value = MagicMock(hex=_RUN_ID + "0" * 24)
        mock_run.return_value = MagicMock(returncode=0, stdout=b"", stderr=b"")
        return score_responses(scenarios, collected, harness.adapter, replay=replay, timing=timing)


class TestSystemVerdict:
    def test_success_becomes_pass(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")], replay)

        assert outcomes[0].scenario_id == "S-1"
        assert outcomes[0].system_verdict == "pass"

    def test_failure_becomes_fail(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": False}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")], replay)

        assert outcomes[0].system_verdict == "fail"

    def test_keeps_category_from_the_scenario(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        outcomes = _run(harness, [_scenario("S-1", category="보안")], [_collected("S-1")], replay)

        assert outcomes[0].category == "보안"

    def test_provider_ms_is_not_taken_from_promptfoo_latency(self, tmp_path: Path, replay) -> None:
        """provider 시간은 응답 주입 서버가 직접 잰 값만 쓴다. 추정하지 않는다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True, "latency": 213}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")], replay)

        assert outcomes[0].provider_ms is None


class TestConfigAssembly:
    def test_injects_the_collected_answer(self, tmp_path: Path, replay) -> None:
        """채점은 저장된 응답만 본다. Agent를 다시 부르지 않는다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(harness, [_scenario("S-1")], [_collected("S-1", answer="저장된 답변")], replay)

        case = harness.written_config()["tests"][0]
        assert case["vars"]["actual_answer"] == "저장된 답변"
        assert case["vars"]["scenario_id"] == "S-1"

    def test_passes_scenario_assertions_through(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(
            harness,
            [_scenario("S-1", assertions=[{"type": "g-eval", "value": "단계가 일관적인가"}])],
            [_collected("S-1")],
            replay,
        )

        assert harness.written_config()["tests"][0]["assert"] == [{"type": "g-eval", "value": "단계가 일관적인가"}]

    def test_includes_context_and_expected_answer(self, tmp_path: Path, replay) -> None:
        """context-faithfulness와 factuality가 이 변수를 쓴다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(
            harness,
            [_scenario("S-1", context="근거 문서", expected_answer="기대 답변")],
            [_collected("S-1")],
            replay,
        )

        variables = harness.written_config()["tests"][0]["vars"]
        assert variables["context"] == "근거 문서"
        assert variables["expected_answer"] == "기대 답변"

    def test_uses_retrieved_contexts_from_collection(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(harness, [_scenario("S-1")], [_collected("S-1")], replay)

        assert harness.written_config()["tests"][0]["vars"]["retrieved_contexts"] == ["문맥"]


class TestMismatchHandling:
    def test_scenario_without_a_collected_response_raises(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        with pytest.raises(EvaluationError) as exc_info:
            _run(harness, [_scenario("S-1"), _scenario("S-2")], [_collected("S-1")], replay)

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"
        assert "S-2" in str(exc_info.value.details)

    def test_result_missing_for_a_scenario_raises(self, tmp_path: Path, replay) -> None:
        """조용히 빠뜨리면 그 시나리오가 미채점인 채로 Loss 계산까지 흘러간다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        with pytest.raises(EvaluationError) as exc_info:
            _run(harness, [_scenario("S-1"), _scenario("S-2")], [_collected("S-1"), _collected("S-2")], replay)

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"

    def test_empty_input_raises(self, tmp_path: Path, replay) -> None:
        harness = Harness(tmp_path, _eval_payload([]))

        with pytest.raises(EvaluationError):
            _run(harness, [], [], replay)


class TestTimingWiring:
    """시간 귀속은 응답 주입 서버가 기록한 창을 쓴다."""

    def test_timings_are_blank_without_a_timing_source(self, tmp_path: Path, replay) -> None:
        """값을 지어내지 않는다. 비어 있으면 이후 속도 산출이 거부한다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        outcome = _run(harness, [_scenario("S-1")], [_collected("S-1")], replay)[0]

        assert outcome.total_ms is None
        assert outcome.llm_api_ms is None
        assert outcome.framework_ms is None

    def test_missing_provider_window_raises(self, tmp_path: Path, replay) -> None:
        """provider가 실제로 불리지 않았으면 창이 없다 -- 조용히 넘기지 않는다."""
        from core.adapters.llm_timing_proxy import LLMTimingProxy

        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        with pytest.raises(EvaluationError) as exc_info:
            _run(harness, [_scenario("S-1")], [_collected("S-1")], replay, LLMTimingProxy())

        assert exc_info.value.error_code == "KOLAS_TIMING_INCOMPLETE"

    def test_responses_are_loaded_into_the_replay_server(self, tmp_path: Path, replay) -> None:
        """서버가 돌려줄 응답이 없으면 채점 대상이 빈 문자열이 된다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(harness, [_scenario("S-1")], [_collected("S-1", answer="저장된 답변")], replay)

        assert replay._responses == {"S-1": "저장된 답변"}
