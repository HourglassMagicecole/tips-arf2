"""OptimizationRunRecord — KOLAS 측정 필드 존재 검증 (PLAN_m3-kolas-redesign.md §8)."""

from core.models.optimization_run import OptimizationRunRecord

KOLAS_FIELDS = (
    "category",
    "track",
    "config_json",
    "baseline_fail_count",
    "final_fail_count",
    "improvement_basis",
    "meets_improvement_target",
    "avg_trial_seconds",
    "meets_speed_target",
    "flip_review",
)


def test_kolas_measurement_fields_exist():
    columns = OptimizationRunRecord.__table__.columns
    missing = [name for name in KOLAS_FIELDS if name not in columns]
    assert not missing, f"누락된 KOLAS 필드: {missing}"


def test_kolas_fields_are_nullable():
    """기존 행·기존 흐름과의 호환: 전부 nullable이어야 한다."""
    columns = OptimizationRunRecord.__table__.columns
    not_nullable = [name for name in KOLAS_FIELDS if name in columns and not columns[name].nullable]
    assert not not_nullable, f"nullable이 아닌 KOLAS 필드: {not_nullable}"
