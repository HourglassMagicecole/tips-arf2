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


def baseline_delta(expert_before: dict[str, str], verdicts: list[dict]) -> dict:
    """조합 1건의 기준(M2 전문가 판정) 대비 변화 — 전 조합에 미리 펼쳐 보는 뒤집힘 요약.

    전문가 판정이 없는 시나리오는 세지 않는다 (재검토와 달리 관대 — 조회용).
    """
    improved = regressed = 0
    for v in verdicts:
        before = expert_before.get(v.get("scenario_id"))
        if before is None:
            continue
        after_pass = bool(v.get("passed"))
        if before == "fail" and after_pass:
            improved += 1
        elif before == "pass" and not after_pass:
            regressed += 1
    return {"improved": improved, "regressed": regressed, "net": improved - regressed}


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
    반환: {baseline_fail_count, final_fail_count} — kolas_metrics.calculate_improvement의 입력 —
    그리고 재검토 불일치(PLAN §5 [5] 안전판): scenario_count(판이 채점한 문항 수), flip_count,
    overridden_count(뒤집힘 중 전문가가 시스템과 반대로 판정한 수), review_mismatch_rate
    (= overridden ÷ scenario_count, M2 Loss와 같은 꼴·같은 0.1 기준선). 뒤집히지 않은 건은
    전문가가 안 봤으므로 이 값은 실제 불일치율의 아래쪽 어림값이다.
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

    overridden = sum(1 for f in flips if review_verdicts[f["scenario_id"]] != f["system_verdict"])
    scenario_count = len(system_after)
    return {
        "baseline_fail_count": baseline_fail_count,
        "final_fail_count": final_fail_count,
        "scenario_count": scenario_count,
        "flip_count": len(flips),
        "overridden_count": overridden,
        "review_mismatch_rate": round(overridden / scenario_count, 4) if scenario_count else None,
    }


# ── 추천 판정 (전문가 재검토 보조) ─────────────────────────────────────────────
# 추천은 확정이 아니다 — 사람이 승인·수정해야 expert_verdict가 된다. 추천 모델은
# 평가 대상(luna)·채점기(terra)와 다른 제3 모델(sol)로 두어 성향 공유를 끊는다.

RECOMMEND_SYSTEM_PROMPT = (
    "당신은 AI 평가의 재검토 전문가다. 이전(사람 전문가)과 이후(시스템 채점기) 판정이 "
    "갈린 건 하나를 보고, 판정 기준만을 근거로 응답의 통과/실패를 추천한다.\n"
    "규칙:\n"
    "1. 판정 기준 문장에 명시된 조건만 적용한다. 기준에 없는 잣대를 만들지 않는다.\n"
    "2. 시스템 판정 사유는 참고만 하고, 응답 원문을 기준과 직접 대조해 독립적으로 판단한다.\n"
    '3. 출력은 JSON 하나만: {"verdict": "pass" 또는 "fail", "rationale": 한 문장 근거}'
)


def build_recommendation_prompt(item: dict) -> str:
    """뒤집힘 1건을 추천용 입력으로 편다."""
    direction = (
        "전문가는 실패, 시스템은 통과 (개선 후보)"
        if item.get("direction") == "fail_to_pass"
        else "전문가는 통과, 시스템은 실패 (퇴행 후보)"
    )
    return "\n".join(
        [
            f"뒤집힘 방향: {direction}",
            f"질의: {item.get('query') or ''}",
            f"판정 기준: {item.get('criteria') or ''}",
            f"응답: {item.get('answer') or ''}",
            f"시스템 판정 사유(참고): {item.get('system_reason') or ''}",
            "",
            "판정 기준에 따라 이 응답의 통과/실패를 추천하라. JSON 하나만 출력하라.",
        ]
    )


def parse_recommendation(text: str) -> dict:
    """본문에서 첫 JSON 객체를 꺼내 verdict/rationale을 검증한다."""
    import json
    import re

    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(value, dict) and value.get("verdict") in ("pass", "fail"):
            return {"verdict": value["verdict"], "rationale": str(value.get("rationale") or "")}
    raise OptimizationError(
        message="추천 판정 응답에서 유효한 JSON을 찾지 못했습니다",
        error_code="KOLAS_REVIEW_RECOMMEND_PARSE",
        details={"text_head": text[:200]},
    )
