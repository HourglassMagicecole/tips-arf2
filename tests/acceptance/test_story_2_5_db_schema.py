"""Story 2.5 인수 테스트 — AC-2: test_suites DB 테이블 생성.

AC-2: test_suites 테이블(id, experiment_id FK, name, total_cases, artifact_path, created_at)이
      Alembic 마이그레이션으로 생성된다.

Tests verify:
  - TestSuiteRecord ORM 모델 인스턴스 생성
  - 필수 필드 확인 (id, experiment_id, name, total_cases, artifact_path)
  - FK 타입 검증 (experiment_id → experiments.id)
  - TimestampMixin 상속 확인 (created_at, updated_at)
  - __tablename__ == "test_suites"
  - experiment_id 인덱스 확인

Mock usage: 없음. 모든 ORM 모델은 실제 객체 사용.
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-2: TestSuiteRecord ORM 모델 기본 구조
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TestSuiteRecordStructure:
    """AC-2: TestSuiteRecord ORM 모델 기본 구조.

    Given: 배치 생성에 필요한 DB 테이블이 없을 때
    When: test_suites 테이블을 생성하면
    Then: TestSuiteRecord ORM 모델이 올바른 구조를 가진다
    """

    def test_file_exists(self) -> None:
        """[P0] core/models/test_suite.py 파일 존재."""
        assert (PROJECT_ROOT / "core" / "models" / "test_suite.py").exists()

    def test_importable(self) -> None:
        """[P0] TestSuiteRecord import 가능."""
        from core.models.test_suite import TestSuiteRecord

        assert TestSuiteRecord is not None

    def test_is_class(self) -> None:
        """[P0] TestSuiteRecord는 클래스이다."""
        from core.models.test_suite import TestSuiteRecord

        assert inspect.isclass(TestSuiteRecord)

    def test_tablename(self) -> None:
        """[P0] __tablename__ == "test_suites"."""
        from core.models.test_suite import TestSuiteRecord

        assert TestSuiteRecord.__tablename__ == "test_suites"


# ==============================================================================
# AC-2: TimestampMixin 상속 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TimestampMixin:
    """AC-2: TestSuiteRecord가 TimestampMixin을 상속한다.

    Given: TestSuiteRecord가 정의될 때
    When: MRO(Method Resolution Order)를 확인하면
    Then: TimestampMixin과 Base를 상속하고 id, created_at, updated_at이 존재한다
    """

    def test_inherits_timestamp_mixin(self) -> None:
        """[P0] TimestampMixin을 상속한다."""
        from core.models.base import TimestampMixin
        from core.models.test_suite import TestSuiteRecord

        assert issubclass(TestSuiteRecord, TimestampMixin)

    def test_inherits_base(self) -> None:
        """[P0] Base를 상속한다."""
        from core.models.base import Base
        from core.models.test_suite import TestSuiteRecord

        assert issubclass(TestSuiteRecord, Base)

    def test_has_id_column(self) -> None:
        """[P0] id 컬럼 존재 (UUID PK, TimestampMixin 상속)."""
        from core.models.test_suite import TestSuiteRecord

        mapper = inspect.getmembers(TestSuiteRecord)
        column_names = [name for name, _ in mapper if not name.startswith("_") and name != "metadata"]
        assert "id" in column_names or hasattr(TestSuiteRecord, "id")

    def test_has_created_at_column(self) -> None:
        """[P0] created_at 컬럼 존재 (TimestampMixin 상속)."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "created_at")

    def test_has_updated_at_column(self) -> None:
        """[P0] updated_at 컬럼 존재 (TimestampMixin 상속)."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "updated_at")


# ==============================================================================
# AC-2: 필수 필드 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RequiredFields:
    """AC-2: TestSuiteRecord 필수 필드 검증.

    Given: TestSuiteRecord ORM 모델이 정의될 때
    When: 테이블 컬럼을 확인하면
    Then: experiment_id, name, total_cases, artifact_path 필드가 존재한다
    """

    def test_has_experiment_id(self) -> None:
        """[P0] experiment_id 필드 존재."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "experiment_id")

    def test_has_name(self) -> None:
        """[P0] name 필드 존재."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "name")

    def test_has_total_cases(self) -> None:
        """[P0] total_cases 필드 존재."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "total_cases")

    def test_has_artifact_path(self) -> None:
        """[P0] artifact_path 필드 존재."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "artifact_path")


# ==============================================================================
# AC-2: FK 관계 및 인덱스 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ForeignKeyAndIndex:
    """AC-2: experiment_id FK 및 인덱스 검증.

    Given: TestSuiteRecord에 experiment_id FK가 있을 때
    When: FK 제약과 인덱스를 확인하면
    Then: experiments.id를 참조하고 인덱스가 설정되어 있다
    """

    def test_experiment_id_is_foreign_key(self) -> None:
        """[P0] experiment_id가 experiments.id FK를 가진다."""
        from sqlalchemy import inspect as sa_inspect

        from core.models.test_suite import TestSuiteRecord

        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        exp_col = columns.get("experiment_id")
        assert exp_col is not None
        # FK가 설정되어 있는지 확인
        fks = list(exp_col.foreign_keys)
        assert len(fks) > 0
        fk_target = str(fks[0].target_fullname)
        assert "experiments.id" in fk_target

    def test_experiment_id_has_index(self) -> None:
        """[P0] experiment_id에 인덱스가 설정되어 있다."""
        from sqlalchemy import inspect as sa_inspect

        from core.models.test_suite import TestSuiteRecord

        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        exp_col = columns.get("experiment_id")
        assert exp_col is not None
        assert exp_col.index is True

    def test_has_experiment_relationship(self) -> None:
        """[P1] experiment relationship이 정의되어 있다."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "experiment")

    def test_experiment_id_not_nullable(self) -> None:
        """[P0] experiment_id는 nullable=False이다."""
        from sqlalchemy import inspect as sa_inspect

        from core.models.test_suite import TestSuiteRecord

        mapper = sa_inspect(TestSuiteRecord)
        columns = {c.name: c for c in mapper.columns}
        exp_col = columns.get("experiment_id")
        assert exp_col is not None
        assert exp_col.nullable is False


# ==============================================================================
# AC-2: __repr__ 메서드
# ==============================================================================


@pytest.mark.acceptance
class TestAC2Repr:
    """AC-2: TestSuiteRecord __repr__ 검증."""

    def test_has_repr(self) -> None:
        """[P1] __repr__ 메서드가 정의되어 있다."""
        from core.models.test_suite import TestSuiteRecord

        assert hasattr(TestSuiteRecord, "__repr__")
        # 기본 object.__repr__이 아닌 커스텀인지 확인
        assert TestSuiteRecord.__repr__ is not object.__repr__


# ==============================================================================
# AC-2: core/models/__init__.py re-export
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ModelsInit:
    """AC-2: TestSuiteRecord가 core.models에서 re-export된다."""

    def test_exported_from_models_init(self) -> None:
        """[P0] core.models에서 TestSuiteRecord import 가능."""
        from core.models import TestSuiteRecord

        assert inspect.isclass(TestSuiteRecord)

    def test_in_all(self) -> None:
        """[P0] core/models/__init__.py의 __all__에 포함."""
        import core.models

        assert "TestSuiteRecord" in core.models.__all__
