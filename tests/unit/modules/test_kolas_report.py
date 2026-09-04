"""KOLAS 증적 리포트 생성 단위 테스트.

리포트는 인증기관에 제출하는 문서다. 여기서 검사하는 것은 두 가지다.

    - 심사관이 검산 5가지를 할 수 있는가 (필요한 값이 다 들어 있는가)
    - 값을 지어내지 않는가 (산출 불가를 0으로 적지 않는가)
"""

from __future__ import annotations

import csv
import io

from modules.m2.kolas_report import UTF8_BOM, build_csv, build_markdown
from modules.m2.kolas_schemas import (
    CategoryLoss,
    LossReport,
    MeasurementReport,
    ReportRow,
    RunOverhead,
    SpeedReport,
)


def _row(scenario_id: str = "S-001", **kwargs) -> ReportRow:
    base = {
        "scenario_id": scenario_id,
        "category": "프롬프트",
        "sub_category": "길이 제한",
        "query": "안전 수칙을 한 문장으로 알려줘",
        "agent_response": "작업 전 반드시 안전모를 착용하십시오.",
        "expert_verdict": "pass",
        "system_verdict": "pass",
        "started_at": "2026-08-20T00:11:59.096000+00:00",
        "ended_at": "2026-08-20T00:12:05.727000+00:00",
        "total_ms": 6630.67,
        "llm_api_ms": 6604.92,
        "provider_ms": 0.039,
        "framework_ms": 25.71,
    }
    base.update(kwargs)
    return ReportRow(**base)


def _report(**kwargs) -> MeasurementReport:
    base = {
        "measurement_id": "f7903d54-e7c4-4c65-ab5e-ca1e91b6dc10",
        "dataset_name": "kolas-500",
        "dataset_version": "v1",
        "status": "completed",
        "started_at": "2026-08-20T00:10:00+00:00",
        "completed_at": "2026-08-20T00:12:23+00:00",
        "total_scenarios": 1,
        "verdict_completed": 1,
        "overhead": RunOverhead(startup_ms=881.6, teardown_ms=38.41),
        "loss": None,
        "speed": None,
        "rows": [_row()],
    }
    base.update(kwargs)
    return MeasurementReport(**base)


def _parse(csv_text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(csv_text.lstrip(UTF8_BOM))))


class TestCsvEncoding:
    def test_bom_is_prepended(self) -> None:
        """BOM이 없으면 엑셀에서 한글이 깨진다. 증적이 깨져 보이면 그 자체로 문제다."""
        assert build_csv(_report()).startswith(UTF8_BOM)

    def test_bom_can_be_omitted_for_machine_use(self) -> None:
        assert not build_csv(_report(), with_bom=False).startswith(UTF8_BOM)

    def test_korean_survives_a_round_trip(self) -> None:
        rows = _parse(build_csv(_report()))
        assert rows[0]["category"] == "프롬프트"
        assert "안전모" in rows[0]["agent_response"]


class TestCsvSupportsAuditorChecks:
    """검산에 필요한 값이 표에 다 있어야 한다."""

    def test_row_carries_the_window_boundaries(self) -> None:
        """검산 1 (ended_at - started_at = total_ms)에 필요하다."""
        row = _parse(build_csv(_report()))[0]
        assert row["started_at"].startswith("2026-08-20T00:11:59")
        assert row["ended_at"].startswith("2026-08-20T00:12:05")

    def test_row_carries_all_four_time_components(self) -> None:
        """검산 2 (total - llm - provider = framework)에 필요하다."""
        row = _parse(build_csv(_report()))[0]
        gap = float(row["total_ms"]) - float(row["llm_api_ms"]) - float(row["provider_ms"]) - float(row["framework_ms"])
        assert abs(gap) < 0.01

    def test_match_column_is_derived_not_stored(self) -> None:
        assert _parse(build_csv(_report()))[0]["match"] == "TRUE"

    def test_mismatch_is_marked(self) -> None:
        report = _report(rows=[_row(expert_verdict="pass", system_verdict="fail")])
        assert _parse(build_csv(report))[0]["match"] == "FALSE"

    def test_unjudged_row_leaves_match_empty(self) -> None:
        """미판정을 FALSE로 적으면 불일치와 구분되지 않는다."""
        report = _report(rows=[_row(expert_verdict=None)])
        assert _parse(build_csv(report))[0]["match"] == ""

    def test_missing_timings_leave_empty_cells(self) -> None:
        """None을 0으로 적으면 측정값 0과 구분되지 않는다."""
        report = _report(rows=[_row(total_ms=None, framework_ms=None)])
        row = _parse(build_csv(report))[0]
        assert row["total_ms"] == ""
        assert row["framework_ms"] == ""


class TestMarkdownDoesNotInventNumbers:
    def test_loss_is_reported_as_unavailable_when_incomplete(self) -> None:
        text = build_markdown(_report(loss=None, verdict_completed=312, total_scenarios=500))
        assert "산출 불가" in text
        assert "312 / 500" in text

    def test_speed_is_reported_as_unavailable_when_missing(self) -> None:
        text = build_markdown(_report(speed=None))
        assert text.count("산출 불가") >= 1

    def test_loss_section_shows_target_and_verdict(self) -> None:
        report = _report(
            loss=LossReport(
                total=500,
                mismatched=20,
                loss_overall=0.04,
                by_category={"프롬프트": CategoryLoss(category="프롬프트", total=100, mismatched=4, loss=0.04)},
                meets_target=True,
            )
        )
        text = build_markdown(report)
        assert "0.0400" in text
        assert "달성" in text
        assert "프롬프트" in text

    def test_failed_target_is_stated_plainly(self) -> None:
        report = _report(
            loss=LossReport(total=500, mismatched=80, loss_overall=0.16, by_category={}, meets_target=False)
        )
        assert "미달" in build_markdown(report)


class TestMarkdownSpeedSection:
    def _speed_report(self) -> MeasurementReport:
        return _report(
            speed=SpeedReport(
                measured_scenarios=500,
                total_framework_ms=12500.0,
                run_overhead_ms=920.01,
                average_framework_ms=26.84,
                meets_target=True,
            )
        )

    def test_average_formula_is_written_out(self) -> None:
        """심사관이 평균을 어떻게 냈는지 물어보기 전에 적어둔다."""
        text = build_markdown(self._speed_report())
        assert "(12500.00 + 920.01) / 500" in text

    def test_overhead_is_broken_into_startup_and_teardown(self) -> None:
        text = build_markdown(self._speed_report())
        assert "881.60" in text
        assert "38.41" in text

    def test_overhead_rationale_is_explained(self) -> None:
        """왜 건별 행에 배분하지 않는지 적혀 있어야 한다."""
        text = build_markdown(self._speed_report())
        assert "건별 행에 배분하지" in text


class TestMarkdownVerificationSection:
    def test_all_five_checks_are_listed(self) -> None:
        text = build_markdown(_report())
        for fragment in [
            "ended_at − started_at",
            "total_ms − llm_api_ms − provider_ms",
            "kolas_llm_call_end",
            "300 ms",
            "kolas_run_measured",
        ]:
            assert fragment in text

    def test_contiguous_windows_are_explained(self) -> None:
        """건별 합과 실행 전체 시간이 왜 맞아떨어지는지 심사관이 묻기 전에 적어둔다."""
        text = build_markdown(_report())
        assert "맞닿아" in text
        assert "빠지지 않는다" in text
