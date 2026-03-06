"""Story 5.3 인수 테스트 — AC-1, AC-4: 재실행 스키마 및 모델 필드 검증.

AC-1: 실패한 파이프라인의 실패 단계 식별
  - PipelineStatusResponse에 is_retryable, failed_stage, retry_info 필드 존재
  - is_retryable 판단 규칙: status="failed" AND current_stage in ("m1","m2","m3")

AC-4: PipelineRunRecord 재실행 메타데이터
  - retry_from_run_id (UUID, nullable, FK -> pipeline_runs.id) 필드 존재
  - retry_from_stage (String(20), nullable) 필드 존재
  - result_metadata (JSONB, nullable) — 산출물 저장용 별도 컬럼 (H-1)

스키마 검증:
  - PipelineRetryRequest: config_override (dict | None, default None)
  - PipelineRetryResponse: new_pipeline_run_id, retry_from_stage, status, original_run_id

Mock: 없음 (모델/스키마 테스트)
Internal: PipelineRunRecord, Pipeline 스키마 (실제 객체)
"""

from uuid import uuid4

import pytest

# ==============================================================================
# AC-4: PipelineRunRecord 재실행 컬럼 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4RetryColumnsOnPipelineRunRecord:
    """AC-4: PipelineRunRecord에 retry_from_run_id, retry_from_stage, result_metadata 컬럼."""

    def test_retry_from_run_id_column_exists(self):
        """[P0] retry_from_run_id 컬럼이 존재한다 (UUID, nullable)."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_run_id"]
        assert col.nullable, "retry_from_run_id must be nullable"

    def test_retry_from_run_id_is_fk_to_pipeline_runs(self):
        """[P0] retry_from_run_id가 pipeline_runs.id를 self-reference FK로 참조한다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_run_id"]
        fk_targets = [str(fk.target_fullname) for fk in col.foreign_keys]
        assert (
            "pipeline_runs.id" in fk_targets
        ), f"retry_from_run_id FK target should be pipeline_runs.id, got {fk_targets}"

    def test_retry_from_stage_column_exists(self):
        """[P0] retry_from_stage 컬럼이 존재한다 (String(20), nullable)."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["retry_from_stage"]
        assert col.nullable, "retry_from_stage must be nullable"
        assert hasattr(col.type, "length")
        assert col.type.length == 20

    def test_result_metadata_column_exists(self):
        """[P0] result_metadata JSONB 컬럼이 존재한다 (H-1: config와 별도 저장)."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.c["result_metadata"]
        assert col.nullable, "result_metadata must be nullable"
        col_type_str = str(col.type).upper()
        assert "JSON" in col_type_str, f"result_metadata should be JSONB, got {col_type_str}"

    def test_existing_columns_preserved(self):
        """[P0] 기존 컬럼(status, current_stage, config 등)이 유지된다."""
        from core.models.pipeline_run import PipelineRunRecord

        table = PipelineRunRecord.__table__
        expected_cols = [
            "id",
            "experiment_id",
            "status",
            "current_stage",
            "m1_task_id",
            "m2_task_id",
            "m3_task_id",
            "m1_progress",
            "m2_progress",
            "m3_progress",
            "config",
            "started_at",
            "completed_at",
            "error_message",
            "created_at",
            "updated_at",
        ]
        for col_name in expected_cols:
            assert col_name in table.c, f"기존 컬럼 {col_name}이 누락되었다"

    def test_retry_from_run_id_nullable_allows_creation_without_retry(self):
        """[P0] retry_from_run_id 없이 기존처럼 생성 가능하다 (nullable — 하위호환)."""
        from core.models.pipeline_run import PipelineRunRecord

        # nullable이므로 기존 코드에서 retry_from_run_id를 제공하지 않아도 됨
        record = PipelineRunRecord(
            experiment_id=uuid4(),
            status="pending",
            m1_progress=0,
            m2_progress=0,
            m3_progress=0,
        )
        assert record.retry_from_run_id is None
        assert record.retry_from_stage is None

    def test_original_run_relationship_exists(self):
        """[P0] original_run self-referencing relationship이 정의되어 있다."""
        from core.models.pipeline_run import PipelineRunRecord

        mapper = PipelineRunRecord.__mapper__
        assert "original_run" in mapper.relationships, "original_run relationship이 정의되지 않았다"


# ==============================================================================
# AC-1/AC-4: PipelineStatusResponse 확장 — is_retryable, failed_stage, retry 메타
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PipelineStatusResponseRetryFields:
    """AC-1: PipelineStatusResponse에 is_retryable, failed_stage 등 retry 필드 추가."""

    def test_is_retryable_field_exists_default_false(self):
        """[P0] is_retryable 필드가 존재하고 기본값은 False이다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="running",
            m1_status="running",
            m2_status="pending",
            m3_status="pending",
        )
        assert resp.is_retryable is False

    def test_failed_stage_field_exists_default_none(self):
        """[P0] failed_stage 필드가 존재하고 기본값은 None이다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="pending",
            m1_status="pending",
            m2_status="pending",
            m3_status="pending",
        )
        assert resp.failed_stage is None

    def test_retry_from_run_id_field_exists_default_none(self):
        """[P0] retry_from_run_id 필드가 존재하고 기본값은 None이다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="pending",
            m1_status="pending",
            m2_status="pending",
            m3_status="pending",
        )
        assert resp.retry_from_run_id is None

    def test_retry_from_stage_field_exists_default_none(self):
        """[P0] retry_from_stage 필드가 존재하고 기본값은 None이다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="pending",
            m1_status="pending",
            m2_status="pending",
            m3_status="pending",
        )
        assert resp.retry_from_stage is None

    def test_is_retryable_set_to_true_for_failed_with_stage(self):
        """[P0] is_retryable=True 설정이 가능하다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="failed",
            current_stage="m2",
            is_retryable=True,
            failed_stage="m2",
            m1_status="completed",
            m2_status="failed",
            m3_status="pending",
        )
        assert resp.is_retryable is True
        assert resp.failed_stage == "m2"

    def test_retry_metadata_fields_populated(self):
        """[P0] retry_from_run_id, retry_from_stage 설정이 가능하다."""
        from core.schemas.pipeline import PipelineStatusResponse

        original_id = uuid4()
        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="running",
            retry_from_run_id=original_id,
            retry_from_stage="m2",
            m1_status="completed",
            m2_status="running",
            m3_status="pending",
        )
        assert resp.retry_from_run_id == original_id
        assert resp.retry_from_stage == "m2"

    def test_existing_fields_preserved_with_new_fields(self):
        """[P0] 기존 필드 (status, current_stage 등)가 새 필드 추가 후에도 유지된다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="completed",
            current_stage="completed",
            m1_progress=100,
            m2_progress=100,
            m3_progress=100,
            m1_status="completed",
            m2_status="completed",
            m3_status="completed",
        )
        # 기존 필드가 여전히 동작
        assert resp.status == "completed"
        assert resp.m1_progress == 100
        # 새 필드는 기본값
        assert resp.is_retryable is False
        assert resp.failed_stage is None


# ==============================================================================
# AC-2: PipelineRetryRequest 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PipelineRetryRequestSchema:
    """AC-2: PipelineRetryRequest 스키마 유효성 검증."""

    def test_importable(self):
        """[P0] PipelineRetryRequest가 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryRequest  # noqa: F401

    def test_default_config_override_is_none(self):
        """[P0] config_override 기본값은 None이다."""
        from core.schemas.pipeline import PipelineRetryRequest

        req = PipelineRetryRequest()
        assert req.config_override is None

    def test_with_config_override(self):
        """[P0] config_override에 dict를 전달하면 설정된다."""
        from core.schemas.pipeline import PipelineRetryRequest

        override = {"m2_config": {"agent_endpoint": "http://new-endpoint"}}
        req = PipelineRetryRequest(config_override=override)
        assert req.config_override == override


# ==============================================================================
# AC-2: PipelineRetryResponse 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PipelineRetryResponseSchema:
    """AC-2: PipelineRetryResponse 스키마 유효성 검증."""

    def test_importable(self):
        """[P0] PipelineRetryResponse가 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryResponse  # noqa: F401

    def test_valid_response(self):
        """[P0] 모든 필수 필드로 생성 가능하다."""
        from core.schemas.pipeline import PipelineRetryResponse

        original_id = uuid4()
        new_id = uuid4()
        resp = PipelineRetryResponse(
            new_pipeline_run_id=new_id,
            retry_from_stage="m2",
            status="pending",
            original_run_id=original_id,
        )
        from uuid import UUID

        assert isinstance(resp.new_pipeline_run_id, UUID)
        assert resp.retry_from_stage == "m2"
        assert resp.status == "pending"
        assert resp.original_run_id == original_id

    def test_new_pipeline_run_id_required(self):
        """[P0] new_pipeline_run_id 누락 시 ValidationError."""
        from pydantic import ValidationError

        from core.schemas.pipeline import PipelineRetryResponse

        with pytest.raises(ValidationError):
            PipelineRetryResponse(
                retry_from_stage="m2",
                status="pending",
                original_run_id=uuid4(),
            )

    def test_original_run_id_required(self):
        """[P0] original_run_id 누락 시 ValidationError."""
        from pydantic import ValidationError

        from core.schemas.pipeline import PipelineRetryResponse

        with pytest.raises(ValidationError):
            PipelineRetryResponse(
                new_pipeline_run_id=uuid4(),
                retry_from_stage="m2",
                status="pending",
            )
