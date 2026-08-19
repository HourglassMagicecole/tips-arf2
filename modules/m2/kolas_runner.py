"""KOLAS 측정 러너.

설계 2.2의 순서를 그대로 따른다.

    [준비]   시나리오 생성 -> 전문가 검수 -> 데이터셋 확정
    [정답지] Agent 호출 -> 응답 수집 -> 전문가 판정
    [측정]   저장된 응답을 채점 -> 시스템 판정 + framework_ms
    [산출]   Loss = 전문가 판정 vs 시스템 판정 | 속도 = 1건당 평균

이 모듈은 DB를 다루지 않는다. 내부 스키마를 받아 내부 스키마를 돌려주고,
저장은 Celery 태스크가 맡는다 (app -> modules -> core 단방향 유지).
"""

from collections.abc import Sequence

from core.exceptions import EvaluationError
from modules.m2.kolas_schemas import (
    KOLAS_LOSS_TARGET,
    KOLAS_SPEED_TARGET_MS,
    CategoryLoss,
    LossReport,
    ScenarioOutcome,
    SpeedReport,
)


def compute_framework_ms(
    total_ms: float | None,
    llm_api_ms: float | None,
    provider_ms: float | None,
) -> float:
    """framework_ms = 전체 - LLM 호출 구간 - provider 지연 (설계 2.3).

    음수가 나오면 계측이 깨진 것이다. 0으로 뭉개면 지표가 조용히 거짓이 되므로
    예외를 던진다.
    """
    if total_ms is None or llm_api_ms is None or provider_ms is None:
        raise EvaluationError(
            message="framework_ms 계산에 필요한 시간 값이 비어 있습니다",
            error_code="KOLAS_TIMING_INVALID",
            details={"total_ms": total_ms, "llm_api_ms": llm_api_ms, "provider_ms": provider_ms},
        )

    framework_ms = total_ms - llm_api_ms - provider_ms
    if framework_ms < 0:
        raise EvaluationError(
            message=(
                f"framework_ms가 음수입니다 ({framework_ms:.3f}ms). "
                "LLM 구간 합집합이 전체 시간을 넘었다면 계측이 깨진 것입니다"
            ),
            error_code="KOLAS_TIMING_INVALID",
            details={"total_ms": total_ms, "llm_api_ms": llm_api_ms, "provider_ms": provider_ms},
        )
    return framework_ms


def compute_loss(outcomes: Sequence[ScenarioOutcome]) -> LossReport:
    """전문가 판정과 시스템 판정의 불일치율을 낸다.

    미판정이 한 건이라도 있으면 산출하지 않는다. 설계 2.2가 요구하는
    "미리 전문가가 평가한 동일 데이터" 조건이 깨지기 때문이다.
    """
    if not outcomes:
        raise EvaluationError(
            message="Loss를 산출할 시나리오가 없습니다",
            error_code="KOLAS_VERDICT_INCOMPLETE",
            details={"total": 0},
        )

    unreviewed = [o.scenario_id for o in outcomes if o.expert_verdict is None]
    if unreviewed:
        raise EvaluationError(
            message=f"전문가 미판정 시나리오가 {len(unreviewed)}건 남아 Loss를 산출할 수 없습니다",
            error_code="KOLAS_VERDICT_INCOMPLETE",
            details={"unreviewed_scenario_ids": unreviewed[:20], "unreviewed_count": len(unreviewed)},
        )

    unscored = [o.scenario_id for o in outcomes if o.system_verdict is None]
    if unscored:
        raise EvaluationError(
            message=f"시스템 미채점 시나리오가 {len(unscored)}건 남아 Loss를 산출할 수 없습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"unscored_scenario_ids": unscored[:20], "unscored_count": len(unscored)},
        )

    by_category: dict[str, CategoryLoss] = {}
    mismatched = 0
    for outcome in outcomes:
        is_mismatch = outcome.expert_verdict != outcome.system_verdict
        mismatched += int(is_mismatch)

        bucket = by_category.get(outcome.category)
        if bucket is None:
            bucket = CategoryLoss(category=outcome.category, total=0, mismatched=0, loss=0.0)
            by_category[outcome.category] = bucket
        bucket.total += 1
        bucket.mismatched += int(is_mismatch)

    for bucket in by_category.values():
        bucket.loss = bucket.mismatched / bucket.total

    total = len(outcomes)
    loss_overall = mismatched / total
    return LossReport(
        total=total,
        mismatched=mismatched,
        loss_overall=loss_overall,
        by_category=by_category,
        meets_target=loss_overall <= KOLAS_LOSS_TARGET,
    )


def summarize_speed(outcomes: Sequence[ScenarioOutcome]) -> SpeedReport:
    """채점 단계 framework_ms의 1건당 평균을 낸다.

    값이 빠진 건을 평균에서 제외하지 않는다. 제외하면 지표가 실제보다 좋아 보인다.
    """
    if not outcomes:
        raise EvaluationError(
            message="속도를 산출할 시나리오가 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"total": 0},
        )

    missing = [o.scenario_id for o in outcomes if o.framework_ms is None]
    if missing:
        raise EvaluationError(
            message=f"framework_ms가 없는 시나리오가 {len(missing)}건 있어 속도를 산출할 수 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"missing_scenario_ids": missing[:20], "missing_count": len(missing)},
        )

    total_framework_ms = sum(o.framework_ms for o in outcomes)
    average = total_framework_ms / len(outcomes)
    return SpeedReport(
        measured_scenarios=len(outcomes),
        total_framework_ms=total_framework_ms,
        average_framework_ms=average,
        meets_target=average < KOLAS_SPEED_TARGET_MS,
    )
