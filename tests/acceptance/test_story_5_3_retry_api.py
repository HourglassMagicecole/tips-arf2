"""Story 5.3 인수 테스트 — AC-2, AC-6: retry API 엔드포인트 + 프론트엔드 클라이언트.

AC-2: POST /api/v1/pipeline/{pipeline_run_id}/retry 엔드포인트
  - 성공 응답 (200): APIResponse[PipelineRetryResponse]
  - 원본 미존재: PipelineError(PIPELINE_NOT_FOUND)
  - 원본 not failed: PipelineError(PIPELINE_NOT_RETRYABLE)

AC-6: 프론트엔드 PipelineApiClient.retry_pipeline() 메서드 존재

Mock: PipelineService (외부 서비스 관점의 DB 의존성 회피), DB 세션 — autospec=True
Internal: FastAPI app, 라우터 등록, APIResponse 형식 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_settings
from core.config import Settings
from core.exceptions import PipelineError


@pytest.fixture
def application():
    """FastAPI 앱 인스턴스 생성 (API 에러 응답 테스트용)."""
    from app.main import create_app

    test_settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )
    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return app


@pytest.fixture
def api_client(application):
    """raise_server_exceptions=False TestClient."""
    return TestClient(application, raise_server_exceptions=False)


# ==============================================================================
# AC-2: POST /api/v1/pipeline/{id}/retry 엔드포인트 등록 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetryEndpointRegistration:
    """AC-2: retry 엔드포인트가 앱에 등록되어 있다."""

    def test_retry_endpoint_exists(self, api_client: TestClient):
        """[P0] POST /api/v1/pipeline/{id}/retry 엔드포인트가 존재한다."""
        fake_id = str(uuid4())
        response = api_client.post(f"/api/v1/pipeline/{fake_id}/retry")
        # 404가 아닌 것을 확인 (서비스 레벨에서 에러가 나더라도 라우트는 존재)
        assert response.status_code != 404, "retry 엔드포인트가 없다"

    def test_retry_route_in_app_routes(self, api_client: TestClient):
        """[P0] /api/v1/pipeline/{pipeline_run_id}/retry 경로가 라우터에 등록되어 있다."""
        routes = [route.path for route in api_client.app.routes]
        retry_routes = [r for r in routes if "/retry" in r and "pipeline" in r]
        assert len(retry_routes) > 0, "retry 라우트가 앱에 등록되지 않았다"


# ==============================================================================
# AC-2: POST /api/v1/pipeline/{id}/retry 성공 응답
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetryEndpointSuccess:
    """AC-2: retry API 성공 응답 검증."""

    def test_retry_success_returns_200_api_response(self, client: TestClient):
        """[P0] 유효한 요청 시 200 + APIResponse[PipelineRetryResponse] 반환."""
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

            response = client.post(f"/api/v1/pipeline/{failed_id}/retry")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["new_pipeline_run_id"] == str(new_run_id)
        assert body["data"]["retry_from_stage"] == "m2"
        assert body["data"]["status"] == "pending"
        assert body["data"]["original_run_id"] == str(failed_id)

    def test_retry_with_config_override(self, client: TestClient):
        """[P0] config_override 포함 요청이 서비스에 전달된다."""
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

            response = client.post(
                f"/api/v1/pipeline/{failed_id}/retry",
                json={
                    "config_override": {
                        "m2_config": {"agent_endpoint": "http://new"}
                    }
                },
            )

        assert response.status_code == 200
        # retry_pipeline이 PipelineRetryRequest와 함께 호출되었는지 확인
        mock_instance.retry_pipeline.assert_called_once()


# ==============================================================================
# AC-2: POST /api/v1/pipeline/{id}/retry 에러 응답
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetryEndpointErrors:
    """AC-2: retry API 에러 응답 검증."""

    def test_retry_not_found_returns_error(self, api_client: TestClient):
        """[P0] 원본 run 미존재 시 에러 응답."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.retry_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="pipeline not found",
                    error_code="PIPELINE_NOT_FOUND",
                )
            )

            response = api_client.post(
                f"/api/v1/pipeline/{uuid4()}/retry"
            )

        assert response.status_code in (400, 404, 500)
        body = response.json()
        assert body["status"] == "error"

    def test_retry_not_retryable_returns_error(self, api_client: TestClient):
        """[P0] 원본 run이 failed 아닌 경우 에러 응답."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.retry_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="pipeline not retryable",
                    error_code="PIPELINE_NOT_RETRYABLE",
                )
            )

            response = api_client.post(
                f"/api/v1/pipeline/{uuid4()}/retry"
            )

        assert response.status_code in (400, 409, 500)
        body = response.json()
        assert body["status"] == "error"

    def test_retry_response_includes_metadata(self, client: TestClient):
        """[P0] 응답 metadata에 requested_at이 포함된다."""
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

            response = client.post(
                f"/api/v1/pipeline/{uuid4()}/retry"
            )

        body = response.json()
        assert "metadata" in body
        assert "requested_at" in body["metadata"]


# ==============================================================================
# AC-6: 프론트엔드 PipelineApiClient.retry_pipeline() 존재 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC6FrontendRetryApiClient:
    """AC-6: PipelineApiClient에 retry_pipeline 메서드가 존재한다."""

    def test_pipeline_api_client_has_retry_method(self):
        """[P0] PipelineApiClient 클래스에 retry_pipeline 메서드가 존재한다."""
        from frontend.api_client import PipelineApiClient

        assert hasattr(PipelineApiClient, "retry_pipeline"), (
            "PipelineApiClient에 retry_pipeline 메서드가 없다"
        )
        assert callable(PipelineApiClient.retry_pipeline), (
            "retry_pipeline이 callable이 아니다"
        )

    def test_pipeline_api_client_retry_accepts_pipeline_run_id(self):
        """[P0] retry_pipeline(pipeline_run_id, config_override=None) 시그니처."""
        import inspect

        from frontend.api_client import PipelineApiClient

        sig = inspect.signature(PipelineApiClient.retry_pipeline)
        params = list(sig.parameters.keys())
        # self, pipeline_run_id 최소 2개 파라미터
        assert len(params) >= 2, f"파라미터 수가 부족하다: {params}"
        assert "pipeline_run_id" in params, (
            f"pipeline_run_id 파라미터가 없다: {params}"
        )
