"""kolas_metrics — PLAN_m3-kolas-redesign.md §5·§6 정의 검증."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.kolas_metrics import calculate_improvement, summarize_speed


class TestCalculateImprovement:
    def test_rag_example_9_to_7(self):
        """PLAN §5의 예시: 실패 9건 → 7건 = 22.2% 개선, 통과."""
        result = calculate_improvement(9, 7)
        assert result["improvement_rate"] == pytest.approx(22.222, abs=0.01)
        assert result["meets_improvement_target"] is True
        assert result["improvement_basis"] == "expert_baseline"
        assert result["baseline_fail_count"] == 9
        assert result["final_fail_count"] == 7

    def test_regression_lowers_rate(self):
        """퇴행이 개선을 상쇄하면 개선도가 음수가 되고 미달로 판정된다."""
        result = calculate_improvement(9, 10)
        assert result["improvement_rate"] == pytest.approx(-11.111, abs=0.01)
        assert result["meets_improvement_target"] is False

    def test_exactly_5_percent_passes(self):
        """경계값: '5% 이상'이므로 정확히 5.0%는 통과다."""
        result = calculate_improvement(100, 95)
        assert result["improvement_rate"] == pytest.approx(5.0)
        assert result["meets_improvement_target"] is True

    def test_zero_baseline_raises(self):
        """이전 실패 0건이면 분모가 없다 — 조용히 0%로 만들지 않고 세운다."""
        with pytest.raises(OptimizationError) as exc:
            calculate_improvement(0, 0)
        assert exc.value.error_code == "KOLAS_BASELINE_NO_FAILURES"

    def test_negative_final_raises(self):
        with pytest.raises(OptimizationError) as exc:
            calculate_improvement(9, -1)
        assert exc.value.error_code == "KOLAS_FINAL_COUNT_INVALID"


class TestSummarizeSpeed:
    def test_average_under_target_passes(self):
        result = summarize_speed([60.0, 90.0])
        assert result["avg_trial_seconds"] == pytest.approx(75.0)
        assert result["trial_count"] == 2
        assert result["meets_speed_target"] is True

    def test_exactly_180_fails(self):
        """경계값: '3분 미만'이므로 평균이 정확히 180초면 미달이다."""
        result = summarize_speed([180.0])
        assert result["meets_speed_target"] is False

    def test_empty_raises(self):
        with pytest.raises(OptimizationError) as exc:
            summarize_speed([])
        assert exc.value.error_code == "KOLAS_SPEED_NO_TRIALS"
