"""Task 11.1 통합 테스트 — Pipeline Retry API 통합 검증.

Mock: PipelineService (Celery dispatch는 Mock), DB session DI override
Internal: FastAPI app, 라우터 등록, APIResponse 형식 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_settings
from core.config import Settings
from core.exceptions import PipelineError


@pytest.fixture
def _mock_db():
    """DB session DI override를 위한 mock."""
    return MagicMock()


@pytest.fixture
def integration_client(test_settings: Settings, _mock_db):
    """통합 테스트용 TestClient."""
    from app.main import create_app

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = lambda: _mock_db
    return TestClient(app)


class TestRetryApiIntegration:
    """POST /api/v1/pipeline/{id}/retry 통합 검증."""

    def test_retry_endpoint_returns_200_with_api_response_format(
        self, integration_client: TestClient
    ):
        """정상 재실행 시 200 + APIResponse[PipelineRetryResponse] 형식 반환."""
        failed_id = uuid4()
        new_run_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            from core.schemas.pipeline import PipelineRetryResponse

            mock_instance.retry_pipeline = AsyncMock(
                return_value=PipelineRetryResponse(
                    new_pipeline_run_id=new_run_id,
                    retry_from_stage="m2",
                    status="pending",
                    original_run_id=failed_id,
                )
            )

            response = integration_client.post(
                f"/api/v1/pipeline/{failed_id}/retry"
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["new_pipeline_run_id"] == str(new_run_id)
        assert body["data"]["retry_from_stage"] == "m2"
        assert body["data"]["status"] == "pending"
        assert body["data"]["original_run_id"] == str(failed_id)
        assert "metadata" in body
        assert "requested_at" in body["metadata"]

    def test_retry_not_found_returns_error(
        self, integration_client: TestClient
    ):
        """존재하지 않는 run_id -> PipelineError(PIPELINE_NOT_FOUND) -> 에러 응답."""
        missing_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.retry_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="파이프라인 실행을 찾을 수 없습니다",
                    error_code="PIPELINE_NOT_FOUND",
                )
            )

            response = integration_client.post(
                f"/api/v1/pipeline/{missing_id}/retry"
            )

        assert response.status_code != 200

    def test_retry_not_retryable_returns_error(
        self, integration_client: TestClient
    ):
        """running 상태 run -> PipelineError(PIPELINE_NOT_RETRYABLE) -> 에러 응답."""
        running_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.retry_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="재실행 불가",
                    error_code="PIPELINE_NOT_RETRYABLE",
                )
            )

            response = integration_client.post(
                f"/api/v1/pipeline/{running_id}/retry"
            )

        assert response.status_code != 200

    def test_retry_with_config_override_passes_to_service(
        self, integration_client: TestClient
    ):
        """config_override가 서비스에 전달된다."""
        failed_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            from core.schemas.pipeline import PipelineRetryResponse

            mock_instance.retry_pipeline = AsyncMock(
                return_value=PipelineRetryResponse(
                    new_pipeline_run_id=uuid4(),
                    retry_from_stage="m2",
                    status="pending",
                    original_run_id=failed_id,
                )
            )

            config_override = {"m2_config": {"agent_endpoint": "http://new"}}
            response = integration_client.post(
                f"/api/v1/pipeline/{failed_id}/retry",
                json={"config_override": config_override},
            )

        assert response.status_code == 200
        # 서비스에 retry_pipeline이 호출되었는지 확인
        mock_instance.retry_pipeline.assert_called_once()

    def test_status_endpoint_includes_retry_fields(
        self, integration_client: TestClient
    ):
        """GET /api/v1/pipeline/status/{id} 응답에 retry 관련 필드 포함."""
        run_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            from core.schemas.pipeline import PipelineStatusResponse

            mock_instance.get_pipeline_status = AsyncMock(
                return_value=PipelineStatusResponse(
                    pipeline_run_id=run_id,
                    experiment_id=uuid4(),
                    status="failed",
                    current_stage="m2",
                    m1_progress=100,
                    m2_progress=30,
                    m3_progress=0,
                    is_retryable=True,
                    failed_stage="m2",
                    retry_from_run_id=None,
                    retry_from_stage=None,
                )
            )

            response = integration_client.get(
                f"/api/v1/pipeline/status/{run_id}"
            )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["is_retryable"] is True
        assert body["data"]["failed_stage"] == "m2"
