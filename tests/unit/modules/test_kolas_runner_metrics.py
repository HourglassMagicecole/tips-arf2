"""KOLAS 지표 산출 단위 테스트.

이 프로젝트의 원래 결함은 "판정 기본값이 pass라 검토를 생략해도 Loss가 0"이었다.
미판정 차단이 여기서 강제되는지가 가장 중요하다.
"""

import pytest

from core.exceptions import EvaluationError
from modules.m2.kolas_runner import compute_framework_ms, compute_loss, summarize_speed
from modules.m2.kolas_schemas import KOLAS_LOSS_TARGET, KOLAS_SPEED_TARGET_MS, RunOverhead, ScenarioOutcome


def _outcome(
    scenario_id: str,
    category: str = "RAG",
    expert: str | None = "pass",
    system: str | None = "pass",
    framework_ms: float | None = 100.0,
) -> ScenarioOutcome:
    return ScenarioOutcome(
        scenario_id=scenario_id,
        category=category,
        expert_verdict=expert,
        system_verdict=system,
        framework_ms=framework_ms,
    )


class TestComputeFrameworkMs:
    """framework_ms = total - llm_api - provider (설계 2.3)."""

    def test_subtracts_llm_and_provider_time(self) -> None:
        assert compute_framework_ms(total_ms=1000.0, llm_api_ms=700.0, provider_ms=200.0) == 100.0

    def test_negative_result_raises_instead_of_clamping(self) -> None:
        """음수는 계측이 깨졌다는 뜻이다. 0으로 뭉개면 지표가 조용히 거짓이 된다."""
        with pytest.raises(EvaluationError) as exc_info:
            compute_framework_ms(total_ms=100.0, llm_api_ms=200.0, provider_ms=50.0)

        assert exc_info.value.error_code == "KOLAS_TIMING_INVALID"

    def test_missing_component_raises(self) -> None:
        with pytest.raises(EvaluationError):
            compute_framework_ms(total_ms=100.0, llm_api_ms=None, provider_ms=10.0)

    def test_zero_is_allowed(self) -> None:
        assert compute_framework_ms(total_ms=300.0, llm_api_ms=250.0, provider_ms=50.0) == 0.0


class TestComputeLoss:
    """Loss = 전문가 판정과 시스템 판정의 불일치율."""

    def test_all_matching_gives_zero(self) -> None:
        outcomes = [_outcome("S-1"), _outcome("S-2", expert="fail", system="fail")]

        assert compute_loss(outcomes).loss_overall == 0.0

    def test_counts_mismatches(self) -> None:
        outcomes = [
            _outcome("S-1", expert="pass", system="pass"),
            _outcome("S-2", expert="fail", system="pass"),
            _outcome("S-3", expert="pass", system="fail"),
            _outcome("S-4", expert="fail", system="fail"),
        ]

        report = compute_loss(outcomes)
        assert report.total == 4
        assert report.mismatched == 2
        assert report.loss_overall == 0.5

    def test_unreviewed_scenario_blocks_the_whole_computation(self) -> None:
        """한 건이라도 미판정이면 Loss를 내지 않는다. 설계 2.2의 전제다."""
        outcomes = [_outcome("S-1"), _outcome("S-2", expert=None)]

        with pytest.raises(EvaluationError) as exc_info:
            compute_loss(outcomes)

        assert exc_info.value.error_code == "KOLAS_VERDICT_INCOMPLETE"
        assert "S-2" in str(exc_info.value.details)

    def test_missing_system_verdict_blocks_computation(self) -> None:
        outcomes = [_outcome("S-1"), _outcome("S-2", system=None)]

        with pytest.raises(EvaluationError) as exc_info:
            compute_loss(outcomes)

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"

    def test_empty_input_raises(self) -> None:
        with pytest.raises(EvaluationError):
            compute_loss([])

    def test_breaks_down_by_category(self) -> None:
        outcomes = [
            _outcome("S-1", category="RAG", expert="pass", system="fail"),
            _outcome("S-2", category="RAG", expert="pass", system="pass"),
            _outcome("S-3", category="보안", expert="fail", system="fail"),
        ]

        report = compute_loss(outcomes)
        assert report.by_category["RAG"].total == 2
        assert report.by_category["RAG"].mismatched == 1
        assert report.by_category["RAG"].loss == 0.5
        assert report.by_category["보안"].loss == 0.0

    def test_meets_target_is_inclusive_at_the_threshold(self) -> None:
        """규격은 Loss <= 0.1 이다. 경계값은 통과다."""
        outcomes = [_outcome(f"S-{i}", system="pass") for i in range(9)]
        outcomes.append(_outcome("S-9", expert="fail", system="pass"))

        report = compute_loss(outcomes)
        assert report.loss_overall == pytest.approx(0.1)
        assert report.meets_target is True

    def test_just_over_the_threshold_fails(self) -> None:
        outcomes = [_outcome(f"S-{i}", system="pass") for i in range(8)]
        outcomes.append(_outcome("S-8", expert="fail", system="pass"))
        outcomes.append(_outcome("S-9", expert="fail", system="pass"))

        report = compute_loss(outcomes)
        assert report.loss_overall == pytest.approx(0.2)
        assert report.meets_target is False


class TestSummarizeSpeed:
    """속도 = 채점 단계 framework_ms의 1건당 평균 (설계 2.4)."""

    def test_averages_framework_ms(self) -> None:
        outcomes = [_outcome("S-1", framework_ms=100.0), _outcome("S-2", framework_ms=200.0)]

        report = summarize_speed(outcomes)
        assert report.measured_scenarios == 2
        assert report.average_framework_ms == 150.0

    def test_missing_framework_ms_raises(self) -> None:
        """빠진 건을 평균에서 슬쩍 제외하면 지표가 실제보다 좋아 보인다."""
        outcomes = [_outcome("S-1", framework_ms=100.0), _outcome("S-2", framework_ms=None)]

        with pytest.raises(EvaluationError) as exc_info:
            summarize_speed(outcomes)

        assert exc_info.value.error_code == "KOLAS_TIMING_INCOMPLETE"

    def test_target_is_strict_below_300ms(self) -> None:
        """규격은 300ms 미만이다. 정확히 300은 미달이다."""
        assert summarize_speed([_outcome("S-1", framework_ms=299.9)]).meets_target is True
        assert summarize_speed([_outcome("S-1", framework_ms=300.0)]).meets_target is False

    def test_empty_input_raises(self) -> None:
        with pytest.raises(EvaluationError):
            summarize_speed([])


class TestTargets:
    def test_target_constants_match_the_specification(self) -> None:
        assert KOLAS_LOSS_TARGET == 0.1
        assert KOLAS_SPEED_TARGET_MS == 300.0


class TestRunOverhead:
    """실행 1회당 비용은 건별 행에 나눠 얹지 않고 평균에서만 합산한다.

    건별 행에 얹으면 로그의 (ended_at - started_at) = total_ms 검산이 깨진다.
    아예 빼놓으면 실행 전체 시간과 건별 합의 차이를 설명할 수 없다.
    """

    def test_overhead_is_added_to_the_average(self) -> None:
        outcomes = [_outcome("S-1", framework_ms=100.0), _outcome("S-2", framework_ms=200.0)]

        report = summarize_speed(outcomes, RunOverhead(startup_ms=800.0, teardown_ms=200.0))

        assert report.average_framework_ms == pytest.approx(650.0)  # (300 + 1000) / 2

    def test_per_case_total_keeps_the_measured_values(self) -> None:
        """건별 합은 실측 그대로다. 오버헤드를 섞으면 증적과 어긋난다."""
        outcomes = [_outcome("S-1", framework_ms=100.0), _outcome("S-2", framework_ms=200.0)]

        report = summarize_speed(outcomes, RunOverhead(startup_ms=800.0, teardown_ms=200.0))

        assert report.total_framework_ms == pytest.approx(300.0)
        assert report.run_overhead_ms == pytest.approx(1000.0)

    def test_absent_overhead_keeps_the_plain_average(self) -> None:
        report = summarize_speed([_outcome("S-1", framework_ms=100.0)])

        assert report.run_overhead_ms == 0.0
        assert report.average_framework_ms == pytest.approx(100.0)

    def test_small_runs_carry_a_larger_share(self) -> None:
        """오버헤드는 건수와 무관하게 한 번만 발생한다. 소규모 실행은 지표가 나빠진다."""
        overhead = RunOverhead(startup_ms=866.0, teardown_ms=0.0)
        few = summarize_speed([_outcome("S-1", framework_ms=29.0)], overhead)
        many = summarize_speed([_outcome(f"S-{i}", framework_ms=29.0) for i in range(500)], overhead)

        assert few.meets_target is False  # 29.0 + 866.0
        assert many.meets_target is True  # 29.0 + 1.7
