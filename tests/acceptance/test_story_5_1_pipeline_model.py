"""Story 5.1 인수 테스트 — AC-1: pipeline_runs DB 테이블 + ORM 모델 + 스키마.

AC-1: pipeline_runs DB 테이블 생성
  - PipelineRunRecord ORM 모델: core/models/pipeline_run.py
  - Base, TimestampMixin 상속
  - __tablename__ == "pipeline_runs"
  - 컬럼: id(PK UUID), experiment_id(FK NOT NULL), status(String(20) default='pending'),
    current_stage(String(20) nullable), m1/m2/m3_task_id(String(255) nullable),
    m1/m2/m3_progress(Integer default=0), config(JSONB nullable),
    started_at/completed_at(DateTime TZ nullable), error_message(Text nullable),
    created_at/updated_at(TimestampMixin)
  - experiment relationship 존재
  - core/models/__init__.py에 re-export

스키마 검증 (AC-2, AC-4 관련):
  - PipelineTriggerRequest: experiment_id(UUID 필수), m1/m2/m3_config(dict default={})
  - PipelineTriggerResponse: pipeline_run_id(UUID), status(str)
  - PipelineStatusResponse: pipeline_run_id, experiment_id, status, current_stage,
    m1/m2/m3_progress(int 0~100), m1/m2/m3_status(str),
    started_at, completed_at, estimated_completion_at, error_message

DI 배선 검증:
  - PipelineRunRecord가 core/models/__init__.py에서 export되는지

Mock: 없음 (모델/스키마 테스트)
Internal: PipelineRunRecord, Pipeline 스키마 (실제 객체)
"""

from uuid import UUID, uuid4

import pytest

# ==============================================================================
# AC-1: PipelineRunRecord ORM 모델 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PipelineRunRecordModel:
    """AC-1: PipelineRunRecord ORM 모델 정의 검증."""

    def test_model_inherits_base_and_mixin(self):
        """[P0] PipelineRunRecord가 Base, TimestampMixin을 상속한다."""
        from core.models.base import Base, TimestampMixin
        from core.models.pipeline_run import PipelineRunRecord

        assert issubclass(PipelineRunRecord, Base)
        assert issubclass(PipelineRunRecord, TimestampMixin)

    def test_tablename_is_pipeline_runs(self):
        """[P0] __tablename__이 'pipeline_runs'이다."""
        from core.models.pipeline_run import PipelineRunRecord

        assert PipelineRunRecord.__tablename__ == "pipeline_runs"

    def test_id_column_is_uuid_pk(self):
        """[P0] id 컬럼이 UUID PK이다 (TimestampMixin 상속)."""
        from sqlalchemy import Uuid

        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["id"]
        assert col.primary_key
        # SQLAlchemy 2.0 Uuid 타입: str()은 "CHAR(32)" 반환, isinstance로 확인
        assert isinstance(col.type, Uuid)

    def test_experiment_id_fk_not_null(self):
        """[P0] experiment_id가 FK(experiments.id)이고 NOT NULL이다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["experiment_id"]
        assert not col.nullable
        fk_targets = [str(fk.target_fullname) for fk in col.foreign_keys]
        assert "experiments.id" in fk_targets

    def test_status_column(self):
        """[P0] status: String(20), NOT NULL, default='pending'."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["status"]
        assert not col.nullable
        # String 타입, 길이 20
        assert hasattr(col.type, "length")
        assert col.type.length == 20
        # default 확인
        assert col.default is not None
        assert col.default.arg == "pending"

    def test_current_stage_column(self):
        """[P0] current_stage: String(20), nullable."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["current_stage"]
        assert col.nullable

    def test_task_id_columns(self):
        """[P0] m1/m2/m3_task_id: String(255), nullable."""
        from core.models.pipeline_run import PipelineRunRecord

        for name in ("m1_task_id", "m2_task_id", "m3_task_id"):
            col = PipelineRunRecord.__table__.c[name]
            assert col.nullable, f"{name} should be nullable"
            assert hasattr(col.type, "length")
            assert col.type.length == 255, f"{name} length should be 255"

    def test_progress_columns(self):
        """[P0] m1/m2/m3_progress: Integer, NOT NULL, default=0."""
        from core.models.pipeline_run import PipelineRunRecord

        for name in ("m1_progress", "m2_progress", "m3_progress"):
            col = PipelineRunRecord.__table__.c[name]
            assert not col.nullable, f"{name} should be NOT NULL"
            assert col.default is not None, f"{name} should have default"
            assert col.default.arg == 0, f"{name} default should be 0"

    def test_config_column_jsonb_nullable(self):
        """[P0] config: JSONB, nullable."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["config"]
        assert col.nullable
        # JSONB 타입 확인
        col_type_str = str(col.type).upper()
        assert "JSON" in col_type_str

    def test_started_at_completed_at_columns(self):
        """[P0] started_at, completed_at: DateTime(timezone=True), nullable."""
        from core.models.pipeline_run import PipelineRunRecord

        for name in ("started_at", "completed_at"):
            col = PipelineRunRecord.__table__.c[name]
            assert col.nullable, f"{name} should be nullable"
            assert col.type.timezone, f"{name} should have timezone=True"

    def test_error_message_column_text_nullable(self):
        """[P0] error_message: Text, nullable."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["error_message"]
        assert col.nullable
        col_type_str = str(col.type).upper()
        assert "TEXT" in col_type_str

    def test_experiment_relationship_exists(self):
        """[P0] experiment relationship이 정의되어 있다."""
        from core.models.pipeline_run import PipelineRunRecord

        mapper = PipelineRunRecord.__mapper__
        assert "experiment" in mapper.relationships

    def test_created_at_updated_at_from_mixin(self):
        """[P0] TimestampMixin의 created_at, updated_at 컬럼이 존재한다."""
        from core.models.pipeline_run import PipelineRunRecord

        table = PipelineRunRecord.__table__
        assert "created_at" in table.c
        assert "updated_at" in table.c


# ==============================================================================
# AC-1: core/models/__init__.py re-export (DI 배선 검증)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PipelineRunRecordExport:
    """AC-1: PipelineRunRecord가 models 패키지에서 re-export된다."""

    def test_importable_from_models_init(self):
        """[P0] from core.models import PipelineRunRecord 가능."""
        from core.models import PipelineRunRecord  # noqa: F401

        assert PipelineRunRecord is not None

    def test_in_all_list(self):
        """[P0] core.models.__all__에 'PipelineRunRecord'가 포함된다."""
        import core.models

        assert "PipelineRunRecord" in core.models.__all__


# ==============================================================================
# AC-2/AC-4: Pipeline API 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PipelineTriggerRequestSchema:
    """AC-2: PipelineTriggerRequest 스키마 유효성 검증."""

    def test_valid_request(self):
        """[P0] experiment_id(UUID) 필수, m1/m2/m3_config은 optional default={}."""
        from core.schemas.pipeline import PipelineTriggerRequest

        req = PipelineTriggerRequest(experiment_id=uuid4())
        assert isinstance(req.experiment_id, UUID)
        assert req.m1_config == {}
        assert req.m2_config == {}
        assert req.m3_config == {}

    def test_with_configs(self):
        """[P0] m1/m2/m3_config에 dict를 전달하면 설정된다."""
        from core.schemas.pipeline import PipelineTriggerRequest

        req = PipelineTriggerRequest(
            experiment_id=uuid4(),
            m1_config={"key": "value"},
            m2_config={"threshold": 0.8},
            m3_config={"max_trials": 10},
        )
        assert req.m1_config == {"key": "value"}
        assert req.m2_config == {"threshold": 0.8}
        assert req.m3_config == {"max_trials": 10}

    def test_missing_experiment_id_raises(self):
        """[P0] experiment_id 누락 시 ValidationError."""
        from pydantic import ValidationError

        from core.schemas.pipeline import PipelineTriggerRequest

        with pytest.raises(ValidationError):
            PipelineTriggerRequest()


@pytest.mark.acceptance
class TestAC2PipelineTriggerResponseSchema:
    """AC-2: PipelineTriggerResponse 스키마 유효성 검증."""

    def test_valid_response(self):
        """[P0] pipeline_run_id(UUID), status(str) 필드 확인."""
        from core.schemas.pipeline import PipelineTriggerResponse

        resp = PipelineTriggerResponse(
            pipeline_run_id=uuid4(),
            status="pending",
        )
        assert isinstance(resp.pipeline_run_id, UUID)
        assert resp.status == "pending"


@pytest.mark.acceptance
class TestAC4PipelineStatusResponseSchema:
    """AC-4: PipelineStatusResponse 스키마 유효성 검증."""

    def test_valid_response(self):
        """[P0] 모든 필드가 올바르게 설정된다."""
        from datetime import datetime, timezone

        from core.schemas.pipeline import PipelineStatusResponse

        now = datetime.now(timezone.utc)
        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="running",
            current_stage="m1",
            m1_progress=50,
            m2_progress=0,
            m3_progress=0,
            m1_status="running",
            m2_status="pending",
            m3_status="pending",
            started_at=now,
            completed_at=None,
            estimated_completion_at=None,
            error_message=None,
        )
        assert isinstance(resp.pipeline_run_id, UUID)
        assert resp.status == "running"
        assert resp.m1_progress == 50
        assert resp.m2_progress == 0
        assert resp.m3_progress == 0

    def test_progress_range_validation(self):
        """[P0] progress 값이 0~100 범위를 벗어나면 ValidationError."""
        from pydantic import ValidationError

        from core.schemas.pipeline import PipelineStatusResponse

        with pytest.raises(ValidationError):
            PipelineStatusResponse(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                status="running",
                current_stage="m1",
                m1_progress=150,  # 범위 초과
                m2_progress=0,
                m3_progress=0,
                m1_status="running",
                m2_status="pending",
                m3_status="pending",
            )

    def test_nullable_fields(self):
        """[P0] started_at, completed_at, estimated_completion_at, error_message는 nullable."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="pending",
            current_stage=None,
            m1_progress=0,
            m2_progress=0,
            m3_progress=0,
            m1_status="pending",
            m2_status="pending",
            m3_status="pending",
        )
        assert resp.started_at is None
        assert resp.completed_at is None
        assert resp.estimated_completion_at is None
        assert resp.error_message is None


# ==============================================================================
# 기존 스키마 유지 검증
# ==============================================================================


@pytest.mark.acceptance
class TestExistingPipelineSchemas:
    """기존 PipelineStage, PipelineConfig, PipelineStatus 스키마가 유지된다."""

    def test_pipeline_stage_enum_values(self):
        """[P0] PipelineStage에 9개 값이 존재한다."""
        from core.schemas.pipeline import PipelineStage

        expected = {
            "idle",
            "m1_running",
            "m1_completed",
            "m2_running",
            "m2_completed",
            "m3_running",
            "m3_completed",
            "completed",
            "failed",
        }
        actual = {stage.value for stage in PipelineStage}
        assert actual == expected

    def test_pipeline_config_fields(self):
        """[P0] PipelineConfig 기존 필드가 유지된다."""
        from core.schemas.pipeline import PipelineConfig

        config = PipelineConfig(experiment_id=uuid4())
        assert isinstance(config.experiment_id, UUID)
        assert config.m1_config == {}
        assert config.m2_config == {}
        assert config.m3_config == {}
        assert config.run_m1 is True
        assert config.run_m2 is True
        assert config.run_m3 is True

    def test_pipeline_status_fields(self):
        """[P0] PipelineStatus 기존 필드가 유지된다."""
        from core.schemas.pipeline import PipelineStatus

        status = PipelineStatus(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
        )
        assert status.m1_progress == 0
        assert status.m2_progress == 0
        assert status.m3_progress == 0
        assert status.error_message is None
