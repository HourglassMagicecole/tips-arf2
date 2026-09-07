"""M3ReportService — KOLAS 판정 필드 연결 검증 (PLAN_m3-kolas-redesign.md §5·§6)."""

import pytest

from modules.m3.report_service import M3ReportService


def _base_kwargs(**over):
    kwargs = {
        "optimization_run_id": "run-1",
        "status": "completed",
        "total_trials": 2,
        "best_trial_id": 1,
        "improvement_rate": 22.2,
        "best_config": None,
    }
    kwargs.update(over)
    return kwargs


class TestSpeedSummary:
    def test_speed_summary_from_trial_durations(self):
        """trial_results의 duration_seconds 평균으로 3분 판정이 계산된다."""
        report = M3ReportService().generate_report(
            **_base_kwargs(
                trial_results=[
                    {"trial_id": 0, "config": {}, "metrics": {}, "duration_seconds": 60.0, "status": "completed"},
                    {"trial_id": 1, "config": {}, "metrics": {}, "duration_seconds": 120.0, "status": "completed"},
                ],
            )
        )
        assert report.avg_trial_seconds == pytest.approx(90.0)
        assert report.meets_speed_target is True
        assert report.speed_target_seconds == 180.0

    def test_no_durations_leaves_speed_unjudged(self):
        """소요시간이 없으면 속도 판정을 하지 않는다 (에러가 아니라 미판정)."""
        report = M3ReportService().generate_report(**_base_kwargs())
        assert report.avg_trial_seconds is None
        assert report.meets_speed_target is None


class TestExpertBaselineReference:
    def test_expert_baseline_reference_text(self):
        """expert_baseline 기준이면 실패 건수 기반 설명 문구가 생성된다."""
        report = M3ReportService().generate_report(
            **_base_kwargs(
                improvement_basis="expert_baseline",
                baseline_fail_count=9,
                final_fail_count=7,
            )
        )
        assert report.baseline_fail_count == 9
        assert report.final_fail_count == 7
        assert "실패 9건" in report.improvement_reference
        assert "7건" in report.improvement_reference
        assert "불일치율" not in report.improvement_reference

    def test_review_mismatch_line_follows_the_reference(self):
        report = M3ReportService().generate_report(
            **_base_kwargs(
                improvement_basis="expert_baseline",
                baseline_fail_count=9,
                final_fail_count=7,
                review_mismatch={
                    "scenario_count": 100,
                    "flip_count": 7,
                    "overridden_count": 2,
                    "review_mismatch_rate": 0.02,
                },
            )
        )
        assert "재검토 불일치율 0.02 = 뒤집힘 7건 중 전문가 반대 2건 ÷ 100건" in report.improvement_reference
