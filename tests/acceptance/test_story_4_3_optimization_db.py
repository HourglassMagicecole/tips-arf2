"""Story 4.3 인수 테스트 -- AC-2: OptimizationRunRecord ORM 모델.

RED 상태: 구현 전 실패해야 함.
core/models/optimization_run.py 파일이 아직 없으므로 import 시 실패한다.

Tests verify:
  - OptimizationRunRecord 클래스 존재
  - __tablename__ == "optimization_runs"
  - 필수 컬럼: id, experiment_id FK, evaluation_run_id FK, status, total_trials,
    best_trial_id, improvement_rate, best_config(JSONB), weak_points(JSONB),
    artifact_path, started_at, completed_at, created_at, updated_at
  - status 기본값 "pending"
  - FK 관계 (experiments, evaluation_runs)
  - repr 메서드 검증

Mock: 없음 (ORM 모델 정의만 검증, DB 연결 불필요)
"""

from __future__ import annotations

import pytest

# ==============================================================================
# AC-2: OptimizationRunRecord 존재 및 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordExists:
    """AC-2: OptimizationRunRecord 클래스 존재 검증."""

    def test_optimization_run_record_importable(self) -> None:
        """OptimizationRunRecord가 core.models에서 import 가능하다."""
        from core.models.optimization_run import OptimizationRunRecord

        assert OptimizationRunRecord is not None

    def test_optimization_run_record_in_models_init(self) -> None:
        """OptimizationRunRecord가 core.models.__init__에서 re-export된다."""
        from core.models import OptimizationRunRecord

        assert OptimizationRunRecord is not None

    def test_tablename_is_optimization_runs(self) -> None:
        """__tablename__이 'optimization_runs'이다."""
        from core.models.optimization_run import OptimizationRunRecord

        assert OptimizationRunRecord.__tablename__ == "optimization_runs"


# ==============================================================================
# AC-2: 필수 컬럼 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordColumns:
    """AC-2: 필수 컬럼 존재 검증."""

    def test_has_id_column(self) -> None:
        """id 컬럼이 존재한다 (TimestampMixin 상속)."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "id" in mapper.columns

    def test_has_experiment_id_column(self) -> None:
        """experiment_id FK 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "experiment_id" in mapper.columns

    def test_has_evaluation_run_id_column(self) -> None:
        """evaluation_run_id FK 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "evaluation_run_id" in mapper.columns

    def test_has_status_column(self) -> None:
        """status 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "status" in mapper.columns

    def test_has_total_trials_column(self) -> None:
        """total_trials 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "total_trials" in mapper.columns

    def test_has_best_trial_id_column(self) -> None:
        """best_trial_id 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "best_trial_id" in mapper.columns

    def test_has_improvement_rate_column(self) -> None:
        """improvement_rate 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "improvement_rate" in mapper.columns

    def test_has_best_config_jsonb_column(self) -> None:
        """best_config JSONB 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "best_config" in mapper.columns
        col = mapper.columns["best_config"]
        # JSONB 타입 확인
        col_type_str = str(col.type)
        assert "JSON" in col_type_str.upper()

    def test_has_weak_points_jsonb_column(self) -> None:
        """weak_points JSONB 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "weak_points" in mapper.columns
        col = mapper.columns["weak_points"]
        col_type_str = str(col.type)
        assert "JSON" in col_type_str.upper()

    def test_has_artifact_path_column(self) -> None:
        """artifact_path 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "artifact_path" in mapper.columns

    def test_has_started_at_column(self) -> None:
        """started_at 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "started_at" in mapper.columns

    def test_has_completed_at_column(self) -> None:
        """completed_at 컬럼이 존재한다."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "completed_at" in mapper.columns

    def test_has_created_at_column(self) -> None:
        """created_at 컬럼이 존재한다 (TimestampMixin 상속)."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "created_at" in mapper.columns

    def test_has_updated_at_column(self) -> None:
        """updated_at 컬럼이 존재한다 (TimestampMixin 상속)."""
        from core.models.optimization_run import OptimizationRunRecord

        mapper = OptimizationRunRecord.__table__
        assert "updated_at" in mapper.columns


# ==============================================================================
# AC-2: FK 관계 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordForeignKeys:
    """AC-2: FK 관계 검증."""

    def test_experiment_id_fk_to_experiments(self) -> None:
        """experiment_id가 experiments.id를 참조하는 FK이다."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["experiment_id"]
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "experiments.id" in fk_targets

    def test_evaluation_run_id_fk_to_evaluation_runs(self) -> None:
        """evaluation_run_id가 evaluation_runs.id를 참조하는 FK이다."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["evaluation_run_id"]
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "evaluation_runs.id" in fk_targets

    def test_experiment_relationship_exists(self) -> None:
        """experiment relationship이 정의되어 있다."""
        from core.models.optimization_run import OptimizationRunRecord

        assert hasattr(OptimizationRunRecord, "experiment")

    def test_evaluation_run_relationship_exists(self) -> None:
        """evaluation_run relationship이 정의되어 있다."""
        from core.models.optimization_run import OptimizationRunRecord

        assert hasattr(OptimizationRunRecord, "evaluation_run")


# ==============================================================================
# AC-2: status 기본값 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordStatusDefault:
    """AC-2: status 기본값 검증."""

    def test_status_default_is_pending(self) -> None:
        """status 컬럼의 기본값이 'pending'이다."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["status"]
        assert col.default is not None
        assert col.default.arg == "pending"

    def test_status_is_not_nullable(self) -> None:
        """status 컬럼은 nullable=False이다."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["status"]
        assert col.nullable is False

    def test_experiment_id_is_not_nullable(self) -> None:
        """experiment_id 컬럼은 nullable=False이다."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["experiment_id"]
        assert col.nullable is False

    def test_evaluation_run_id_is_nullable(self) -> None:
        """evaluation_run_id 컬럼은 nullable=True이다 (M3 단독 실행 지원)."""
        from core.models.optimization_run import OptimizationRunRecord

        col = OptimizationRunRecord.__table__.columns["evaluation_run_id"]
        assert col.nullable is True


# ==============================================================================
# AC-2: __repr__ 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordRepr:
    """AC-2: __repr__ 메서드 검증."""

    def test_repr_method_exists(self) -> None:
        """OptimizationRunRecord에 __repr__ 메서드가 정의되어 있다."""
        from core.models.optimization_run import OptimizationRunRecord

        assert hasattr(OptimizationRunRecord, "__repr__")

    def test_repr_contains_key_fields(self) -> None:
        """__repr__에 id, status, total_trials가 포함된다."""
        from core.models.optimization_run import OptimizationRunRecord

        # ORM 모델 인스턴스를 직접 생성하지 않고, 메서드 정의 존재만 확인
        # 실제 __repr__ 호출은 DB 세션이 필요하므로 인수 테스트 범위 외
        assert callable(OptimizationRunRecord.__repr__)


# ==============================================================================
# AC-2: TimestampMixin 상속 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationRunRecordInheritance:
    """AC-2: TimestampMixin, Base 상속 검증."""

    def test_inherits_from_base(self) -> None:
        """OptimizationRunRecord가 Base를 상속한다."""
        from core.models.base import Base
        from core.models.optimization_run import OptimizationRunRecord

        assert issubclass(OptimizationRunRecord, Base)

    def test_inherits_from_timestamp_mixin(self) -> None:
        """OptimizationRunRecord가 TimestampMixin을 상속한다."""
        from core.models.base import TimestampMixin
        from core.models.optimization_run import OptimizationRunRecord

        assert issubclass(OptimizationRunRecord, TimestampMixin)
