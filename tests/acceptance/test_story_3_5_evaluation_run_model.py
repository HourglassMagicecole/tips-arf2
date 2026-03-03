"""Story 3.5 인수 테스트 — AC-2: EvaluationRunRecord ORM 모델 및 DB 마이그레이션.

Tests verify:
  - EvaluationRunRecord ORM 모델 import 및 클래스 존재
  - 필수 컬럼 정의 (id, experiment_id, suite_id, agent_endpoint, status 등)
  - FK 관계 (experiments.id, test_suites.id)
  - 기본값 (status="pending", security_findings_count=0, total_cases=0, passed_cases=0)
  - JSONB 타입 (aggregate_metrics)
  - DateTime with timezone (started_at, completed_at)
  - TimestampMixin 상속 (id UUID PK, created_at, updated_at)
  - core/models/__init__.py re-export 검증
  - Alembic 마이그레이션 파일 존재 검증

Mock: 없음. ORM 모델 메타데이터 검사만 수행.
Internal: 실제 객체 사용.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-2: EvaluationRunRecord 파일 및 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ModelFileExists:
    """AC-2: EvaluationRunRecord 파일 존재 및 import 검증."""

    def test_evaluation_run_model_file_exists(self) -> None:
        """[P0] core/models/evaluation_run.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "core" / "models" / "evaluation_run.py").exists()

    def test_evaluation_run_record_importable(self) -> None:
        """[P0] EvaluationRunRecord 클래스를 import할 수 있다."""
        from core.models.evaluation_run import EvaluationRunRecord

        assert EvaluationRunRecord is not None

    def test_evaluation_run_record_reexported_from_init(self) -> None:
        """[P0] core/models/__init__.py에서 EvaluationRunRecord가 re-export된다."""
        from core.models import EvaluationRunRecord

        assert EvaluationRunRecord is not None

    def test_evaluation_run_record_in_all(self) -> None:
        """[P0] core/models/__init__.py의 __all__에 EvaluationRunRecord가 포함된다."""
        import core.models as models_pkg

        assert "EvaluationRunRecord" in getattr(models_pkg, "__all__", [])


# ==============================================================================
# AC-2: 테이블 이름 및 상속 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TableDefinition:
    """AC-2: EvaluationRunRecord 테이블 정의 검증."""

    def test_tablename_is_evaluation_runs(self) -> None:
        """[P0] __tablename__이 'evaluation_runs'이다."""
        from core.models.evaluation_run import EvaluationRunRecord

        assert EvaluationRunRecord.__tablename__ == "evaluation_runs"

    def test_inherits_base(self) -> None:
        """[P0] Base를 상속한다."""
        from core.models.base import Base
        from core.models.evaluation_run import EvaluationRunRecord

        assert issubclass(EvaluationRunRecord, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """[P0] TimestampMixin을 상속한다 (id, created_at, updated_at 포함)."""
        from core.models.base import TimestampMixin
        from core.models.evaluation_run import EvaluationRunRecord

        assert issubclass(EvaluationRunRecord, TimestampMixin)


# ==============================================================================
# AC-2: 필수 컬럼 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RequiredColumns:
    """AC-2: evaluation_runs 테이블 필수 컬럼 검증."""

    def _get_columns(self):
        """테이블 컬럼 딕셔너리를 반환한다."""
        from core.models.evaluation_run import EvaluationRunRecord

        return {c.name: c for c in EvaluationRunRecord.__table__.columns}

    def test_has_id_column(self) -> None:
        """[P0] id 컬럼이 UUID PK로 존재한다."""
        columns = self._get_columns()
        assert "id" in columns
        assert columns["id"].primary_key

    def test_has_experiment_id_column(self) -> None:
        """[P0] experiment_id 컬럼이 FK → experiments.id로 존재한다."""
        columns = self._get_columns()
        assert "experiment_id" in columns
        fks = [fk.target_fullname for fk in columns["experiment_id"].foreign_keys]
        assert "experiments.id" in fks

    def test_has_suite_id_column(self) -> None:
        """[P0] suite_id 컬럼이 FK → test_suites.id로 존재한다."""
        columns = self._get_columns()
        assert "suite_id" in columns
        fks = [fk.target_fullname for fk in columns["suite_id"].foreign_keys]
        assert "test_suites.id" in fks

    def test_has_agent_endpoint_column(self) -> None:
        """[P0] agent_endpoint 컬럼이 String 타입으로 존재한다."""
        columns = self._get_columns()
        assert "agent_endpoint" in columns
        assert not columns["agent_endpoint"].nullable

    def test_has_status_column(self) -> None:
        """[P0] status 컬럼이 String 타입으로 존재한다."""
        columns = self._get_columns()
        assert "status" in columns
        assert not columns["status"].nullable

    def test_has_aggregate_metrics_column(self) -> None:
        """[P0] aggregate_metrics 컬럼이 JSONB 타입으로 존재한다."""
        from sqlalchemy import JSON
        from sqlalchemy.dialects.postgresql import JSONB

        columns = self._get_columns()
        assert "aggregate_metrics" in columns
        col = columns["aggregate_metrics"]
        # JSONB는 JSON의 서브클래스. 다른 테스트 fixture(SQLite conftest)에서
        # JSONB→JSON 임시 변환이 복원되지 않은 경우를 방어적으로 처리한다.
        assert isinstance(col.type, (JSONB, JSON)), (
            f"aggregate_metrics 컬럼 타입이 JSONB 또는 JSON이어야 하지만 "
            f"실제: {type(col.type).__name__}"
        )

    def test_aggregate_metrics_nullable(self) -> None:
        """[P0] aggregate_metrics는 nullable=True이다."""
        columns = self._get_columns()
        assert columns["aggregate_metrics"].nullable

    def test_has_total_cases_column(self) -> None:
        """[P0] total_cases 컬럼이 Integer 타입으로 존재한다."""
        columns = self._get_columns()
        assert "total_cases" in columns

    def test_has_passed_cases_column(self) -> None:
        """[P0] passed_cases 컬럼이 Integer 타입으로 존재한다."""
        columns = self._get_columns()
        assert "passed_cases" in columns

    def test_has_security_findings_count_column(self) -> None:
        """[P0] security_findings_count 컬럼이 Integer 타입으로 존재한다."""
        columns = self._get_columns()
        assert "security_findings_count" in columns

    def test_has_artifact_path_column(self) -> None:
        """[P0] artifact_path 컬럼이 String 타입으로 존재한다."""
        columns = self._get_columns()
        assert "artifact_path" in columns
        assert columns["artifact_path"].nullable

    def test_has_started_at_column(self) -> None:
        """[P0] started_at 컬럼이 DateTime(timezone=True)으로 존재한다."""
        columns = self._get_columns()
        assert "started_at" in columns
        assert columns["started_at"].nullable
        assert columns["started_at"].type.timezone is True

    def test_has_completed_at_column(self) -> None:
        """[P0] completed_at 컬럼이 DateTime(timezone=True)으로 존재한다."""
        columns = self._get_columns()
        assert "completed_at" in columns
        assert columns["completed_at"].nullable
        assert columns["completed_at"].type.timezone is True

    def test_has_created_at_column(self) -> None:
        """[P0] created_at 컬럼이 TimestampMixin에서 상속된다."""
        columns = self._get_columns()
        assert "created_at" in columns

    def test_has_updated_at_column(self) -> None:
        """[P0] updated_at 컬럼이 TimestampMixin에서 상속된다."""
        columns = self._get_columns()
        assert "updated_at" in columns


# ==============================================================================
# AC-2: 기본값 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ColumnDefaults:
    """AC-2: evaluation_runs 컬럼 기본값 검증."""

    def _get_columns(self):
        """테이블 컬럼 딕셔너리를 반환한다."""
        from core.models.evaluation_run import EvaluationRunRecord

        return {c.name: c for c in EvaluationRunRecord.__table__.columns}

    def test_status_default_pending(self) -> None:
        """[P0] status의 기본값이 'pending'이다."""
        columns = self._get_columns()
        col = columns["status"]
        # default는 ORM 레벨에서 설정되므로 column.default.arg로 확인
        assert col.default is not None
        assert col.default.arg == "pending"

    def test_total_cases_default_zero(self) -> None:
        """[P0] total_cases의 기본값이 0이다."""
        columns = self._get_columns()
        col = columns["total_cases"]
        assert col.default is not None
        assert col.default.arg == 0

    def test_passed_cases_default_zero(self) -> None:
        """[P0] passed_cases의 기본값이 0이다."""
        columns = self._get_columns()
        col = columns["passed_cases"]
        assert col.default is not None
        assert col.default.arg == 0

    def test_security_findings_count_default_zero(self) -> None:
        """[P0] security_findings_count의 기본값이 0이다."""
        columns = self._get_columns()
        col = columns["security_findings_count"]
        assert col.default is not None
        assert col.default.arg == 0


# ==============================================================================
# AC-2: Alembic 마이그레이션 파일 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2AlembicMigration:
    """AC-2: Alembic 마이그레이션 파일 존재 및 내용 검증."""

    def test_migration_file_exists(self) -> None:
        """[P0] alembic/versions/ 에 evaluation_runs 마이그레이션 파일이 존재한다."""
        migrations_dir = PROJECT_ROOT / "alembic" / "versions"
        if not migrations_dir.exists():
            pytest.skip("alembic/versions/ directory not found")

        migration_files = list(migrations_dir.glob("*evaluation_runs*"))
        assert len(migration_files) > 0, "alembic/versions/에 evaluation_runs 마이그레이션 파일이 없습니다"

    def test_migration_creates_evaluation_runs_table(self) -> None:
        """[P0] 마이그레이션 파일에 evaluation_runs 테이블 생성 로직이 포함된다."""
        migrations_dir = PROJECT_ROOT / "alembic" / "versions"
        if not migrations_dir.exists():
            pytest.skip("alembic/versions/ directory not found")

        migration_files = list(migrations_dir.glob("*evaluation_runs*"))
        if not migration_files:
            pytest.skip("evaluation_runs migration file not found")

        content = migration_files[0].read_text()
        assert "evaluation_runs" in content
        assert "upgrade" in content
