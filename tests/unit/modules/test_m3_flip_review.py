"""flip_review — 뒤집힘 검출·최종 실패 확정 (PLAN_m3-kolas-redesign.md §5 [4][5]).

2026-09-10: 재검토는 fail→pass(개선 후보)만. pass→fail(퇴행)은 시스템 판정대로 실패 확정.
"""

import pytest

from core.exceptions import OptimizationError
from modules.m3.flip_review import detect_flips, finalize_fail_counts

# 이전 = M2 전문가 판정("pass"/"fail"), 이후 = best 조합의 terra 판정(True/False)
EXPERT = {"S-1": "pass", "S-2": "fail", "S-3": "fail", "S-4": "pass"}
SYSTEM = {"S-1": True, "S-2": True, "S-3": False, "S-4": False}
# 뒤집힘: S-2 (fail→pass, 재검토 대상), S-4 (pass→fail, 퇴행 — 대상 아님). S-1·S-3은 일치.


class TestDetectFlips:
    def test_only_fail_to_pass_is_reviewed(self):
        flips = detect_flips(EXPERT, SYSTEM)
        assert [(f["scenario_id"], f["direction"]) for f in flips] == [("S-2", "fail_to_pass")]
        assert flips[0]["expert_verdict"] is None
        assert flips[0]["system_verdict"] == "pass"

    def test_no_flips_returns_empty(self):
        flips = detect_flips({"S-1": "pass"}, {"S-1": True})
        assert flips == []

    def test_scope_is_system_keys(self):
        """기준 집합은 판이 실제 시험한 시나리오 — 측정에만 있는 건은 무시된다."""
        expert = {**EXPERT, "S-99": "fail"}  # 판에 없는 측정 건
        flips = detect_flips(expert, SYSTEM)
        assert all(f["scenario_id"] != "S-99" for f in flips)

    def test_missing_expert_verdict_raises(self):
        with pytest.raises(OptimizationError) as exc:
            detect_flips({"S-1": "pass"}, SYSTEM)
        assert exc.value.error_code == "KOLAS_REVIEW_EXPERT_MISSING"


class TestFinalizeFailCounts:
    def test_accepted_improvement_regression_counted_as_is(self):
        """S-2 개선 인정(pass). S-4 퇴행은 재검토 없이 시스템대로 실패: 이전 실패 2 → 최종 실패 2."""
        result = finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "pass"})
        assert result["baseline_fail_count"] == 2  # S-2, S-3
        assert result["final_fail_count"] == 2  # S-3(시스템 fail 유지) + S-4(퇴행, 시스템대로)

    def test_rejected_fake_improvement(self):
        """전문가가 S-2를 '아직 틀렸다'로 기각하면 최종 실패에 남는다 — 전문가는 내릴 수만 있다."""
        result = finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "fail"})
        assert result["final_fail_count"] == 3  # S-2, S-3, S-4

    def test_regression_cannot_be_rescued(self):
        """pass→fail 퇴행에 판정을 넣으면 세운다 — 되돌려 개선도를 올리는 길을 막는다."""
        with pytest.raises(OptimizationError) as exc:
            finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "pass", "S-4": "pass"})
        assert exc.value.error_code == "KOLAS_REVIEW_VERDICT_NOT_FLIP"

    def test_final_never_below_system_fail_count(self):
        """개선도의 상한은 시스템 값: 전문가가 전부 인정해도 최종 실패 = 시스템 실패 수."""
        system_fails = sum(1 for v in SYSTEM.values() if not v)
        result = finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "pass"})
        assert result["final_fail_count"] == system_fails

    def test_undecided_flip_raises(self):
        with pytest.raises(OptimizationError) as exc:
            finalize_fail_counts(EXPERT, SYSTEM, {})  # S-2 미결
        assert exc.value.error_code == "KOLAS_REVIEW_INCOMPLETE"
        assert "S-2" in str(exc.value.details)

    def test_verdict_on_non_flip_raises(self):
        """뒤집히지 않은 건에 판정을 끼워 넣으면 조작이다 — 세운다."""
        with pytest.raises(OptimizationError) as exc:
            finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "pass", "S-1": "fail"})
        assert exc.value.error_code == "KOLAS_REVIEW_VERDICT_NOT_FLIP"

    def test_review_mismatch_uses_scenario_count_as_denominator(self):
        """불일치율 = 개선 후보 중 전문가가 기각한 수(가짜 개선) ÷ 판이 채점한 문항 수 (M2 Loss와 같은 꼴)."""
        result = finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "fail"})  # S-2 기각
        assert result["scenario_count"] == 4
        assert result["flip_count"] == 1
        assert result["overridden_count"] == 1
        assert result["review_mismatch_rate"] == 0.25  # 1 ÷ 4, 뒤집힘 분모(1.0)가 아니다
        agreed = finalize_fail_counts(EXPERT, SYSTEM, {"S-2": "pass"})
        assert agreed["overridden_count"] == 0 and agreed["review_mismatch_rate"] == 0.0

    def test_subset_denominator(self):
        """판이 부분집합만 시험했으면 분모도 그 집합에서 센다 (이전/이후 같은 문제지)."""
        expert = {**EXPERT, "S-99": "fail"}
        result = finalize_fail_counts(expert, SYSTEM, {"S-2": "pass"})
        assert result["baseline_fail_count"] == 2  # S-99는 판에 없으므로 제외


class TestRecommendation:
    """추천 판정 — 프롬프트 편성과 응답 파싱 (확정 아님, 사람이 승인해야 한다)."""

    def test_build_prompt_carries_materials(self):
        from modules.m3.flip_review import build_recommendation_prompt

        prompt = build_recommendation_prompt(
            {"direction": "fail_to_pass", "query": "Q1", "criteria": "C1", "answer": "A1", "system_reason": "R1"}
        )
        assert "개선 후보" in prompt
        for piece in ("Q1", "C1", "A1", "R1"):
            assert piece in prompt

    def test_parse_recommendation_extracts_first_json(self):
        from modules.m3.flip_review import parse_recommendation

        rec = parse_recommendation('서문 {"verdict": "fail", "rationale": "기준 위반"} 후문')
        assert rec == {"verdict": "fail", "rationale": "기준 위반"}

    def test_parse_recommendation_rejects_invalid(self):
        import pytest as _pytest

        from core.exceptions import OptimizationError
        from modules.m3.flip_review import parse_recommendation

        with _pytest.raises(OptimizationError):
            parse_recommendation('{"verdict": "maybe"}')


class TestFlipRows:
    """뒤집힌 건 CSV(업체 요청 09-17) — 양방향 전부, 재검토 결과는 실패→통과에만 붙는다."""

    def test_both_directions_with_review_result(self):
        from modules.m3.flip_review import flip_rows

        review_items = [
            {"scenario_id": "S-2", "expert_verdict": "fail", "decided_at": "2026-09-17T05:05:02+00:00"},
        ]
        rows = flip_rows(EXPERT, SYSTEM, review_items)

        assert [r["scenario_id"] for r in rows] == ["S-2", "S-4"]  # 일치하는 S-1·S-3은 없다
        s2, s4 = rows
        assert s2["M2 전문가 판정"] == "fail" and s2["M3 시스템 판정"] == "pass"
        assert s2["방향"] == "실패→통과" and s2["재검토"] == "대상"
        assert s2["전문가 최종 판정"] == "fail"
        assert s2["결정 시각"] == "2026-09-17T14:05:02+09:00"  # UTC 저장값을 KST로
        assert s4["방향"] == "통과→실패" and s4["재검토"] == "비대상(시스템 확정)"
        assert s4["전문가 최종 판정"] == "fail" and s4["결정 시각"] == ""

    def test_undecided_flip_has_blank_final_verdict(self):
        from modules.m3.flip_review import flip_rows

        s2, _ = flip_rows(EXPERT, SYSTEM, [])
        assert s2["전문가 최종 판정"] == "" and s2["결정 시각"] == ""
