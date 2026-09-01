"""M3LlmTrialRecord — LLM 트랙 조합별 결과 저장 (PLAN_m3-kolas-stage3.md Task E)."""

from core.models.m3_llm_trial import M3LlmTrialRecord

REQUIRED_FIELDS = ("optimization_run_id", "combo_index", "combo_config", "status")
NULLABLE_FIELDS = ("pass_count", "fail_count", "duration_seconds", "verdicts", "error_message")


def test_fields_exist():
    columns = M3LlmTrialRecord.__table__.columns
    missing = [name for name in REQUIRED_FIELDS + NULLABLE_FIELDS if name not in columns]
    assert not missing, f"누락된 필드: {missing}"


def test_result_fields_are_nullable():
    """실패한 조합도 행이 남아야 한다 — 결과 칸은 nullable."""
    columns = M3LlmTrialRecord.__table__.columns
    not_nullable = [name for name in NULLABLE_FIELDS if not columns[name].nullable]
    assert not not_nullable, f"nullable이 아닌 결과 필드: {not_nullable}"


def test_cascade_on_run_delete():
    fk = next(iter(M3LlmTrialRecord.__table__.columns["optimization_run_id"].foreign_keys))
    assert fk.ondelete == "CASCADE"
