"""뒤집힘 재검토 — 이전(전문가) 대 이후(시스템) 판정의 대조와 최종 확정.

docs/plans/PLAN_m3-kolas-redesign.md §5 [4][5] (2026-09-10 한 방향으로 좁힘, 사용자 결정):
    - 뒤집힘 = 이전(M2 전문가 판정) fail, 이후(best 조합의 terra 판정) pass인 건만.
      전문가는 이것만 재검토하고, 기각(fail)만 할 수 있다 — 개선도의 상한은 시스템 값이고
      전문가는 내릴 수만 있다. 양방향이었을 때는 pass→fail을 pass로 되돌리는 것으로
      개선도를 인위적으로 올릴 수 있었다.
    - pass→fail(퇴행)은 재검토 없이 시스템 판정대로 실패로 센다. 채점기가 엄격해 생긴
      벌점도 그대로 안는다 — 보수적인 방향이라 5% 통과의 방어가 쉽다.
    - 재검토 불일치율 = 시스템이 개선이라 한 것 중 전문가가 기각한 비율 ÷ 문항 수.
      탐색이 채점기 버릇에 과적합했다면 정확히 여기서 드러난다.
    - 기준 집합은 판이 실제 시험한 시나리오(system_after의 키) — 판이 부분집합만
      돌렸다면 분모(이전 실패)도 같은 집합에서 센다 (이전/이후 같은 문제지 원칙).

사용 규칙: 외부 라이브러리 직접 import 금지 / 예외는 OptimizationError / modules/m2 금지.
"""

from __future__ import annotations

from datetime import datetime

from core.config import KST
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
    """재검토 대상 = 이전(전문가) fail → 이후(시스템) pass인 시나리오(개선 후보)만.

    pass→fail(퇴행)은 대상이 아니다 — 시스템 판정대로 실패로 확정된다.

    Args:
        expert_before: scenario_id → "pass"/"fail" (M2 측정의 전문가 판정)
        system_after: scenario_id → 통과 여부 (best 조합의 terra 판정)
    """
    _validate_coverage(expert_before, system_after)
    return [
        {
            "scenario_id": scenario_id,
            "direction": "fail_to_pass",
            "system_verdict": "pass",
            "expert_verdict": None,
        }
        for scenario_id in sorted(system_after)
        if expert_before[scenario_id] == "fail" and bool(system_after[scenario_id])
    ]


def finalize_fail_counts(
    expert_before: dict[str, str],
    system_after: dict[str, bool],
    review_verdicts: dict[str, str],
) -> dict:
    """재검토를 반영한 최종 실패 건수를 확정한다.

    최종 판정: fail→pass 건 = 전문가 재검토 값, 나머지(일치한 건·pass→fail 퇴행) = 시스템 판정 확정.
    전문가는 시스템이 pass라 한 것을 fail로 기각할 수만 있으므로 final_fail_count ≥ 시스템 실패 수다.
    반환: {baseline_fail_count, final_fail_count} — kolas_metrics.calculate_improvement의 입력 —
    그리고 재검토 불일치(PLAN §5 [5] 안전판): scenario_count(판이 채점한 문항 수), flip_count,
    overridden_count(개선 후보 중 전문가가 기각한 수 = 가짜 개선), review_mismatch_rate
    (= overridden ÷ scenario_count, M2 Loss와 같은 꼴·같은 0.1 기준선). 퇴행과 일치한 건은
    전문가가 안 봤으므로 이 값은 실제 불일치율의 아래쪽 어림값이다.
    """
    flips = detect_flips(expert_before, system_after)
    flip_ids = {f["scenario_id"] for f in flips}

    extra = sorted(set(review_verdicts) - flip_ids)
    if extra:
        raise OptimizationError(
            message="재검토 대상이 아닌 건에 판정이 있습니다 — 판정 대상은 fail→pass(개선 후보)뿐입니다",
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
    return "\n".join(
        [
            "뒤집힘 방향: 전문가는 실패, 시스템은 통과 (개선 후보)",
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


FLIP_CSV_FIELDS = [
    "optimization_run_id",
    "best_combo_index",
    "scenario_id",
    "M2 전문가 판정",
    "M3 시스템 판정",
    "방향",
    "재검토",
    "전문가 최종 판정",
    "결정 시각",
]


def flip_rows(expert_before: dict[str, str], system_after: dict[str, bool], review_items: list[dict]) -> list[dict]:
    """뒤집힌 건 CSV 행 — M2 전문가 판정과 best 조합의 M3 시스템 판정이 다른 시나리오 전부(09-17 업체 요청).

    실패→통과는 재검토 결과(전문가 최종 판정·결정 시각)를 붙이고, 통과→실패는 시스템대로 실패 확정이라
    최종 판정을 fail로 고정한다. run 식별 열(optimization_run_id·best_combo_index)은 호출자가 채운다.
    """
    decided = {item["scenario_id"]: item for item in review_items}
    rows = []
    for scenario_id in sorted(system_after):
        before = expert_before.get(scenario_id)
        after = "pass" if bool(system_after[scenario_id]) else "fail"
        if before is None or before == after:
            continue
        if after == "pass":
            item = decided.get(scenario_id, {})
            at = item.get("decided_at")
            row = {
                "방향": "실패→통과",
                "재검토": "대상",
                "전문가 최종 판정": item.get("expert_verdict") or "",
                "결정 시각": datetime.fromisoformat(at).astimezone(KST).isoformat(timespec="seconds") if at else "",
            }
        else:
            row = {"방향": "통과→실패", "재검토": "비대상(시스템 확정)", "전문가 최종 판정": "fail", "결정 시각": ""}
        rows.append({"scenario_id": scenario_id, "M2 전문가 판정": before, "M3 시스템 판정": after, **row})
    return rows
