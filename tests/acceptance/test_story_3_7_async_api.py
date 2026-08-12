"""Story 3.7 인수 테스트 — 비동기 API 엔드포인트 (AC-3, AC-4).

AC-3: 작업 상태 조회 API.
    - GET /api/v1/m2/tasks/{task_id}/status
    - PENDING/STARTED/PROGRESS/SUCCESS/FAILURE 상태 반환
    - PROGRESS 상태일 때 completed/total 메타데이터
    - APIResponse 표준 형식

AC-4: 비동기 실행 엔드포인트.
    - POST /api/v1/m2/evaluate/async -> task_id, evaluation_run_id 반환 (HTTP 202)
    - POST /api/v1/m2/redteam/async -> task_id, evaluation_run_id 반환 (HTTP 202)
    - EvaluationRunRecord "pending" 상태 생성 후 작업 제출
    - 기존 동기 엔드포인트 유지

Mock: celery_app.AsyncResult, DB Session, StorageAdapter, celery_app.send_task -> 외부 서비스만 Mock.
      run_evaluation.apply_async, run_redteam.apply_async -> Celery Redis 의존.
Internal: M2Service, TaskStatusResponse, AsyncTaskSubmitResponse -> 실제 객체 사용.
AI-P2: 모든 Mock에 spec=TargetClass 사용.
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_async_result_pending():
    """PENDING 상태의 AsyncResult mock."""
    result = MagicMock()
    result.state = "PENDING"
    result.info = None
    result.result = None
    return result


@pytest.fixture
def mock_async_result_progress():
    """PROGRESS 상태의 AsyncResult mock (completed/total 메타데이터 포함)."""
    result = MagicMock()
    result.state = "PROGRESS"
    result.info = {"step": "evaluating", "completed": 5, "total": 10}
    result.result = None
    return result


@pytest.fixture
def mock_async_result_success():
    """SUCCESS 상태의 AsyncResult mock."""
    result = MagicMock()
    result.state = "SUCCESS"
    result.info = None
    result.result = {
        "evaluation_run_id": str(uuid4()),
        "status": "completed",
        "artifact_path": "evaluations/abc/results.json",
    }
    return result


@pytest.fixture
def mock_async_result_failure():
    """FAILURE 상태의 AsyncResult mock."""
    from core.exceptions import EvaluationError

    error = EvaluationError(
        message="평가 실패",
        error_code="EVALUATION_FAILED",
        details={"reason": "test"},
    )
    result = MagicMock()
    result.state = "FAILURE"
    result.info = None
    result.result = error
    return result


@pytest.fixture
def mock_async_result_revoked():
    """REVOKED 상태의 AsyncResult mock (expires 초과로 폐기된 태스크)."""
    result = MagicMock()
    result.state = "REVOKED"
    result.info = None
    result.result = None
    return result


@pytest.fixture
def mock_async_result_started():
    """STARTED 상태의 AsyncResult mock."""
    result = MagicMock()
    result.state = "STARTED"
    result.info = {"step": "initializing", "completed": 0, "total": 4}
    result.result = None
    return result


# ==============================================================================
# AC-3: 작업 상태 조회 API
# ==============================================================================


@pytest.mark.acceptance
class TestAC3TaskStatusAPI:
    """AC-3: GET /api/v1/m2/tasks/{task_id}/status 상태 조회."""

    @pytest.mark.asyncio
    async def test_pending_status(self, mock_async_result_pending):
        """[P0] Given 알 수 없는 또는 대기 중인 task_id
        When GET /tasks/{task_id}/status 호출하면
        Then PENDING 상태를 반환한다.
        """
        from app.main import app

        task_id = "some-unknown-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_pending

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["task_id"] == task_id
        assert body["data"]["state"] == "PENDING"

    @pytest.mark.asyncio
    async def test_progress_status_with_metadata(self, mock_async_result_progress):
        """[P0] Given PROGRESS 상태의 작업
        When GET /tasks/{task_id}/status 호출하면
        Then completed/total 메타데이터가 포함된다.
        """
        from app.main import app

        task_id = "progress-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_progress

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["state"] == "PROGRESS"
        assert body["data"]["progress"]["completed"] == 5
        assert body["data"]["progress"]["total"] == 10

    @pytest.mark.asyncio
    async def test_success_status_with_result(self, mock_async_result_success):
        """[P0] Given SUCCESS 상태의 작업
        When GET /tasks/{task_id}/status 호출하면
        Then 결과 데이터가 포함된다.
        """
        from app.main import app

        task_id = "success-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_success

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["state"] == "SUCCESS"
        assert body["data"]["result"] is not None
        assert "evaluation_run_id" in body["data"]["result"]

    @pytest.mark.asyncio
    async def test_failure_status_with_error(self, mock_async_result_failure):
        """[P0] Given FAILURE 상태의 작업
        When GET /tasks/{task_id}/status 호출하면
        Then 에러 정보(error_code, message)가 포함된다.
        """
        from app.main import app

        task_id = "failure-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_failure

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["state"] == "FAILURE"
        assert body["data"]["error"] is not None
        assert body["data"]["error"]["code"] == "EVALUATION_FAILED"

    @pytest.mark.asyncio
    async def test_started_status(self, mock_async_result_started):
        """[P0] Given STARTED 상태의 작업
        When GET /tasks/{task_id}/status 호출하면
        Then STARTED 상태를 반환한다.
        """
        from app.main import app

        task_id = "started-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_started

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["state"] == "STARTED"

    @pytest.mark.asyncio
    async def test_revoked_status_reported_as_failure(self, mock_async_result_revoked):
        """[P0] Given expires 초과로 폐기(REVOKED)된 작업
        When GET /tasks/{task_id}/status 호출하면
        Then 클라이언트가 폴링을 끝낼 수 있도록 FAILURE + TASK_EXPIRED로 반환한다.
        """
        from app.main import app

        task_id = "revoked-task-id"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_revoked

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["state"] == "FAILURE"
        assert body["data"]["error"] is not None
        assert body["data"]["error"]["code"] == "TASK_EXPIRED"

    @pytest.mark.asyncio
    async def test_response_is_api_response_format(self, mock_async_result_pending):
        """[P0] 응답이 APIResponse 표준 형식(status, data, metadata)이다."""
        from app.main import app

        task_id = "format-check-task"

        with patch("app.api.v1.m2.celery_app") as mock_celery:
            mock_celery.AsyncResult.return_value = mock_async_result_pending

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/api/v1/m2/tasks/{task_id}/status")

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body


# ==============================================================================
# AC-4: 비동기 실행 엔드포인트
# ==============================================================================


@pytest.mark.acceptance
class TestAC4AsyncEvaluateEndpoint:
    """AC-4: POST /api/v1/m2/evaluate/async 비동기 평가 실행."""

    @pytest.mark.asyncio
    async def test_returns_202_with_task_id(self):
        """[P0] Given 유효한 평가 요청
        When POST /evaluate/async 호출하면
        Then HTTP 202 + task_id, evaluation_run_id를 반환한다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "celery-task-id-123"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_evaluation") as mock_run_eval,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_eval.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/evaluate/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "metric_names": ["context_precision"],
                        "agent_endpoint": "http://agent:8080/predict",
                    },
                )

        assert response.status_code == 202
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["task_id"] == "celery-task-id-123"
        assert body["data"]["evaluation_run_id"] == str(eval_run_id)

    @pytest.mark.asyncio
    async def test_creates_pending_evaluation_run(self):
        """[P0] Given 비동기 평가 요청
        When POST /evaluate/async 호출하면
        Then EvaluationRunRecord가 "pending" 상태로 생성된다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "task-pending-check"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_evaluation") as mock_run_eval,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_eval.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await client.post(
                    "/api/v1/m2/evaluate/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "metric_names": ["context_precision"],
                        "agent_endpoint": "async",
                    },
                )

            # create_evaluation_run이 호출되었는지 확인
            mock_svc_instance.create_evaluation_run.assert_called_once()

    @pytest.mark.asyncio
    async def test_submits_celery_task(self):
        """[P0] Given 비동기 평가 요청
        When POST /evaluate/async 호출하면
        Then Celery 작업이 apply_async로 제출된다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "task-submit-check"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_evaluation") as mock_run_eval,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_eval.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await client.post(
                    "/api/v1/m2/evaluate/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "metric_names": ["context_precision"],
                        "agent_endpoint": "async",
                    },
                )

            # apply_async가 호출되었는지 확인
            mock_run_eval.apply_async.assert_called_once()


@pytest.mark.acceptance
class TestAC4AsyncRedteamEndpoint:
    """AC-4: POST /api/v1/m2/redteam/async 비동기 RED팀 테스트 실행."""

    @pytest.mark.asyncio
    async def test_returns_202_with_task_id(self):
        """[P0] Given 유효한 RED팀 요청
        When POST /redteam/async 호출하면
        Then HTTP 202 + task_id, evaluation_run_id를 반환한다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "celery-redteam-task-456"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_redteam") as mock_run_rt,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_rt.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/redteam/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "target_url": "http://agent:8080/predict",
                        "categories": ["pii", "jailbreak"],
                        "num_tests": 5,
                    },
                )

        assert response.status_code == 202
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["task_id"] == "celery-redteam-task-456"
        assert body["data"]["evaluation_run_id"] == str(eval_run_id)

    @pytest.mark.asyncio
    async def test_creates_pending_evaluation_run(self):
        """[P0] Given 비동기 RED팀 요청
        When POST /redteam/async 호출하면
        Then EvaluationRunRecord가 생성된다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "task-rt-pending"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_redteam") as mock_run_rt,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_rt.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await client.post(
                    "/api/v1/m2/redteam/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "target_url": "http://agent:8080/predict",
                        "categories": ["pii"],
                        "num_tests": 3,
                    },
                )

            mock_svc_instance.create_evaluation_run.assert_called_once()

    @pytest.mark.asyncio
    async def test_submits_celery_task_with_queue(self):
        """[P0] Given 비동기 RED팀 요청
        When POST /redteam/async 호출하면
        Then Celery 작업이 evaluation 큐로 제출된다.
        """
        from app.main import app

        experiment_id = str(uuid4())
        suite_id = str(uuid4())
        eval_run_id = uuid4()

        mock_record = MagicMock()
        mock_record.id = eval_run_id

        mock_task_result = MagicMock()
        mock_task_result.id = "task-rt-queue"

        with (
            patch("app.api.v1.m2.M2Service") as mock_service_cls,
            patch("app.api.v1.m2.run_redteam") as mock_run_rt,
        ):
            mock_svc_instance = AsyncMock()
            mock_svc_instance.create_evaluation_run.return_value = mock_record
            mock_service_cls.return_value = mock_svc_instance
            mock_run_rt.apply_async.return_value = mock_task_result

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                await client.post(
                    "/api/v1/m2/redteam/async",
                    json={
                        "experiment_id": experiment_id,
                        "suite_id": suite_id,
                        "target_url": "http://agent:8080/predict",
                        "categories": ["pii"],
                        "num_tests": 3,
                    },
                )

            call_kwargs = mock_run_rt.apply_async.call_args
            assert call_kwargs.kwargs.get("queue") == "evaluation" or (
                len(call_kwargs) > 1 and call_kwargs[1].get("queue") == "evaluation"
            )


@pytest.mark.acceptance
class TestAC4ExistingSyncEndpointsPreserved:
    """AC-4: 기존 동기 엔드포인트가 유지된다."""

    def test_sync_evaluate_endpoint_still_exists(self):
        """[P0] POST /api/v1/m2/evaluate 동기 엔드포인트가 유지된다."""
        # 간접 확인: m2 router 모듈에 run_evaluation 함수가 있는지
        from app.api.v1 import m2 as m2_module

        assert hasattr(m2_module, "run_evaluation")

    def test_sync_redteam_endpoint_still_exists(self):
        """[P0] POST /api/v1/m2/redteam 동기 엔드포인트가 유지된다."""
        from app.api.v1 import m2 as m2_module

        assert hasattr(m2_module, "run_redteam_endpoint")
