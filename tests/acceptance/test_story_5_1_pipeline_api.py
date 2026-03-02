"""Story 5.1 인수 테스트 — AC-4: Pipeline API 엔드포인트 (trigger, status, runs).

AC-4: GET /api/v1/pipeline/status/{pipeline_run_id}
  - 200: PipelineStatusResponse 반환
  - 미존재: PipelineError(PIPELINE_NOT_FOUND)
  - 진행률, 상태, 시작 시간, estimated_completion_at 필드 포함

AC-2 연관: POST /api/v1/pipeline/trigger
  - 200: PipelineTriggerResponse 반환 (pipeline_run_id, status)
  - experiment_id 누락: 422

DI 배선 검증:
  - pipeline 라우터가 app에 등록되는지 확인
  - /api/v1/pipeline/ prefix로 접근 가능

Mock: PipelineService (외부 서비스 관점의 DB 의존성을 피하기 위한 의존성 override),
      DB 세션 (외부)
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
    """raise_server_exceptions=False TestClient.

    PipelineError 등 ARFBaseError가 전역 에러 핸들러를 거쳐
    HTTP 에러 응답으로 변환되는 것을 검증하는 테스트에서 사용한다.
    """
    return TestClient(application, raise_server_exceptions=False)


# ==============================================================================
# AC-4 + AC-2: Pipeline 라우터 등록 확인 (DI 배선 검증)
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineRouterRegistration:
    """DI 배선: pipeline 라우터가 app에 등록되어 /api/v1/pipeline/ 경로 사용 가능."""

    def test_pipeline_router_in_app_routes(self, client: TestClient):
        """[P0] /api/v1/pipeline/ prefix 라우터가 앱에 등록되어 있다."""
        routes = [route.path for route in client.app.routes]
        # pipeline 관련 경로가 하나 이상 존재해야 함
        pipeline_routes = [r for r in routes if "/api/v1/pipeline" in r]
        assert len(pipeline_routes) > 0, "pipeline 라우터가 앱에 등록되지 않았다"

    def test_pipeline_trigger_endpoint_exists(self, client: TestClient):
        """[P0] POST /api/v1/pipeline/trigger 엔드포인트가 존재한다."""
        # 빈 body로 POST하면 422가 나오더라도 404가 아닌 것을 확인
        response = client.post("/api/v1/pipeline/trigger", json={})
        assert response.status_code != 404, "trigger 엔드포인트가 없다"

    def test_pipeline_status_endpoint_exists(self, api_client: TestClient):
        """[P0] GET /api/v1/pipeline/status/{id} 엔드포인트가 존재한다."""
        fake_id = str(uuid4())
        response = api_client.get(f"/api/v1/pipeline/status/{fake_id}")
        # 404가 아닌 것을 확인 (서비스 레벨에서 에러가 나더라도 라우트는 존재)
        assert response.status_code != 404, "status 엔드포인트가 없다"

    def test_pipeline_runs_endpoint_exists(self, api_client: TestClient):
        """[P0] GET /api/v1/pipeline/runs 엔드포인트가 존재한다."""
        response = api_client.get("/api/v1/pipeline/runs")
        assert response.status_code != 404, "runs 엔드포인트가 없다"


# ==============================================================================
# AC-2: POST /api/v1/pipeline/trigger 엔드포인트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PipelineTriggerEndpoint:
    """AC-2: POST /api/v1/pipeline/trigger — 정상 응답, 스키마 검증 실패."""

    def test_trigger_success_returns_200_api_response(self, client: TestClient):
        """[P0] 유효한 요청 시 200 + APIResponse[PipelineTriggerResponse] 반환."""
        exp_id = str(uuid4())
        pipeline_run_id = uuid4()

        # PipelineService.trigger_pipeline을 Mock
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_trigger = AsyncMock()

            from core.schemas.pipeline import PipelineTriggerResponse

            mock_trigger.return_value = PipelineTriggerResponse(
                pipeline_run_id=pipeline_run_id,
                status="pending",
            )
            mock_instance.trigger_pipeline = mock_trigger

            response = client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": exp_id},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["pipeline_run_id"] == str(pipeline_run_id)
        assert body["data"]["status"] == "pending"

    def test_trigger_missing_experiment_id_returns_422(self, client: TestClient):
        """[P0] experiment_id 누락 시 422 응답."""
        response = client.post("/api/v1/pipeline/trigger", json={})
        assert response.status_code == 422

    def test_trigger_service_error_returns_error_response(self, api_client: TestClient):
        """[P0] PipelineService에서 PipelineError 발생 시 에러 응답."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.trigger_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="experiment not found",
                    error_code="EXPERIMENT_NOT_FOUND",
                )
            )

            response = api_client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": str(uuid4())},
            )

        # PipelineError는 ARFBaseError → 전역 에러 핸들러에서 처리
        assert response.status_code in (400, 500)
        body = response.json()
        assert body["status"] == "error"


# ==============================================================================
# AC-4: GET /api/v1/pipeline/status/{pipeline_run_id} 엔드포인트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4PipelineStatusEndpoint:
    """AC-4: GET /api/v1/pipeline/status/{id} — 정상 응답, 미존재."""

    def test_status_success_returns_200_api_response(self, client: TestClient):
        """[P0] 존재하는 pipeline_run_id로 200 + APIResponse[PipelineStatusResponse] 반환."""
        pipeline_run_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value

            from core.schemas.pipeline import PipelineStatusResponse

            mock_instance.get_pipeline_status = AsyncMock(
                return_value=PipelineStatusResponse(
                    pipeline_run_id=pipeline_run_id,
                    experiment_id=uuid4(),
                    status="running",
                    current_stage="m1",
                    m1_progress=50,
                    m2_progress=0,
                    m3_progress=0,
                    m1_status="running",
                    m2_status="pending",
                    m3_status="pending",
                )
            )

            response = client.get(f"/api/v1/pipeline/status/{pipeline_run_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        data = body["data"]
        assert data["pipeline_run_id"] == str(pipeline_run_id)
        assert data["status"] == "running"
        assert data["m1_progress"] == 50

    def test_status_not_found_returns_pipeline_error(self, api_client: TestClient):
        """[P0] 미존재 pipeline_run_id → PipelineError(PIPELINE_NOT_FOUND)."""
        fake_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.get_pipeline_status = AsyncMock(
                side_effect=PipelineError(
                    message="pipeline not found",
                    error_code="PIPELINE_NOT_FOUND",
                )
            )

            response = api_client.get(f"/api/v1/pipeline/status/{fake_id}")

        assert response.status_code in (400, 404, 500)
        body = response.json()
        assert body["status"] == "error"

    def test_status_response_includes_progress_fields(self, client: TestClient):
        """[P0] 응답에 m1/m2/m3_progress, started_at, estimated_completion_at 필드 포함."""
        from datetime import datetime, timezone

        pipeline_run_id = uuid4()
        now = datetime.now(timezone.utc)

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value

            from core.schemas.pipeline import PipelineStatusResponse

            mock_instance.get_pipeline_status = AsyncMock(
                return_value=PipelineStatusResponse(
                    pipeline_run_id=pipeline_run_id,
                    experiment_id=uuid4(),
                    status="running",
                    current_stage="m2",
                    m1_progress=100,
                    m2_progress=30,
                    m3_progress=0,
                    m1_status="completed",
                    m2_status="running",
                    m3_status="pending",
                    started_at=now,
                    estimated_completion_at=now,
                )
            )

            response = client.get(f"/api/v1/pipeline/status/{pipeline_run_id}")

        data = response.json()["data"]
        assert "m1_progress" in data
        assert "m2_progress" in data
        assert "m3_progress" in data
        assert "started_at" in data
        assert "estimated_completion_at" in data


# ==============================================================================
# AC-4 보강: GET /api/v1/pipeline/runs 엔드포인트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4PipelineRunsEndpoint:
    """AC-4 보강: GET /api/v1/pipeline/runs — 최근 실행 목록 조회."""

    def test_runs_returns_200_with_list(self, client: TestClient):
        """[P0] 200 + APIResponse[list[PipelineStatusResponse]] 반환."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.list_pipeline_runs = AsyncMock(return_value=[])

            response = client.get("/api/v1/pipeline/runs")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert isinstance(body["data"], list)

    def test_runs_empty_returns_empty_list(self, client: TestClient):
        """[P0] 파이프라인 실행 없을 때 빈 리스트 반환."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.list_pipeline_runs = AsyncMock(return_value=[])

            response = client.get("/api/v1/pipeline/runs")

        assert response.json()["data"] == []


# ==============================================================================
# Settings 라우터 등록 확인 (DI 배선 검증)
# ==============================================================================


@pytest.mark.acceptance
class TestSettingsRouterRegistration:
    """DI 배선: settings 라우터가 app에 등록되어 /api/v1/settings 경로 사용 가능."""

    def test_settings_router_in_app_routes(self, client: TestClient):
        """[P0] /api/v1/settings prefix 라우터가 앱에 등록되어 있다."""
        routes = [route.path for route in client.app.routes]
        settings_routes = [r for r in routes if "/api/v1/settings" in r]
        assert len(settings_routes) > 0, "settings 라우터가 앱에 등록되지 않았다"
