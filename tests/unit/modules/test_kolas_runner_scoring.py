"""score_responses / ScoringRun 단위 테스트.

채점기는 대역이다. 여기서 보는 것은 러너가 시나리오와 응답을 어떻게 짝짓고, 판정을
어떻게 합치고, 시간을 어떻게 창으로 나누는지다. 시간 검사는 실제 sleep을 쓰되 경계를
넉넉히 둔다.
"""

from __future__ import annotations

import time

import pytest
from structlog.testing import capture_logs

from core.exceptions import EvaluationError
from core.schemas.evaluation_result import AssertionResult
from modules.m2.kolas_rubrics import ANSWER_KEY_RUBRIC
from modules.m2.kolas_runner import framework_segments, grading_variables, score_responses
from modules.m2.kolas_schemas import CollectedResponse, ScenarioSpec


class _FakeJudge:
    """기준 타입별로 정해진 판정을 돌려주고, 호출마다 정해진 시간을 쓴 척한다."""

    def __init__(self, verdicts: dict[str, bool] | None = None, llm_seconds: float = 0.0) -> None:
        self.verdicts = verdicts or {}
        self.llm_seconds = llm_seconds
        self.intervals: list[tuple[float, float]] = []
        self.scenario_id: str | None = None
        self.measurement_id: str | None = None
        self.seen: list[tuple[str, dict, dict]] = []

    def grade(self, assertion: dict, variables: dict) -> AssertionResult:
        self.seen.append((self.scenario_id, assertion, variables))
        started = time.time()
        if self.llm_seconds:
            time.sleep(self.llm_seconds)
        self.intervals.append((started, time.time()))
        # 기준 타입이 llm-rubric 하나뿐이라 문장(value)으로 판정을 가른다
        passed = self.verdicts.get(assertion.get("value"), True)
        return AssertionResult(type=assertion["type"], passed=passed, score=1.0 if passed else 0.0, reason="r")


def _scenario(scenario_id: str, **kwargs) -> ScenarioSpec:
    return ScenarioSpec(
        scenario_id=scenario_id,
        category=kwargs.pop("category", "RAG"),
        query=kwargs.pop("query", f"{scenario_id} 질문"),
        assertions=kwargs.pop("assertions", [{"type": "llm-rubric", "value": "기준"}]),
        **kwargs,
    )


def _collected(scenario_id: str, answer: str = "안전모를 착용해야 합니다.", contexts=("문맥",)) -> CollectedResponse:
    return CollectedResponse(scenario_id=scenario_id, category="RAG", answer=answer, retrieved_contexts=list(contexts))


def _drive(scenarios, collected, judge=None, between=None):
    """서비스가 도는 루프를 흉내 낸다: judge_one → (저장) → close_window. between이 저장 자리다."""
    run = score_responses(scenarios, collected, judge or _FakeJudge())
    run.begin()
    outcomes = []
    for seq, (scenario, response) in enumerate(run.pairs, start=1):
        judged = run.judge_one(scenario, response, seq=seq)
        if between:
            between(judged)
        outcomes.append(run.close_window(judged, ended_at=time.time()))
    run.finish()
    return outcomes, run


def _run(scenarios, collected, judge=None):
    return _drive(scenarios, collected, judge)[0]


class _RefusingJudge(_FakeJudge):
    """정해진 시나리오에서 채점기 거부(cyber_policy)를 흉내 낸다."""

    def __init__(self, refuse: set[str]) -> None:
        super().__init__()
        self.refuse = refuse

    def grade(self, assertion: dict, variables: dict) -> AssertionResult:
        if self.scenario_id in self.refuse:
            raise EvaluationError(message="cyber_policy 거부", error_code="KOLAS_JUDGE_REFUSED")
        return super().grade(assertion, variables)


class TestJudgeRefusal:
    """채점기가 한 건을 거부해도 나머지는 판정되고, 거부 건은 판정 없이 흔적만 남는다."""

    def test_refused_scenario_has_no_verdict_and_the_rest_continue(self) -> None:
        scenarios = [_scenario("S-1"), _scenario("S-2"), _scenario("S-3")]
        collected = [_collected(s.scenario_id) for s in scenarios]

        outcomes = _run(scenarios, collected, _RefusingJudge({"S-2"}))

        assert [o.system_verdict for o in outcomes] == ["pass", None, "pass"]
        assert outcomes[1].refused is not None and "cyber_policy" in outcomes[1].refused
        assert outcomes[0].refused is None
        # 거부 건도 창은 닫힌다 -- 실행 시간 검산(Σ건별+머리+꼬리)에서 빠지지 않는다
        assert outcomes[1].total_ms is not None and outcomes[1].framework_ms is not None


class TestSystemVerdict:
    def test_all_assertions_pass_becomes_pass(self) -> None:
        outcomes = _run(
            [_scenario("S-1", assertions=[{"type": "llm-rubric", "value": "a"}, {"type": "llm-rubric", "value": "b"}])],
            [_collected("S-1")],
        )

        assert outcomes[0].system_verdict == "pass"

    def test_one_failing_assertion_becomes_fail(self) -> None:
        outcomes = _run(
            [_scenario("S-1", assertions=[{"type": "llm-rubric", "value": "a"}, {"type": "llm-rubric", "value": "b"}])],
            [_collected("S-1")],
            _FakeJudge({"b": False}),
        )

        assert outcomes[0].system_verdict == "fail"

    def test_keeps_category_from_the_scenario(self) -> None:
        outcomes = _run([_scenario("S-1", category="보안")], [_collected("S-1")])

        assert outcomes[0].category == "보안"

    def test_outcome_keeps_each_assertion_verdict_and_reason(self) -> None:
        """심사관이 '왜 이 건이 실패인가'를 되짚으려면 기준별 판정과 사유가 남아야 한다."""
        outcomes = _run(
            [_scenario("S-1", assertions=[{"type": "llm-rubric", "value": "a"}, {"type": "llm-rubric", "value": "b"}])],
            [_collected("S-1")],
            _FakeJudge({"a": False}),
        )

        assert outcomes[0].assertions == [
            {"type": "llm-rubric", "passed": False, "score": 0.0, "reason": "r"},
            {"type": "llm-rubric", "passed": True, "score": 1.0, "reason": "r"},
        ]


class TestGradingVariables:
    def test_injects_the_collected_answer_and_query(self) -> None:
        variables = grading_variables(_scenario("S-1", query="질문"), _collected("S-1", answer="저장된 답변"))

        assert variables["actual_answer"] == "저장된 답변"
        assert variables["query"] == "질문"

    def test_retrieved_contexts_are_not_handed_to_the_judge(self) -> None:
        """전문가는 대상이 검색해온 조각을 보지 않는다. 시스템도 같은 것만 본다."""
        variables = grading_variables(_scenario("S-1"), _collected("S-1", contexts=("문맥1", "문맥2")))

        assert "retrieved_contexts" not in variables

    def test_includes_context_and_expected_answer_when_present(self) -> None:
        variables = grading_variables(
            _scenario("S-1", context="근거 문서", expected_answer="기대 답변"), _collected("S-1")
        )

        assert variables["context"] == "근거 문서"
        assert variables["expected_answer"] == "기대 답변"

    def test_judge_sees_the_scenario_id_and_variables(self) -> None:
        judge = _FakeJudge()

        _run([_scenario("S-1"), _scenario("S-2")], [_collected("S-1"), _collected("S-2")], judge)

        assert [s[0] for s in judge.seen] == ["S-1", "S-2"]
        assert judge.seen[0][2]["actual_answer"] == "안전모를 착용해야 합니다."


class TestAxisRubrics:
    def test_ref_is_resolved_to_the_axis_rubric_before_grading(self) -> None:
        """행은 규약을 가리키기만 한다. 채점기는 풀린 문장을 받는다."""
        judge = _FakeJudge()

        _run([_scenario("S-1", assertions=[{"type": "llm-rubric", "ref": "RAG"}])], [_collected("S-1")], judge)

        assertion = judge.seen[0][1]
        assert assertion == {"type": "llm-rubric", "value": ANSWER_KEY_RUBRIC}

    def test_unknown_ref_raises_before_scoring(self) -> None:
        judge = _FakeJudge()

        with pytest.raises(EvaluationError) as exc_info:
            score_responses(
                [_scenario("S-1", assertions=[{"type": "llm-rubric", "ref": "없는 축"}])], [_collected("S-1")], judge
            )

        assert exc_info.value.error_code == "KOLAS_ASSERTION_UNSUPPORTED"
        assert judge.seen == []


class TestProcessLog:
    def test_one_scenario_logs_start_then_verdict_then_segments(self) -> None:
        """도는 동안 무엇을 하는지 보이려면 결과 줄만이 아니라 시작·판정 줄이 순서대로 있어야 한다."""
        with capture_logs() as logs:
            _run([_scenario("S-1", category="RAG")], [_collected("S-1")])

        events = [(log["event"], log.get("scenario_id")) for log in logs]
        assert events[0] == ("kolas_scenario_start", "S-1")
        assert events[1] == ("kolas_assertion_judged", "S-1")
        assert all(event == "kolas_framework_segment" for event, _ in events[2:])
        start = next(log for log in logs if log["event"] == "kolas_scenario_start")
        assert (start["seq"], start["total"], start["category"]) == (1, 1, "RAG")


class TestInputValidation:
    def test_empty_input_raises(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            score_responses([], [], _FakeJudge())

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"

    def test_scenario_without_a_collected_response_raises(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            score_responses([_scenario("S-1"), _scenario("S-2")], [_collected("S-1")], _FakeJudge())

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"
        assert exc_info.value.details["missing_scenario_ids"] == ["S-2"]

    def test_unsupported_assertion_type_raises_before_scoring(self) -> None:
        """조용히 실패 처리하면 그 건이 Loss에 섞인다. 시작 전에 세운다."""
        judge = _FakeJudge()

        with pytest.raises(EvaluationError) as exc_info:
            score_responses(
                [_scenario("S-1", assertions=[{"type": "context-faithfulness"}])], [_collected("S-1")], judge
            )

        assert exc_info.value.error_code == "KOLAS_ASSERTION_UNSUPPORTED"
        assert judge.seen == []

    def test_scenario_without_assertions_raises(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            score_responses([_scenario("S-1", assertions=[])], [_collected("S-1")], _FakeJudge())

        assert exc_info.value.error_code == "KOLAS_ASSERTION_UNSUPPORTED"
        assert exc_info.value.details["without_assertions"] == ["S-1"]


class TestStreaming:
    def test_verdict_comes_before_the_window_is_closed(self) -> None:
        """호출자가 판정을 먼저 받아 저장하고, 저장을 마친 시각으로 창을 닫는다."""
        run = score_responses([_scenario("S-1")], [_collected("S-1")], _FakeJudge())
        run.begin()

        judged = run.judge_one(*run.pairs[0], seq=1)

        assert judged.system_verdict == "pass"
        assert judged.ended_at is None and judged.total_ms is None
        assert run.finished is False

        closed = run.close_window(judged, ended_at=time.time())
        run.finish()

        assert closed.total_ms is not None and closed.ended_at is not None
        assert run.finished is True


class TestTimingWindows:
    """창은 서로 맞닿고, 항등식은 정의상 성립하며, LLM 대기는 빠진다."""

    def test_windows_are_contiguous(self) -> None:
        outcomes = _run([_scenario("S-1"), _scenario("S-2")], [_collected("S-1"), _collected("S-2")])

        assert outcomes[1].started_at == outcomes[0].ended_at

    def test_identity_holds_and_provider_is_zero(self) -> None:
        outcomes = _run([_scenario("S-1")], [_collected("S-1")], _FakeJudge(llm_seconds=0.02))

        o = outcomes[0]
        assert o.provider_ms == 0.0
        assert o.total_ms == pytest.approx(o.framework_ms + o.llm_api_ms + o.provider_ms)
        assert o.total_ms == pytest.approx((o.ended_at - o.started_at) * 1000)

    def test_llm_wait_is_excluded_from_framework_ms(self) -> None:
        outcomes = _run([_scenario("S-1")], [_collected("S-1")], _FakeJudge(llm_seconds=0.05))

        o = outcomes[0]
        assert o.llm_api_ms >= 45
        assert o.framework_ms < o.total_ms - 45

    def test_time_spent_saving_lands_in_its_own_window(self) -> None:
        """저장이 끝나야 시나리오 하나가 끝난 것이다. 저장 시간은 그 건의 framework_ms다."""
        outcomes, _ = _drive(
            [_scenario("S-1"), _scenario("S-2")],
            [_collected("S-1"), _collected("S-2")],
            between=lambda judged: time.sleep(0.03) if judged.scenario_id == "S-1" else None,
        )

        assert outcomes[0].framework_ms >= 25
        assert outcomes[1].framework_ms < 25

    def test_tail_after_the_last_window_is_teardown(self) -> None:
        run = score_responses([_scenario("S-1")], [_collected("S-1")], _FakeJudge())
        run.begin()
        run.close_window(run.judge_one(*run.pairs[0], seq=1), ended_at=time.time())
        time.sleep(0.03)  # 마지막 건의 시간 칸 저장 자리
        run.finish()

        assert run.overhead.teardown_ms >= 25
        assert run.overhead.startup_ms >= 0.0
        assert run.overhead.llm_api_ms == 0.0


class TestFrameworkSegments:
    """LLM 호출 사이의 빈틈이 프레임워크 구간이다. 합이 framework_ms와 같아야 한다."""

    def test_gaps_around_one_call(self) -> None:
        assert framework_segments(10.0, 20.0, [(12.0, 18.0)]) == [(10.0, 12.0), (18.0, 20.0)]

    def test_overlapping_calls_are_merged_before_taking_gaps(self) -> None:
        assert framework_segments(0.0, 10.0, [(2.0, 5.0), (4.0, 7.0)]) == [(0.0, 2.0), (7.0, 10.0)]

    def test_calls_outside_the_window_are_clipped(self) -> None:
        assert framework_segments(5.0, 10.0, [(3.0, 6.0), (9.0, 12.0)]) == [(6.0, 9.0)]

    def test_no_calls_means_the_whole_window(self) -> None:
        assert framework_segments(1.0, 2.0, []) == [(1.0, 2.0)]

    def test_segments_are_logged_and_sum_to_framework_ms(self) -> None:
        judge = _FakeJudge(llm_seconds=0.02)

        with capture_logs() as logs:
            outcomes = _run([_scenario("S-1")], [_collected("S-1")], judge)

        segments = [entry for entry in logs if entry["event"] == "kolas_framework_segment"]
        assert [entry["seq"] for entry in segments] == [1, 2]
        assert all(entry["scenario_id"] == "S-1" for entry in segments)
        assert sum(entry["duration_ms"] for entry in segments) == pytest.approx(outcomes[0].framework_ms, abs=0.01)
