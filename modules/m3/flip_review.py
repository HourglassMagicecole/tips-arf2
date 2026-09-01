"""뒤집힘 재검토 — 이전(전문가) 대 이후(시스템) 판정의 대조와 최종 확정.

docs/plans/PLAN_m3-kolas-redesign.md §5 [4][5]:
    - 뒤집힘 = 이전(M2 전문가 판정) ≠ 이후(best 조합의 terra 판정). 양방향 모두
      전문가가 재검토하고, 뒤집힌 건의 최종 판정은 전문가를 따른다.
    - fail→pass 기각 = 가짜 개선 차단, pass→fail 구제 = 억울한 벌점 취소.
    - 기준 집합은 판이 실제 시험한 시나리오(system_after의 키) — 판이 부분집합만
      돌렸다면 분모(이전 실패)도 같은 집합에서 센다 (이전/이후 같은 문제지 원칙).

사용 규칙: 외부 라이브러리 직접 import 금지 / 예외는 OptimizationError / modules/m2 금지.
"""

from __future__ import annotations

from core.exceptions import OptimizationError


def _validate_coverage(expert_before: dict[str, str], system_after: dict[str, bool]) -> None:
    missing = sorted(set(system_after) - set(expert_before))
    if missing:
        raise OptimizationError(
            message=f"판의 시나리오 {len(missing)}건에 전문가 판정이 없습니다",
            error_code="KOLAS_REVIEW_EXPERT_MISSING",
            details={"missing": missing[:20], "missing_count": len(missing)},
        )


def detect_flips(expert_before: dict[str, str], system_after: dict[str, bool]) -> list[dict]:
    """이전(전문가)과 이후(시스템)가 갈린 시나리오를 찾는다.

    Args:
        expert_before: scenario_id → "pass"/"fail" (M2 측정의 전문가 판정)
        system_after: scenario_id → 통과 여부 (best 조합의 terra 판정)
    """
    _validate_coverage(expert_before, system_after)
    flips: list[dict] = []
    for scenario_id in sorted(system_after):
        before_pass = expert_before[scenario_id] == "pass"
        after_pass = bool(system_after[scenario_id])
        if before_pass == after_pass:
            continue
        flips.append(
            {
                "scenario_id": scenario_id,
                "direction": "fail_to_pass" if after_pass else "pass_to_fail",
                "system_verdict": "pass" if after_pass else "fail",
                "expert_verdict": None,
            }
        )
    return flips


def finalize_fail_counts(
    expert_before: dict[str, str],
    system_after: dict[str, bool],
    review_verdicts: dict[str, str],
) -> dict:
    """재검토를 반영한 최종 실패 건수를 확정한다.

    최종 판정: 뒤집힌 건 = 전문가 재검토 값, 일치한 건 = 시스템 판정 확정.
    반환: {baseline_fail_count, final_fail_count} — kolas_metrics.calculate_improvement의 입력.
    """
    flips = detect_flips(expert_before, system_after)
    flip_ids = {f["scenario_id"] for f in flips}

    extra = sorted(set(review_verdicts) - flip_ids)
    if extra:
        raise OptimizationError(
            message="뒤집히지 않은 건에 재검토 판정이 있습니다 — 판정 대상은 뒤집힌 건뿐입니다",
            error_code="KOLAS_REVIEW_VERDICT_NOT_FLIP",
            details={"extra": extra[:20]},
        )
    undecided = sorted(flip_ids - set(review_verdicts))
    if undecided:
        raise OptimizationError(
            message=f"재검토가 끝나지 않은 뒤집힘이 {len(undecided)}건 있습니다",
            error_code="KOLAS_REVIEW_INCOMPLETE",
            details={"undecided": undecided[:20]},
        )

    baseline_fail_count = sum(1 for sid in system_after if expert_before[sid] == "fail")
    final_fail_count = 0
    for scenario_id in system_after:
        if scenario_id in flip_ids:
            final_pass = review_verdicts[scenario_id] == "pass"
        else:
            final_pass = bool(system_after[scenario_id])
        if not final_pass:
            final_fail_count += 1

    return {"baseline_fail_count": baseline_fail_count, "final_fail_count": final_fail_count}
