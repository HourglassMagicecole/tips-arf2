"""EvaluationRunRecord ORM 모델 단위 테스트.

EvaluationRunRecord 인스턴스 구조, 필수 필드, FK, 기본값, JSONB 타입,
TimestampMixin 상속, __repr__를 검증한다.
"""

from sqlalchemy import inspect as sa_inspect

from core.models.base import Base, TimestampMixin
from core.models.evaluation_run import EvaluationRunRecord


class TestEvaluationRunRecordStructure:
    """EvaluationRunRecord ORM 모델 구조 검증."""

    def test_tablename(self) -> None:
        """__tablename__ == 'evaluation_runs'."""
        assert EvaluationRunRecord.__tablename__ == "evaluation_runs"

    def test_inherits_base(self) -> None:
        """Base를 상속한다."""
        assert issubclass(EvaluationRunRecord, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """TimestampMixin을 상속한다."""
        assert issubclass(EvaluationRunRecord, TimestampMixin)

    def test_has_id(self) -> None:
        """id 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "id")

    def test_has_experiment_id(self) -> None:
        """experiment_id 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "experiment_id")

    def test_has_suite_id(self) -> None:
        """suite_id 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "suite_id")

    def test_has_agent_endpoint(self) -> None:
        """agent_endpoint 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "agent_endpoint")

    def test_has_status(self) -> None:
        """status 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "status")

    def test_has_aggregate_metrics(self) -> None:
        """aggregate_metrics 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "aggregate_metrics")

    def test_has_total_cases(self) -> None:
        """total_cases 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "total_cases")

    def test_has_passed_cases(self) -> None:
        """passed_cases 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "passed_cases")

    def test_has_security_findings_count(self) -> None:
        """security_findings_count 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "security_findings_count")

    def test_has_artifact_path(self) -> None:
        """artifact_path 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "artifact_path")

    def test_has_started_at(self) -> None:
        """started_at 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "started_at")

    def test_has_completed_at(self) -> None:
        """completed_at 컬럼 존재."""
        assert hasattr(EvaluationRunRecord, "completed_at")

    def test_has_created_at(self) -> None:
        """created_at 컬럼 존재 (TimestampMixin)."""
        assert hasattr(EvaluationRunRecord, "created_at")

    def test_has_updated_at(self) -> None:
        """updated_at 컬럼 존재 (TimestampMixin)."""
        assert hasattr(EvaluationRunRecord, "updated_at")


class TestEvaluationRunRecordFK:
    """EvaluationRunRecord FK 검증."""

    def test_experiment_id_is_fk(self) -> None:
        """experiment_id가 experiments.id FK를 가진다."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        exp_col = columns["experiment_id"]
        fks = list(exp_col.foreign_keys)
        assert len(fks) > 0
        assert "experiments.id" in str(fks[0].target_fullname)

    def test_suite_id_is_fk(self) -> None:
        """suite_id가 test_suites.id FK를 가진다."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        suite_col = columns["suite_id"]
        fks = list(suite_col.foreign_keys)
        assert len(fks) > 0
        assert "test_suites.id" in str(fks[0].target_fullname)

    def test_experiment_id_not_nullable(self) -> None:
        """experiment_id는 nullable=False."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["experiment_id"].nullable is False

    def test_suite_id_not_nullable(self) -> None:
        """suite_id는 nullable=False."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["suite_id"].nullable is False

    def test_has_experiment_relationship(self) -> None:
        """experiment relationship이 정의되어 있다."""
        assert hasattr(EvaluationRunRecord, "experiment")

    def test_has_test_suite_relationship(self) -> None:
        """test_suite relationship이 정의되어 있다."""
        assert hasattr(EvaluationRunRecord, "test_suite")


class TestEvaluationRunRecordDefaults:
    """EvaluationRunRecord 기본값 검증."""

    def test_status_default_pending(self) -> None:
        """status 기본값은 'pending'."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        status_col = columns["status"]
        assert status_col.default is not None
        assert status_col.default.arg == "pending"

    def test_total_cases_default_zero(self) -> None:
        """total_cases 기본값은 0."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col = columns["total_cases"]
        assert col.default is not None
        assert col.default.arg == 0

    def test_passed_cases_default_zero(self) -> None:
        """passed_cases 기본값은 0."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col = columns["passed_cases"]
        assert col.default is not None
        assert col.default.arg == 0

    def test_security_findings_count_default_zero(self) -> None:
        """security_findings_count 기본값은 0."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col = columns["security_findings_count"]
        assert col.default is not None
        assert col.default.arg == 0


class TestEvaluationRunRecordNullable:
    """EvaluationRunRecord nullable 필드 검증."""

    def test_aggregate_metrics_nullable(self) -> None:
        """aggregate_metrics는 nullable."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["aggregate_metrics"].nullable is True

    def test_artifact_path_nullable(self) -> None:
        """artifact_path는 nullable."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["artifact_path"].nullable is True

    def test_started_at_nullable(self) -> None:
        """started_at는 nullable."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["started_at"].nullable is True

    def test_completed_at_nullable(self) -> None:
        """completed_at는 nullable."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["completed_at"].nullable is True

    def test_agent_endpoint_not_nullable(self) -> None:
        """agent_endpoint는 nullable=False."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["agent_endpoint"].nullable is False


class TestEvaluationRunRecordColumnTypes:
    """EvaluationRunRecord 컬럼 타입 검증."""

    def test_aggregate_metrics_is_jsonb(self) -> None:
        """aggregate_metrics 컬럼이 JSONB 타입이다."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col_type = str(columns["aggregate_metrics"].type)
        assert "JSON" in col_type.upper()

    def test_started_at_has_timezone(self) -> None:
        """started_at은 DateTime(timezone=True)."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col = columns["started_at"]
        assert col.type.timezone is True

    def test_completed_at_has_timezone(self) -> None:
        """completed_at은 DateTime(timezone=True)."""
        mapper = sa_inspect(EvaluationRunRecord)
        columns = {c.name: c for c in mapper.columns}
        col = columns["completed_at"]
        assert col.type.timezone is True


class TestEvaluationRunRecordRepr:
    """EvaluationRunRecord __repr__ 검증."""

    def test_has_custom_repr(self) -> None:
        """__repr__ 메서드가 커스텀으로 정의되어 있다."""
        assert EvaluationRunRecord.__repr__ is not object.__repr__


class TestEvaluationRunRecordReexport:
    """core/models/__init__.py에서 re-export 검증."""

    def test_importable_from_init(self) -> None:
        """core.models에서 EvaluationRunRecord를 import할 수 있다."""
        from core.models import EvaluationRunRecord as Imported

        assert Imported is EvaluationRunRecord
