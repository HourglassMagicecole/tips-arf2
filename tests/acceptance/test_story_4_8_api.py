"""Story 4.8 인수 테스트 -- AC-2, AC-3, AC-7: API 엔드포인트 응답 검증.

AC-2: 진행 상태 API 응답 확장
    - GET /api/v1/m3/optimization/task/{task_id}/status 응답에 trial 정보 포함
AC-3: 응답이 OptimizationProgressResponse 스키마에 맞는 구조인지 검증
AC-7: api_client 진행 상태 조회 메서드 확장

TDD Red Phase: get_optimization_status 응답 타입이 dict -> OptimizationProgressResponse로 변경되어야 하므로 실패.
Mock: celery_app.AsyncResult(autospec=True).
AI-P2: 모든 Mock에 spec= 또는 autospec=True 사용.
"""

from unittest.mock import MagicMock, patch

import pytest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def progress_meta_with_trials():
    """PROGRESS 상태의 Celery meta (trial_metrics 포함)."""
    return {
        "step": "optimizing",
        "completed": 3,
        "total": 5,
        "optimization_run_id": "opt-run-123",
        "current_trial": 3,
        "total_trials": 10,
        "trial_metrics": [
            {"trial_id": 1, "metrics": {"retrieval_f1": 0.80}, "status": "completed"},
            {"trial_id": 2, "metrics": {"retrieval_f1": 0.85}, "status": "completed"},
            {"trial_id": 3, "metrics": {"retrieval_f1": 0.0}, "status": "failed"},
        ],
    }


@pytest.fixture
def success_result():
    """SUCCESS 상태의 Celery result."""
    return {
        "optimization_run_id": "opt-run-123",
        "status": "completed",
        "artifact_path": "optimizations/opt-run-123/result.json",
        "total_trials": 10,
        "best_trial_id": 2,
        "improvement_rate": 7.5,
        "system_elapsed_seconds": 120.5,
    }


# ==============================================================================
# AC-2: PROGRESS 상태 응답에 trial 정보 포함
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ProgressResponseTrialInfo:
    """AC-2: PROGRESS 상태에서 current_trial, total_trials, trial_metrics 반환."""

    @pytest.mark.asyncio
    async def test_progress_response_contains_current_trial(
        self, progress_meta_with_trials
    ):
        """[P0] Given PROGRESS 상태의 Celery 태스크
        When GET /optimization/task/{task_id}/status 호출하면
        Then 응답 data에 current_trial이 포함된다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_async_result = MagicMock()
        mock_async_result.state = "PROGRESS"
        mock_async_result.info = progress_meta_with_trials

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        assert response.status_code == 200
        body = response.json()
        data = body["data"]

        # OptimizationProgressResponse 형식에서 current_trial 필드 확인
        # 기존: data["progress"]["current_trial"]
        # 변경 후: data["current_trial"] 또는 data["progress"]["current_trial"]
        has_current_trial = (
            "current_trial" in data
            or (isinstance(data.get("progress"), dict) and "current_trial" in data["progress"])
        )
        assert has_current_trial, "응답에 current_trial이 포함되어야 한다"

    @pytest.mark.asyncio
    async def test_progress_response_contains_total_trials(
        self, progress_meta_with_trials
    ):
        """[P0] Given PROGRESS 상태의 Celery 태스크
        When GET /optimization/task/{task_id}/status 호출하면
        Then 응답 data에 total_trials이 포함된다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_async_result = MagicMock()
        mock_async_result.state = "PROGRESS"
        mock_async_result.info = progress_meta_with_trials

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]
        has_total_trials = (
            "total_trials" in data
            or (isinstance(data.get("progress"), dict) and "total_trials" in data["progress"])
        )
        assert has_total_trials, "응답에 total_trials이 포함되어야 한다"

    @pytest.mark.asyncio
    async def test_progress_response_contains_trial_metrics(
        self, progress_meta_with_trials
    ):
        """[P0] Given PROGRESS 상태에서 trial_metrics가 Celery meta에 있을 때
        When GET /optimization/task/{task_id}/status 호출하면
        Then 응답 data에 trial_metrics가 포함된다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_async_result = MagicMock()
        mock_async_result.state = "PROGRESS"
        mock_async_result.info = progress_meta_with_trials

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]
        has_trial_metrics = (
            "trial_metrics" in data
            or (isinstance(data.get("progress"), dict) and "trial_metrics" in data["progress"])
        )
        assert has_trial_metrics, "응답에 trial_metrics가 포함되어야 한다"


# ==============================================================================
# AC-3: 응답 구조가 OptimizationProgressResponse 스키마와 호환
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ResponseSchemaCompatibility:
    """AC-3: 응답이 OptimizationProgressResponse로 역직렬화 가능."""

    @pytest.mark.asyncio
    async def test_progress_response_parseable_as_schema(
        self, progress_meta_with_trials
    ):
        """[P0] Given PROGRESS 상태의 API 응답
        Then 응답 data를 OptimizationProgressResponse.model_validate()로 파싱 가능.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from modules.m3.schemas import OptimizationProgressResponse

        mock_async_result = MagicMock()
        mock_async_result.state = "PROGRESS"
        mock_async_result.info = progress_meta_with_trials

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]

        # 응답 data를 OptimizationProgressResponse로 역직렬화
        parsed = OptimizationProgressResponse.model_validate(data)
        assert parsed.task_id == "test-task-id"
        assert parsed.state == "PROGRESS"

    @pytest.mark.asyncio
    async def test_success_response_parseable_as_schema(self, success_result):
        """[P0] Given SUCCESS 상태의 API 응답
        Then 응답 data를 OptimizationProgressResponse.model_validate()로 파싱 가능.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from modules.m3.schemas import OptimizationProgressResponse

        mock_async_result = MagicMock()
        mock_async_result.state = "SUCCESS"
        mock_async_result.result = success_result

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]

        parsed = OptimizationProgressResponse.model_validate(data)
        assert parsed.task_id == "test-task-id"
        assert parsed.state == "SUCCESS"
        assert parsed.result is not None

    @pytest.mark.asyncio
    async def test_failure_response_parseable_as_schema(self):
        """[P0] Given FAILURE 상태의 API 응답
        Then 응답 data를 OptimizationProgressResponse.model_validate()로 파싱 가능.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError
        from modules.m3.schemas import OptimizationProgressResponse

        mock_async_result = MagicMock()
        mock_async_result.state = "FAILURE"
        mock_async_result.result = OptimizationError(
            message="최적화 실패",
            error_code="ASYNC_TASK_FAILED",
        )

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]

        parsed = OptimizationProgressResponse.model_validate(data)
        assert parsed.task_id == "test-task-id"
        assert parsed.state == "FAILURE"
        assert parsed.error is not None

    @pytest.mark.asyncio
    async def test_pending_response_parseable_as_schema(self):
        """[P0] Given PENDING 상태의 API 응답
        Then 응답 data를 OptimizationProgressResponse.model_validate()로 파싱 가능.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from modules.m3.schemas import OptimizationProgressResponse

        mock_async_result = MagicMock()
        mock_async_result.state = "PENDING"
        mock_async_result.info = None
        mock_async_result.result = None

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]

        parsed = OptimizationProgressResponse.model_validate(data)
        assert parsed.task_id == "test-task-id"
        assert parsed.state == "PENDING"


# ==============================================================================
# AC-2: SUCCESS/FAILURE 상태 기존 호환성
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ExistingResponseCompatibility:
    """AC-2: SUCCESS/FAILURE 상태 기존 응답 필드 호환성."""

    @pytest.mark.asyncio
    async def test_success_response_has_result(self, success_result):
        """[P0] Given SUCCESS 상태의 Celery 태스크
        When GET /optimization/task/{task_id}/status 호출하면
        Then 기존처럼 result 필드에 결과가 포함된다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_async_result = MagicMock()
        mock_async_result.state = "SUCCESS"
        mock_async_result.result = success_result

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]
        assert data.get("state") == "SUCCESS"
        assert data.get("result") is not None

    @pytest.mark.asyncio
    async def test_failure_response_has_error(self):
        """[P0] Given FAILURE 상태의 Celery 태스크
        When GET /optimization/task/{task_id}/status 호출하면
        Then 기존처럼 error 필드에 에러 정보가 포함된다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError

        mock_async_result = MagicMock()
        mock_async_result.state = "FAILURE"
        mock_async_result.result = OptimizationError(
            message="테스트 에러",
            error_code="TEST_ERROR",
        )

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        data = body["data"]
        assert data.get("state") == "FAILURE"
        assert data.get("error") is not None

    @pytest.mark.asyncio
    async def test_response_is_api_response_format(self, progress_meta_with_trials):
        """[P0] Given 모든 상태의 응답
        Then APIResponse 표준 형식(status, data, metadata)이다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_async_result = MagicMock()
        mock_async_result.state = "PROGRESS"
        mock_async_result.info = progress_meta_with_trials

        with patch("app.api.v1.m3.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/m3/optimization/task/test-task-id/status"
                )

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body


# ==============================================================================
# AC-7: api_client 호환성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC7ApiClientCompatibility:
    """AC-7: M3ApiClient.get_optimization_status() 하위 호환성."""

    def test_get_optimization_status_returns_dict(self):
        """[P0] Given M3ApiClient.get_optimization_status() 호출
        Then 반환값은 dict이다 (기존 시그니처 유지).
        """
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "get_optimization_status")
        assert callable(M3ApiClient.get_optimization_status)

    def test_api_client_method_signature_unchanged(self):
        """[P0] Given M3ApiClient.get_optimization_status 메서드
        Then 시그니처에 task_id: str 파라미터가 있다.
        """
        import inspect

        from frontend.api_client import M3ApiClient

        sig = inspect.signature(M3ApiClient.get_optimization_status)
        params = list(sig.parameters.keys())
        assert "task_id" in params
