"""Task 2 단위 테스트 — PipelineRetryRequest, PipelineRetryResponse 스키마 검증.

PipelineStatusResponse 확장 필드 (is_retryable, failed_stage, retry_from_run_id, retry_from_stage)
검증 포함.
"""

from uuid import uuid4

import pytest
from pydantic import ValidationError


class TestPipelineRetryRequest:
    """PipelineRetryRequest 스키마 검증."""

    def test_importable(self):
        """PipelineRetryRequest가 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryRequest  # noqa: F401

    def test_default_config_override_is_none(self):
        """config_override 기본값은 None이다."""
        from core.schemas.pipeline import PipelineRetryRequest

        req = PipelineRetryRequest()
        assert req.config_override is None

    def test_with_config_override(self):
        """config_override에 dict를 전달하면 설정된다."""
        from core.schemas.pipeline import PipelineRetryRequest

        override = {"m2_config": {"agent_endpoint": "http://new"}}
        req = PipelineRetryRequest(config_override=override)
        assert req.config_override == override


class TestPipelineRetryResponse:
    """PipelineRetryResponse 스키마 검증."""

    def test_importable(self):
        """PipelineRetryResponse가 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryResponse  # noqa: F401

    def test_valid_response_creation(self):
        """모든 필수 필드로 생성 가능하다."""
        from core.schemas.pipeline import PipelineRetryResponse

        original_id = uuid4()
        new_id = uuid4()
        resp = PipelineRetryResponse(
            new_pipeline_run_id=new_id,
            retry_from_stage="m2",
            status="pending",
            original_run_id=original_id,
        )
        assert resp.new_pipeline_run_id == new_id
        assert resp.retry_from_stage == "m2"
        assert resp.status == "pending"
        assert resp.original_run_id == original_id

    def test_new_pipeline_run_id_required(self):
        """new_pipeline_run_id 누락 시 ValidationError."""
        from core.schemas.pipeline import PipelineRetryResponse

        with pytest.raises(ValidationError):
            PipelineRetryResponse(
                retry_from_stage="m2",
                status="pending",
                original_run_id=uuid4(),
            )

    def test_original_run_id_required(self):
        """original_run_id 누락 시 ValidationError."""
        from core.schemas.pipeline import PipelineRetryResponse

        with pytest.raises(ValidationError):
            PipelineRetryResponse(
                new_pipeline_run_id=uuid4(),
                retry_from_stage="m2",
                status="pending",
            )


class TestPipelineStatusResponseRetryFields:
    """PipelineStatusResponse에 추가된 retry 관련 필드 검증."""

    def test_is_retryable_default_false(self):
        """is_retryable 필드가 존재하고 기본값은 False이다."""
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

    def test_failed_stage_default_none(self):
        """failed_stage 필드가 존재하고 기본값은 None이다."""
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

    def test_retry_from_run_id_default_none(self):
        """retry_from_run_id 필드가 존재하고 기본값은 None이다."""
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

    def test_retry_from_stage_default_none(self):
        """retry_from_stage 필드가 존재하고 기본값은 None이다."""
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

    def test_is_retryable_set_to_true(self):
        """is_retryable=True 설정이 가능하다."""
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

    def test_retry_metadata_populated(self):
        """retry_from_run_id, retry_from_stage 설정이 가능하다."""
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

    def test_existing_fields_preserved(self):
        """기존 필드가 새 필드 추가 후에도 유지된다."""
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
        assert resp.status == "completed"
        assert resp.m1_progress == 100
        assert resp.is_retryable is False
        assert resp.failed_stage is None
