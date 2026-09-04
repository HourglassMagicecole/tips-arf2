"""KOLAS 기술목표 3 판정 — 개선도(3-2)와 처리 속도(3-1).

docs/plans/PLAN_m3-kolas-redesign.md §5·§6의 정의를 그대로 구현한다.
이전 실패는 M2 측정의 전문가 판정 fail 건수, 이후 실패는 결승(확정 판정 +
뒤집힘 전문가 재검토) 후의 최종 실패 건수다.

사용 규칙:
    - 외부 라이브러리 직접 import 금지
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

from core.exceptions import OptimizationError

# KOLAS 기술목표 3 목표치 (인증 기준서 3-1·3-2)
NFR_P06_IMPROVEMENT_TARGET_PCT = 5.0
NFR_P05_SPEED_TARGET_SECONDS = 180.0


def calculate_improvement(baseline_fail_count: int, final_fail_count: int) -> dict:
    """개선도 = (이전 실패 − 이후 실패) ÷ 이전 실패 × 100.

    분모는 전체 시나리오 수가 아니라 이전 실패 건수다 — "원래 틀리던 문제들 중
    몇 %를 고쳤나"를 잰다. 퇴행은 이후 실패에 순(net)으로 반영되어 있어야 한다.
    """
    if baseline_fail_count <= 0:
        raise OptimizationError(
            message="이전 실패 건수가 0이라 개선도를 정의할 수 없습니다",
            error_code="KOLAS_BASELINE_NO_FAILURES",
            details={"baseline_fail_count": baseline_fail_count},
        )
    if final_fail_count < 0:
        raise OptimizationError(
            message="이후 실패 건수가 음수입니다",
            error_code="KOLAS_FINAL_COUNT_INVALID",
            details={"final_fail_count": final_fail_count},
        )
    rate = (baseline_fail_count - final_fail_count) / baseline_fail_count * 100
    return {
        "improvement_rate": rate,
        "improvement_basis": "expert_baseline",
        "baseline_fail_count": baseline_fail_count,
        "final_fail_count": final_fail_count,
        "meets_improvement_target": rate >= NFR_P06_IMPROVEMENT_TARGET_PCT,
    }


def summarize_speed(trial_durations_seconds: list[float]) -> dict:
    """조합(Trial)별 소요시간 평균이 3분 미만인지 판정한다.

    소요시간은 조합 1건 시험(run_combination task)의 received~succeeded 구간이다.
    """
    if not trial_durations_seconds:
        raise OptimizationError(
            message="소요시간이 기록된 Trial이 없어 속도를 판정할 수 없습니다",
            error_code="KOLAS_SPEED_NO_TRIALS",
            details={},
        )
    avg = sum(trial_durations_seconds) / len(trial_durations_seconds)
    return {
        "avg_trial_seconds": avg,
        "trial_count": len(trial_durations_seconds),
        "meets_speed_target": avg < NFR_P05_SPEED_TARGET_SECONDS,
        "speed_target_seconds": NFR_P05_SPEED_TARGET_SECONDS,
    }
