"""TestSuiteRecord ORM 모델 단위 테스트.

TestSuiteRecord 인스턴스 생성, 필수 필드, FK 타입, TimestampMixin 상속을 검증한다.
"""


from sqlalchemy import inspect as sa_inspect

from core.models.base import Base, TimestampMixin
from core.models.test_suite import TestSuiteRecord


class TestTestSuiteRecordStructure:
    """TestSuiteRecord ORM 모델 구조 검증."""

    def test_tablename(self) -> None:
        """__tablename__ == 'test_suites'."""
        assert TestSuiteRecord.__tablename__ == "test_suites"

    def test_inherits_base(self) -> None:
        """Base를 상속한다."""
        assert issubclass(TestSuiteRecord, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """TimestampMixin을 상속한다."""
        assert issubclass(TestSuiteRecord, TimestampMixin)

    def test_has_id(self) -> None:
        """id 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "id")

    def test_has_experiment_id(self) -> None:
        """experiment_id 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "experiment_id")

    def test_has_name(self) -> None:
        """name 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "name")

    def test_has_total_cases(self) -> None:
        """total_cases 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "total_cases")

    def test_has_artifact_path(self) -> None:
        """artifact_path 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "artifact_path")

    def test_has_created_at(self) -> None:
        """created_at 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "created_at")

    def test_has_updated_at(self) -> None:
        """updated_at 컬럼 존재."""
        assert hasattr(TestSuiteRecord, "updated_at")


class TestTestSuiteRecordFK:
    """TestSuiteRecord FK 및 인덱스 검증."""

    def test_experiment_id_is_fk(self) -> None:
        """experiment_id가 experiments.id FK를 가진다."""
        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        exp_col = columns["experiment_id"]
        fks = list(exp_col.foreign_keys)
        assert len(fks) > 0
        assert "experiments.id" in str(fks[0].target_fullname)

    def test_experiment_id_indexed(self) -> None:
        """experiment_id에 인덱스가 설정되어 있다."""
        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["experiment_id"].index is True

    def test_experiment_id_not_nullable(self) -> None:
        """experiment_id는 nullable=False."""
        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        assert columns["experiment_id"].nullable is False

    def test_has_experiment_relationship(self) -> None:
        """experiment relationship이 정의되어 있다."""
        assert hasattr(TestSuiteRecord, "experiment")


class TestTestSuiteRecordRepr:
    """TestSuiteRecord __repr__ 검증."""

    def test_has_custom_repr(self) -> None:
        """__repr__ 메서드가 커스텀으로 정의되어 있다."""
        assert TestSuiteRecord.__repr__ is not object.__repr__
