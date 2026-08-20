"""시나리오별 시간 귀속 단위 테스트.

응답 주입 서버가 케이스마다 (시작, 종료)를 직접 기록하므로 추정이 없다.
직렬 실행(--max-concurrency 1) 전제다.
"""

from __future__ import annotations

import pytest

from core.exceptions import EvaluationError
from modules.m2.kolas_runner import _measure_overhead, attribute_timings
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


class TestBoundaryMarker:
    """마지막 케이스의 창은 경계 마커의 provider 호출로 닫는다.

    마커가 없으면 promptfoo의 결과 기록·프로세스 종료·결과 파싱이 전부 마지막 케이스의
    framework_ms에 계상된다. 500건 중 1건만 값이 튀어 증적 표에서 눈에 띈다.
    """

    def test_last_window_closes_at_the_marker(self) -> None:
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.01)},
            llm_intervals=[],
            run_ended_at=101.0,
            boundary_started_at=100.3,
        )

        assert outcomes[0].total_ms == pytest.approx(300.0)

    def test_teardown_is_excluded_from_the_last_case(self) -> None:
        """마커가 없을 때보다 마지막 건의 framework_ms가 줄어야 한다."""
        common = {
            "case_windows": {"S-1": (100.0, 100.01)},
            "llm_intervals": [],
            "run_ended_at": 101.0,
        }

        without_marker = attribute_timings([_outcome("S-1")], **common)[0]
        with_marker = attribute_timings([_outcome("S-1")], **common, boundary_started_at=100.3)[0]

        assert without_marker.framework_ms == pytest.approx(990.0)
        assert with_marker.framework_ms == pytest.approx(290.0)

    def test_earlier_cases_are_unaffected(self) -> None:
        """마커는 마지막 창만 닫는다. 나머지는 다음 케이스가 이미 닫고 있다."""
        outcomes = attribute_timings(
            [_outcome("S-1"), _outcome("S-2")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (100.5, 100.51)},
            llm_intervals=[],
            run_ended_at=101.25,
            boundary_started_at=100.9,
        )

        by_id = {o.scenario_id: o for o in outcomes}
        assert by_id["S-1"].total_ms == pytest.approx(500.0)
        assert by_id["S-2"].total_ms == pytest.approx(400.0)

    def test_identity_still_holds_with_the_marker(self) -> None:
        """total = framework + llm + provider. 마커를 넣어도 깨지지 않는다."""
        outcomes = attribute_timings(
            [_outcome("S-1")],
            case_windows={"S-1": (100.0, 100.01)},
            llm_intervals=[(100.05, 100.2)],
            run_ended_at=101.0,
            boundary_started_at=100.3,
        )

        outcome = outcomes[0]
        assert outcome.total_ms == pytest.approx(outcome.framework_ms + outcome.llm_api_ms + outcome.provider_ms)

    def test_marker_before_the_last_case_raises(self) -> None:
        """마커가 마지막 케이스보다 이르면 창이 음수가 된다."""
        with pytest.raises(EvaluationError) as exc_info:
            attribute_timings(
                [_outcome("S-1")],
                case_windows={"S-1": (100.0, 100.01)},
                llm_intervals=[],
                run_ended_at=101.0,
                boundary_started_at=99.5,
            )

        assert exc_info.value.error_code == "KOLAS_TIMING_INVALID"


class TestWindowBoundariesInOutcome:
    """증적 로그가 쓸 창 경계. 검산 (ended_at - started_at = total_ms)의 근거다."""

    def test_boundaries_are_carried_into_the_outcome(self) -> None:
        outcomes = attribute_timings(
            [_outcome("S-1"), _outcome("S-2")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (100.5, 100.51)},
            llm_intervals=[],
            run_ended_at=101.0,
            boundary_started_at=100.9,
        )

        by_id = {o.scenario_id: o for o in outcomes}
        assert by_id["S-1"].started_at == pytest.approx(100.0)
        assert by_id["S-1"].ended_at == pytest.approx(100.5)
        assert by_id["S-2"].started_at == pytest.approx(100.5)
        assert by_id["S-2"].ended_at == pytest.approx(100.9)

    def test_boundary_difference_equals_total_ms(self) -> None:
        """로그에 이 값을 그대로 적으면 검산이 정의상 성립한다."""
        outcomes = attribute_timings(
            [_outcome("S-1"), _outcome("S-2")],
            case_windows={"S-1": (100.0, 100.01), "S-2": (100.5, 100.51)},
            llm_intervals=[(100.05, 100.2)],
            run_ended_at=101.0,
            boundary_started_at=100.9,
        )

        for outcome in outcomes:
            assert (outcome.ended_at - outcome.started_at) * 1000 == pytest.approx(outcome.total_ms)


class TestOverheadExcludesLlmTime:
    """머리·꼬리도 건별 창과 같은 규칙을 따른다 -- LLM 대기는 프레임워크 시간이 아니다.

    채점 기준이 첫 케이스 전에 LLM을 부른다(실측 14.2초). 빼지 않으면 그 대기가
    프레임워크 시간으로 계상되어 지표가 실제보다 나빠진다.
    """

    def _windows(self) -> dict[str, tuple[float, float]]:
        return {"S-1": (110.0, 110.01)}

    def test_head_llm_time_is_subtracted(self) -> None:
        overhead = _measure_overhead(
            windows=self._windows(),
            run_started_at=100.0,
            run_ended_at=120.0,
            boundary_started_at=None,
            llm_intervals=[(101.0, 108.0)],  # 머리 구간 안 7초
        )

        assert overhead.startup_ms == pytest.approx(3000.0)  # 10초 - 7초
        assert overhead.llm_api_ms == pytest.approx(7000.0)

    def test_tail_llm_time_is_subtracted(self) -> None:
        overhead = _measure_overhead(
            windows=self._windows(),
            run_started_at=100.0,
            run_ended_at=120.0,
            boundary_started_at=115.0,
            llm_intervals=[(116.0, 118.0)],  # 꼬리 구간 안 2초
        )

        assert overhead.teardown_ms == pytest.approx(3000.0)  # 5초 - 2초
        assert overhead.llm_api_ms == pytest.approx(2000.0)

    def test_llm_time_outside_the_head_and_tail_is_ignored(self) -> None:
        """케이스 창 안의 LLM 호출은 건별 llm_api_ms가 이미 가져간다."""
        overhead = _measure_overhead(
            windows=self._windows(),
            run_started_at=100.0,
            run_ended_at=120.0,
            boundary_started_at=115.0,
            llm_intervals=[(111.0, 114.0)],  # 케이스 창 안
        )

        assert overhead.llm_api_ms == pytest.approx(0.0)
        assert overhead.startup_ms == pytest.approx(10000.0)

    def test_boundary_crossing_interval_is_clipped(self) -> None:
        """구간이 경계에 걸치면 잘라서 센다. 통째로 빼면 머리가 과소평가된다."""
        overhead = _measure_overhead(
            windows=self._windows(),
            run_started_at=100.0,
            run_ended_at=120.0,
            boundary_started_at=None,
            llm_intervals=[(105.0, 112.0)],  # 머리 밖으로 2초 삐져나감
        )

        assert overhead.llm_api_ms == pytest.approx(5000.0)  # 105~110만
        assert overhead.startup_ms == pytest.approx(5000.0)

    def test_without_a_timing_source_nothing_is_subtracted(self) -> None:
        overhead = _measure_overhead(
            windows=self._windows(),
            run_started_at=100.0,
            run_ended_at=120.0,
            boundary_started_at=115.0,
        )

        assert overhead.llm_api_ms == pytest.approx(0.0)
        assert overhead.startup_ms == pytest.approx(10000.0)

    def test_run_total_is_still_accountable(self) -> None:
        """검산 5번: 실행 전체 = 창 전체 + 머리 + 꼬리 + 머리·꼬리 LLM 대기."""
        run_started_at, run_ended_at = 100.0, 120.0
        windows = {"S-1": (110.0, 110.01)}
        boundary = 115.0
        overhead = _measure_overhead(
            windows=windows,
            run_started_at=run_started_at,
            run_ended_at=run_ended_at,
            boundary_started_at=boundary,
            llm_intervals=[(101.0, 108.0), (116.0, 118.0)],
        )

        window_span_ms = (boundary - 110.0) * 1000
        accounted = window_span_ms + overhead.startup_ms + overhead.teardown_ms + overhead.llm_api_ms
        assert accounted == pytest.approx((run_ended_at - run_started_at) * 1000)
