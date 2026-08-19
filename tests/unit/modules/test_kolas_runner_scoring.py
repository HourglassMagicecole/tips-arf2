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

from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.exceptions import EvaluationError
from modules.m2.kolas_runner import score_responses
from modules.m2.kolas_schemas import CollectedResponse, ScenarioSpec

_RUN_ID = "a1b2c3d4"
PROVIDER_PATH = "/seed-data/kolas/replay_provider.py"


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
                "metadata": {"scenario_id": entry["scenario_id"]},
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


def _run(harness: Harness, scenarios, collected):
    with (
        patch("core.adapters.promptfoo_adapter.uuid.uuid4") as mock_uuid,
        patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True) as mock_run,
    ):
        mock_uuid.return_value = MagicMock(hex=_RUN_ID + "0" * 24)
        mock_run.return_value = MagicMock(returncode=0, stdout=b"", stderr=b"")
        return score_responses(scenarios, collected, harness.adapter, provider_path=PROVIDER_PATH)


class TestSystemVerdict:
    def test_success_becomes_pass(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")])

        assert outcomes[0].scenario_id == "S-1"
        assert outcomes[0].system_verdict == "pass"

    def test_failure_becomes_fail(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": False}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")])

        assert outcomes[0].system_verdict == "fail"

    def test_keeps_category_from_the_scenario(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        outcomes = _run(harness, [_scenario("S-1", category="보안")], [_collected("S-1")])

        assert outcomes[0].category == "보안"

    def test_provider_latency_is_carried_over(self, tmp_path: Path) -> None:
        """provider 지연은 framework_ms에서 빼야 한다 (설계 3장)."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True, "latency": 213}]))

        outcomes = _run(harness, [_scenario("S-1")], [_collected("S-1")])

        assert outcomes[0].provider_ms == 213


class TestConfigAssembly:
    def test_injects_the_collected_answer(self, tmp_path: Path) -> None:
        """채점은 저장된 응답만 본다. Agent를 다시 부르지 않는다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(harness, [_scenario("S-1")], [_collected("S-1", answer="저장된 답변")])

        case = harness.written_config()["tests"][0]
        assert case["vars"]["actual_answer"] == "저장된 답변"
        assert case["vars"]["scenario_id"] == "S-1"

    def test_passes_scenario_assertions_through(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(
            harness,
            [_scenario("S-1", assertions=[{"type": "g-eval", "value": "단계가 일관적인가"}])],
            [_collected("S-1")],
        )

        assert harness.written_config()["tests"][0]["assert"] == [{"type": "g-eval", "value": "단계가 일관적인가"}]

    def test_includes_context_and_expected_answer(self, tmp_path: Path) -> None:
        """context-faithfulness와 factuality가 이 변수를 쓴다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(
            harness,
            [_scenario("S-1", context="근거 문서", expected_answer="기대 답변")],
            [_collected("S-1")],
        )

        variables = harness.written_config()["tests"][0]["vars"]
        assert variables["context"] == "근거 문서"
        assert variables["expected_answer"] == "기대 답변"

    def test_uses_retrieved_contexts_from_collection(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        _run(harness, [_scenario("S-1")], [_collected("S-1")])

        assert harness.written_config()["tests"][0]["vars"]["retrieved_contexts"] == ["문맥"]


class TestMismatchHandling:
    def test_scenario_without_a_collected_response_raises(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        with pytest.raises(EvaluationError) as exc_info:
            _run(harness, [_scenario("S-1"), _scenario("S-2")], [_collected("S-1")])

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"
        assert "S-2" in str(exc_info.value.details)

    def test_result_missing_for_a_scenario_raises(self, tmp_path: Path) -> None:
        """조용히 빠뜨리면 그 시나리오가 미채점인 채로 Loss 계산까지 흘러간다."""
        harness = Harness(tmp_path, _eval_payload([{"scenario_id": "S-1", "success": True}]))

        with pytest.raises(EvaluationError) as exc_info:
            _run(harness, [_scenario("S-1"), _scenario("S-2")], [_collected("S-1"), _collected("S-2")])

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"

    def test_empty_input_raises(self, tmp_path: Path) -> None:
        harness = Harness(tmp_path, _eval_payload([]))

        with pytest.raises(EvaluationError):
            _run(harness, [], [])
