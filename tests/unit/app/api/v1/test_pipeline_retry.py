"""Task 7 단위 테스트 — POST /api/v1/pipeline/{pipeline_run_id}/retry 엔드포인트.

Mock: PipelineService (외부 서비스 관점), DB session — autospec=True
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
def _mock_db_session():
    """DB session DI override를 위한 mock."""
    mock_session = MagicMock()
    return mock_session


@pytest.fixture
def retry_client(test_settings: Settings, _mock_db_session):
    """PipelineService를 mock으로 교체한 TestClient."""
    from app.main import create_app

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = lambda: _mock_db_session
    return TestClient(app)


class TestRetryEndpointSuccess:
    """POST /api/v1/pipeline/{id}/retry 성공 응답 검증."""

    def test_retry_success_returns_200(self, retry_client: TestClient):
        """유효한 요청 시 200 + APIResponse[PipelineRetryResponse] 반환."""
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

            response = retry_client.post(f"/api/v1/pipeline/{failed_id}/retry")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["new_pipeline_run_id"] == str(new_run_id)
        assert body["data"]["retry_from_stage"] == "m2"
        assert body["data"]["status"] == "pending"

    def test_retry_includes_metadata(self, retry_client: TestClient):
        """응답 metadata에 requested_at이 포함된다."""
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
                    original_run_id=uuid4(),
                )
            )
            response = retry_client.post(f"/api/v1/pipeline/{uuid4()}/retry")

        body = response.json()
        assert "metadata" in body
        assert "requested_at" in body["metadata"]

    def test_retry_with_config_override(self, retry_client: TestClient):
        """config_override 포함 요청이 서비스에 전달된다."""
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

            response = retry_client.post(
                f"/api/v1/pipeline/{failed_id}/retry",
                json={"config_override": {"m2_config": {"agent_endpoint": "http://new"}}},
            )

        assert response.status_code == 200
        mock_instance.retry_pipeline.assert_called_once()


class TestRetryEndpointErrors:
    """POST /api/v1/pipeline/{id}/retry 에러 응답 검증."""

    def test_retry_endpoint_exists(self, retry_client: TestClient):
        """POST /api/v1/pipeline/{id}/retry 엔드포인트가 존재한다 (404 아님)."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.retry_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="not found",
                    error_code="PIPELINE_NOT_FOUND",
                )
            )
            response = retry_client.post(f"/api/v1/pipeline/{uuid4()}/retry")
        assert response.status_code != 404
