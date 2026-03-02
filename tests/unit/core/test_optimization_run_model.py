"""OptimizationRunRecord ORM 모델 단위 테스트.

Task 1: OptimizationRunRecord ORM 모델 컬럼/FK/기본값/상속/repr 검증.

Mock: 없음 (ORM 모델 정의만 검증, DB 연결 불필요)
"""

from __future__ import annotations

import pytest

from core.models.base import Base, TimestampMixin
from core.models.optimization_run import OptimizationRunRecord


class TestOptimizationRunRecordDefinition:
    """Task 1.1: ORM 모델 존재 및 테이블 이름 검증."""

    def test_class_exists(self) -> None:
        """OptimizationRunRecord 클래스가 존재한다."""
        assert OptimizationRunRecord is not None

    def test_tablename(self) -> None:
        """__tablename__이 'optimization_runs'이다."""
        assert OptimizationRunRecord.__tablename__ == "optimization_runs"

    def test_inherits_base(self) -> None:
        """Base를 상속한다."""
        assert issubclass(OptimizationRunRecord, Base)

    def test_inherits_timestamp_mixin(self) -> None:
        """TimestampMixin을 상속한다."""
        assert issubclass(OptimizationRunRecord, TimestampMixin)


class TestOptimizationRunRecordColumns:
    """Task 1.1: 필수 컬럼 존재 검증."""

    @pytest.fixture
    def table(self):
        return OptimizationRunRecord.__table__

    def test_id_column(self, table) -> None:
        assert "id" in table.columns

    def test_experiment_id_column(self, table) -> None:
        assert "experiment_id" in table.columns

    def test_evaluation_run_id_column(self, table) -> None:
        assert "evaluation_run_id" in table.columns

    def test_status_column(self, table) -> None:
        assert "status" in table.columns

    def test_total_trials_column(self, table) -> None:
        assert "total_trials" in table.columns

    def test_best_trial_id_column(self, table) -> None:
        assert "best_trial_id" in table.columns

    def test_improvement_rate_column(self, table) -> None:
        assert "improvement_rate" in table.columns

    def test_best_config_column(self, table) -> None:
        assert "best_config" in table.columns
        col = table.columns["best_config"]
        assert "JSON" in str(col.type).upper()

    def test_weak_points_column(self, table) -> None:
        assert "weak_points" in table.columns
        col = table.columns["weak_points"]
        assert "JSON" in str(col.type).upper()

    def test_artifact_path_column(self, table) -> None:
        assert "artifact_path" in table.columns

    def test_started_at_column(self, table) -> None:
        assert "started_at" in table.columns

    def test_completed_at_column(self, table) -> None:
        assert "completed_at" in table.columns

    def test_created_at_column(self, table) -> None:
        assert "created_at" in table.columns

    def test_updated_at_column(self, table) -> None:
        assert "updated_at" in table.columns


class TestOptimizationRunRecordForeignKeys:
    """Task 1.1: FK 관계 검증."""

    def test_experiment_id_fk(self) -> None:
        col = OptimizationRunRecord.__table__.columns["experiment_id"]
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "experiments.id" in fk_targets

    def test_evaluation_run_id_fk(self) -> None:
        col = OptimizationRunRecord.__table__.columns["evaluation_run_id"]
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "evaluation_runs.id" in fk_targets

    def test_experiment_relationship(self) -> None:
        assert hasattr(OptimizationRunRecord, "experiment")

    def test_evaluation_run_relationship(self) -> None:
        assert hasattr(OptimizationRunRecord, "evaluation_run")


class TestOptimizationRunRecordDefaults:
    """Task 1.1: 기본값 검증."""

    def test_status_default_pending(self) -> None:
        col = OptimizationRunRecord.__table__.columns["status"]
        assert col.default is not None
        assert col.default.arg == "pending"

    def test_status_not_nullable(self) -> None:
        col = OptimizationRunRecord.__table__.columns["status"]
        assert col.nullable is False

    def test_experiment_id_not_nullable(self) -> None:
        col = OptimizationRunRecord.__table__.columns["experiment_id"]
        assert col.nullable is False

    def test_evaluation_run_id_not_nullable(self) -> None:
        col = OptimizationRunRecord.__table__.columns["evaluation_run_id"]
        assert col.nullable is False

    def test_total_trials_default_zero(self) -> None:
        col = OptimizationRunRecord.__table__.columns["total_trials"]
        assert col.default is not None
        assert col.default.arg == 0


class TestOptimizationRunRecordRepr:
    """Task 1.1: __repr__ 검증."""

    def test_repr_method_exists(self) -> None:
        assert hasattr(OptimizationRunRecord, "__repr__")
        assert callable(OptimizationRunRecord.__repr__)


class TestOptimizationRunRecordExport:
    """Task 1.3: core.models.__init__에서 export 검증."""

    def test_importable_from_models(self) -> None:
        from core.models import OptimizationRunRecord as Imported

        assert Imported is OptimizationRunRecord
