"""Task 12 단위 테스트 — DI 배선 검증 테스트.

retry 엔드포인트 등록, 스키마 import, FK self-reference, 서비스 DI를 검증한다.

Mock: DB session (외부 인프라)
Internal: FastAPI app, PipelineService, PipelineRunRecord, 스키마 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import uuid4

import pytest


class TestRetryEndpointRegistration:
    """retry 엔드포인트가 FastAPI app에 등록되는지 확인."""

    def test_retry_endpoint_registered_in_app(self, test_settings):
        """POST /api/v1/pipeline/{pipeline_run_id}/retry 라우트가 앱에 존재한다."""
        from app.main import create_app

        app = create_app(settings=test_settings)

        # 모든 라우트 경로에서 retry 확인
        route_paths = [route.path for route in app.routes]
        matching = [
            p for p in route_paths
            if "pipeline" in p and "retry" in p
        ]
        assert len(matching) > 0, f"retry 라우트가 등록되지 않음. 등록된 라우트: {route_paths}"

    def test_retry_endpoint_accepts_post_method(self, test_settings):
        """retry 엔드포인트가 POST 메서드를 수신한다."""
        from app.main import create_app

        app = create_app(settings=test_settings)

        for route in app.routes:
            if hasattr(route, "path") and "retry" in getattr(route, "path", ""):
                methods = getattr(route, "methods", set())
                assert "POST" in methods, f"retry 라우트가 POST를 수신하지 않음: {methods}"
                break
        else:
            pytest.fail("retry 라우트를 찾을 수 없음")


class TestServiceDIWiring:
    """PipelineService가 session DI만으로 동작하는지 확인."""

    def test_pipeline_service_accepts_session_only(self):
        """PipelineService는 session만으로 생성 가능하다."""
        from modules.pipeline.service import PipelineService

        mock_session = MagicMock()
        service = PipelineService(session=mock_session)
        assert service.session is mock_session
        assert service.storage_adapter is None

    def test_pipeline_service_accepts_optional_storage_adapter(self):
        """PipelineService는 선택적으로 storage_adapter를 수신한다 (M-1)."""
        from modules.pipeline.service import PipelineService

        mock_session = MagicMock()
        mock_storage = MagicMock()
        service = PipelineService(session=mock_session, storage_adapter=mock_storage)
        assert service.storage_adapter is mock_storage


class TestSchemaImportWiring:
    """retry 스키마가 올바르게 import 가능한지 확인."""

    def test_pipeline_retry_request_importable(self):
        """PipelineRetryRequest가 core.schemas.pipeline에서 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryRequest

        req = PipelineRetryRequest()
        assert req.config_override is None

    def test_pipeline_retry_response_importable(self):
        """PipelineRetryResponse가 core.schemas.pipeline에서 import 가능하다."""
        from core.schemas.pipeline import PipelineRetryResponse

        resp = PipelineRetryResponse(
            new_pipeline_run_id=uuid4(),
            retry_from_stage="m2",
            original_run_id=uuid4(),
        )
        assert resp.status == "pending"

    def test_pipeline_status_response_has_retry_fields(self):
        """PipelineStatusResponse에 retry 관련 필드가 존재한다."""
        from core.schemas.pipeline import PipelineStatusResponse

        resp = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="failed",
            current_stage="m2",
            m1_progress=100,
            m2_progress=30,
            m3_progress=0,
        )
        # retry 관련 필드가 존재하고 기본값을 가진다
        assert hasattr(resp, "is_retryable")
        assert hasattr(resp, "failed_stage")
        assert hasattr(resp, "retry_from_run_id")
        assert hasattr(resp, "retry_from_stage")


class TestModelFKWiring:
    """PipelineRunRecord FK self-reference 검증."""

    def test_retry_from_run_id_fk_exists(self):
        """retry_from_run_id 컬럼이 PipelineRunRecord에 존재한다."""
        from core.models.pipeline_run import PipelineRunRecord

        columns = PipelineRunRecord.__table__.columns
        assert "retry_from_run_id" in columns
        assert columns["retry_from_run_id"].nullable is True

    def test_retry_from_run_id_is_self_referencing_fk(self):
        """retry_from_run_id FK가 pipeline_runs.id를 참조한다."""
        from core.models.pipeline_run import PipelineRunRecord

        col = PipelineRunRecord.__table__.columns["retry_from_run_id"]
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "pipeline_runs.id" in fk_targets

    def test_retry_from_stage_column_exists(self):
        """retry_from_stage 컬럼이 PipelineRunRecord에 존재한다."""
        from core.models.pipeline_run import PipelineRunRecord

        columns = PipelineRunRecord.__table__.columns
        assert "retry_from_stage" in columns
        assert columns["retry_from_stage"].nullable is True

    def test_result_metadata_column_exists(self):
        """result_metadata JSONB 컬럼이 PipelineRunRecord에 존재한다 (H-1)."""
        from core.models.pipeline_run import PipelineRunRecord

        columns = PipelineRunRecord.__table__.columns
        assert "result_metadata" in columns
        assert columns["result_metadata"].nullable is True


class TestBuildRetryChainWiring:
    """build_retry_chain이 올바른 task를 참조하는지 확인."""

    def test_build_retry_chain_importable(self):
        """build_retry_chain이 core.tasks.pipeline_tasks에서 import 가능하다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        assert callable(build_retry_chain)

    def test_build_retry_chain_references_correct_tasks(self):
        """build_retry_chain이 pipeline_run_m1/m2/m3/finalize task를 사용한다."""
        from core.tasks import pipeline_tasks

        assert hasattr(pipeline_tasks, "pipeline_run_m1")
        assert hasattr(pipeline_tasks, "pipeline_run_m2")
        assert hasattr(pipeline_tasks, "pipeline_run_m3")
        assert hasattr(pipeline_tasks, "pipeline_finalize")
        assert hasattr(pipeline_tasks, "build_retry_chain")
