"""KOLAS 측정용 ORM 모델 단위 테스트.

구조 검증에 더해 불변식을 검사한다. 이 테이블들은 인증 심사에 제출하는 증적을
담으므로, 미판정 표현·재채점 덮어쓰기·증적 보호가 DB 차원에서 강제돼야 한다.
"""

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from core.models.base import Base, TimestampMixin
from core.models.kolas import (
    KOLAS_DATASET_STATUSES,
    KOLAS_MEASUREMENT_STATUSES,
    KOLAS_REVIEW_STATUSES,
    KOLAS_VERDICTS,
    KolasDataset,
    KolasMeasurement,
    KolasMeasurementItem,
    KolasScenario,
)

ALL_MODELS = (KolasDataset, KolasScenario, KolasMeasurement, KolasMeasurementItem)


def _fk_ondelete(model, column_name: str) -> str | None:
    for fk in model.__table__.foreign_keys:
        if fk.parent.name == column_name:
            return fk.ondelete
    raise AssertionError(f"{model.__name__}에 {column_name} FK가 없다")


def _unique_column_sets(model) -> list[set[str]]:
    return [
        {c.name for c in constraint.columns}
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]


class TestTableNames:
    def test_table_names(self) -> None:
        assert KolasDataset.__tablename__ == "kolas_datasets"
        assert KolasScenario.__tablename__ == "kolas_scenarios"
        assert KolasMeasurement.__tablename__ == "kolas_measurements"
        assert KolasMeasurementItem.__tablename__ == "kolas_measurement_items"

    def test_all_inherit_base_and_timestamp_mixin(self) -> None:
        for model in ALL_MODELS:
            assert issubclass(model, Base), model.__name__
            assert issubclass(model, TimestampMixin), model.__name__


class TestKolasDataset:
    def test_has_columns(self) -> None:
        for name in ("name", "version", "status"):
            assert name in KolasDataset.__table__.columns

    def test_name_and_version_are_unique_together(self) -> None:
        assert {"name", "version"} in _unique_column_sets(KolasDataset)

    def test_status_values(self) -> None:
        assert KOLAS_DATASET_STATUSES == ("draft", "reviewed", "confirmed")


class TestKolasScenario:
    def test_has_columns(self) -> None:
        for name in (
            "dataset_id",
            "scenario_id",
            "category",
            "sub_category",
            "query",
            "context",
            "system_prompt",
            "expected_answer",
            "assertions",
            "security_mode",
            "review_status",
            "review_note",
        ):
            assert name in KolasScenario.__table__.columns, name

    def test_assertions_is_jsonb(self) -> None:
        """JSON이면 조회·집계가 안 된다 -- 설계 7장이 기존 테이블을 물린 이유다."""
        assert isinstance(KolasScenario.__table__.columns["assertions"].type, JSONB)

    def test_scenario_id_is_unique_within_dataset(self) -> None:
        assert {"dataset_id", "scenario_id"} in _unique_column_sets(KolasScenario)

    def test_dataset_deletion_cascades(self) -> None:
        """시나리오는 데이터셋의 일부다."""
        assert _fk_ondelete(KolasScenario, "dataset_id") == "CASCADE"

    def test_review_status_values(self) -> None:
        assert KOLAS_REVIEW_STATUSES == ("pending", "approved", "rejected")


class TestKolasMeasurement:
    def test_has_columns(self) -> None:
        for name in (
            "dataset_id",
            "status",
            "started_at",
            "completed_at",
            "total_ms",
            "llm_api_ms",
            "framework_ms",
            "verdict_completed",
            "total_scenarios",
            "loss_overall",
            "loss_by_category",
            "config_json",
        ):
            assert name in KolasMeasurement.__table__.columns, name

    def test_dataset_with_measurements_cannot_be_deleted(self) -> None:
        """측정 증적이 남은 데이터셋이 사라지면 검산이 불가능해진다."""
        assert _fk_ondelete(KolasMeasurement, "dataset_id") == "RESTRICT"

    def test_loss_is_nullable_until_computed(self) -> None:
        """500건이 전부 판정되기 전에는 Loss를 산출할 수 없다."""
        assert KolasMeasurement.__table__.columns["loss_overall"].nullable is True

    def test_status_values(self) -> None:
        assert KOLAS_MEASUREMENT_STATUSES == (
            "pending",
            "collecting",
            "awaiting_verdict",
            "scoring",
            "completed",
            "failed",
        )


class TestKolasMeasurementItem:
    def test_has_columns(self) -> None:
        for name in (
            "measurement_id",
            "scenario_id",
            "agent_response",
            "retrieved_contexts",
            "expert_verdict",
            "verdict_at",
            "system_verdict",
            "score",
            "threshold",
            "total_ms",
            "llm_api_ms",
            "framework_ms",
            "agent_ms",
            "raw_result_json",
        ):
            assert name in KolasMeasurementItem.__table__.columns, name

    def test_expert_verdict_is_nullable(self) -> None:
        """null이 곧 미판정이다. 기본값을 주면 검토를 건너뛰어도 Loss가 0으로 나온다."""
        assert KolasMeasurementItem.__table__.columns["expert_verdict"].nullable is True
        assert KolasMeasurementItem.__table__.columns["expert_verdict"].default is None

    def test_rescoring_overwrites_instead_of_appending(self) -> None:
        """(measurement_id, scenario_id) 유니크가 "재채점은 덮어쓰기"를 강제한다."""
        assert {"measurement_id", "scenario_id"} in _unique_column_sets(KolasMeasurementItem)

    def test_measurement_deletion_cascades(self) -> None:
        assert _fk_ondelete(KolasMeasurementItem, "measurement_id") == "CASCADE"

    def test_scenario_referenced_by_evidence_cannot_be_deleted(self) -> None:
        assert _fk_ondelete(KolasMeasurementItem, "scenario_id") == "RESTRICT"

    def test_timing_columns_support_the_audit_identity(self) -> None:
        """심사관 검산식: total_ms - llm_api_ms - agent_ms = framework_ms."""
        columns = KolasMeasurementItem.__table__.columns
        for name in ("total_ms", "llm_api_ms", "framework_ms", "agent_ms"):
            assert columns[name].nullable is True, f"{name}은 수집 전 단계에서 비어 있을 수 있다"

    def test_verdict_values(self) -> None:
        assert KOLAS_VERDICTS == ("pass", "fail")


class TestModelsAreRegistered:
    def test_tables_are_in_metadata(self) -> None:
        """마이그레이션 autogenerate와 테스트 DB 생성이 이 등록에 의존한다."""
        for model in ALL_MODELS:
            assert model.__tablename__ in Base.metadata.tables

    def test_exported_from_models_package(self) -> None:
        import core.models as models_pkg

        for name in ("KolasDataset", "KolasScenario", "KolasMeasurement", "KolasMeasurementItem"):
            assert hasattr(models_pkg, name), name
