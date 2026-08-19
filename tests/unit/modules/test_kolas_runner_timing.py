"""시나리오별 시간 귀속 단위 테스트.

응답 주입 서버가 케이스마다 (시작, 종료)를 직접 기록하므로 추정이 없다.
직렬 실행(--max-concurrency 1) 전제다.
"""

from __future__ import annotations

import pytest

from core.exceptions import EvaluationError
from modules.m2.kolas_runner import attribute_timings
from modules.m2.kolas_schemas import ScenarioOutcome


def _outcome(scenario_id: str) -> ScenarioOutcome:
    return ScenarioOutcome(scenario_id=scenario_id, category="RAG", system_verdict="pass")


class TestWindowSplitting:
    def test_total_ms_is_the_gap_to_the_next_case(self) -> None:
        outcomes = attribute_timings(
            [_outcome("S-1"), _outcome("S-2")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (100.5, 100.51)},
            llm_intervals=[],
            run_ended_at=101.25,
        )

        by_id = {o.scenario_id: o for o in outcomes}
        assert by_id["S-1"].total_ms == pytest.approx(500.0)
        assert by_id["S-2"].total_ms == pytest.approx(750.0)

    def test_provider_ms_is_measured_not_estimated(self) -> None:
        """서버가 잰 값이다. promptfoo의 latencyMs를 추정에 쓰지 않는다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.004)},
            llm_intervals=[],
            run_ended_at=100.5,
        )

        assert outcomes[0].provider_ms == pytest.approx(4.0)

    def test_boundaries_are_ordered_by_time_not_input_order(self) -> None:
        outcomes = attribute_timings(
            [_outcome("S-2"), _outcome("S-1")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (100.5, 100.51)},
            llm_intervals=[],
            run_ended_at=101.0,
        )

        by_id = {o.scenario_id: o for o in outcomes}
        assert by_id["S-1"].total_ms == pytest.approx(500.0)
        assert by_id["S-2"].total_ms == pytest.approx(500.0)


class TestLlmAttribution:
    def test_only_calls_after_the_provider_returned_count(self) -> None:
        """채점 LLM 호출은 provider 응답 이후에 일어난다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.05)},
            llm_intervals=[(100.1, 100.4)],
            run_ended_at=100.6,
        )

        assert outcomes[0].llm_api_ms == pytest.approx(300.0)

    def test_calls_during_the_provider_call_are_excluded(self) -> None:
        """provider 구간은 이미 provider_ms로 빠진다. 중복 차감을 막는다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.2)},
            llm_intervals=[(100.05, 100.15)],
            run_ended_at=100.6,
        )

        assert outcomes[0].llm_api_ms == pytest.approx(0.0)

    def test_interval_straddling_a_boundary_is_split(self) -> None:
        outcomes = attribute_timings(
            [_outcome("S-1"), _outcome("S-2")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (101.0, 101.01)},
            llm_intervals=[(100.8, 101.4)],
            run_ended_at=102.0,
        )

        by_id = {o.scenario_id: o for o in outcomes}
        assert by_id["S-1"].llm_api_ms == pytest.approx(200.0)
        assert by_id["S-2"].llm_api_ms == pytest.approx(390.0)

    def test_overlapping_calls_are_unioned_not_summed(self) -> None:
        """단순 합산은 wall-clock을 넘어 framework_ms를 음수로 만든다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.01)},
            llm_intervals=[(100.1, 100.5), (100.3, 100.7)],
            run_ended_at=101.0,
        )

        assert outcomes[0].llm_api_ms == pytest.approx(600.0)


class TestAuditIdentity:
    def test_identity_holds_by_construction(self) -> None:
        """total = framework + llm + provider (설계 12장 검산 2)."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.2)},
            llm_intervals=[(100.3, 100.8)],
            run_ended_at=101.0,
        )

        outcome = outcomes[0]
        assert outcome.total_ms == pytest.approx(1000.0)
        assert outcome.provider_ms == pytest.approx(200.0)
        assert outcome.llm_api_ms == pytest.approx(500.0)
        assert outcome.framework_ms == pytest.approx(300.0)
        assert outcome.framework_ms + outcome.llm_api_ms + outcome.provider_ms == pytest.approx(outcome.total_ms)

    def test_framework_ms_cannot_go_negative_within_a_window(self) -> None:
        """창 안의 시간을 창 안의 성분으로만 나누므로 음수가 구조적으로 불가능하다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.4)},
            llm_intervals=[(100.4, 100.5)],
            run_ended_at=100.5,
        )

        assert outcomes[0].framework_ms == pytest.approx(0.0)


class TestMissingData:
    def test_outcome_without_a_window_raises(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            attribute_timings(
                [_outcome("S-1"), _outcome("S-2")],
                case_windows={"S-1": (100.0, 100.01)},
                llm_intervals=[],
                run_ended_at=101.0,
            )

        assert exc_info.value.error_code == "KOLAS_TIMING_INCOMPLETE"
        assert "S-2" in str(exc_info.value.details)

    def test_run_end_before_the_last_case_raises(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            attribute_timings(
                [_outcome("S-1")],
                case_windows={"S-1": (100.0, 100.01)},
                llm_intervals=[],
                run_ended_at=99.0,
            )

        assert exc_info.value.error_code == "KOLAS_TIMING_INVALID"

    def test_empty_input_raises(self) -> None:
        with pytest.raises(EvaluationError):
            attribute_timings([], case_windows={}, llm_intervals=[], run_ended_at=1.0)
