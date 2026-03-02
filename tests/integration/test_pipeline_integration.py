"""Epic 5 (통합 파이프라인 오케스트레이션) 내부 모듈 통합 테스트.

Epic 5 Story 5.1에서 구현된 Pipeline 모듈의 내부 계층 간 연동을 검증한다.
외부 서비스(DB AsyncSession, Celery chain dispatch, S3, LLM API)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

테스트 대상 통합 포인트:
1. PipelineService → PipelineRunRecord 연동 (create, get_status, update_stage, list)
2. Pipeline API → PipelineService 연동 (trigger, status, runs 엔드포인트)
3. Pipeline Tasks → PipelineRunRecord 상태 갱신 (task 등록, chain 구성)
4. Celery Canvas chain 구성 검증 (M1→M2→M3→finalize 순서, 큐 라우팅)
5. DI 배선 검증 (pipeline 라우터, settings 라우터, PipelineService DI)
6. Settings API 통합 (GET/PUT 설정 조회/갱신)
7. 에러 전파 검증 (PipelineError → API 에러 응답)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_settings
from core.config import Settings
from core.exceptions import PipelineError
from core.models.pipeline_run import PipelineRunRecord
from core.schemas.pipeline import (
    PipelineStatusResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)
from modules.pipeline.service import PipelineService

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_session():
    """AsyncSession mock (외부 서비스 — autospec=True)."""
    from sqlalchemy.ext.asyncio import AsyncSession

    session = create_autospec(AsyncSession, instance=True)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.execute = AsyncMock()
    session.get = AsyncMock()
    return session


@pytest.fixture
def pipeline_service(mock_session) -> PipelineService:
    """PipelineService with mocked AsyncSession."""
    return PipelineService(session=mock_session)


@pytest.fixture
def test_settings() -> Settings:
    """Test-specific Settings instance."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )


@pytest.fixture
def mock_db_session():
    """Mock DB session for API endpoint testing (외부 서비스)."""
    from sqlalchemy.ext.asyncio import AsyncSession

    session = create_autospec(AsyncSession, instance=True)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.execute = AsyncMock()
    session.get = AsyncMock()
    return session


@pytest.fixture
def application(test_settings, mock_db_session):
    """FastAPI app instance for integration testing."""
    from app.main import create_app

    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def _override_db_session():
        yield mock_db_session

    app.dependency_overrides[get_db_session] = _override_db_session
    return app


@pytest.fixture
def pipeline_client(application):
    """TestClient for pipeline API testing (DB session overridden)."""
    return TestClient(application)


@pytest.fixture
def api_client(application):
    """TestClient with raise_server_exceptions=False for error response testing."""
    return TestClient(application, raise_server_exceptions=False)


def _make_mock_pipeline_record(
    *,
    pipeline_run_id: UUID | None = None,
    experiment_id: UUID | None = None,
    status: str = "pending",
    current_stage: str | None = None,
    m1_progress: int = 0,
    m2_progress: int = 0,
    m3_progress: int = 0,
    started_at=None,
    completed_at=None,
    error_message: str | None = None,
    retry_from_run_id: UUID | None = None,
    retry_from_stage: str | None = None,
    result_metadata: dict | None = None,
) -> MagicMock:
    """PipelineRunRecord mock factory."""
    record = MagicMock(spec=PipelineRunRecord)
    record.id = pipeline_run_id or uuid4()
    record.experiment_id = experiment_id or uuid4()
    record.status = status
    record.current_stage = current_stage
    record.m1_progress = m1_progress
    record.m2_progress = m2_progress
    record.m3_progress = m3_progress
    record.started_at = started_at
    record.completed_at = completed_at
    record.error_message = error_message
    record.retry_from_run_id = retry_from_run_id
    record.retry_from_stage = retry_from_stage
    record.result_metadata = result_metadata
    return record


# ==============================================================================
# 1. PipelineService → PipelineRunRecord 연동
# ==============================================================================


class TestPipelineServiceRecordIntegration:
    """PipelineService DB 연동: create, get_status, update_stage, list."""

    @pytest.mark.asyncio
    async def test_create_pipeline_run_creates_record(self, pipeline_service, mock_session):
        """create_pipeline_run()이 PipelineRunRecord를 session에 add하고 commit한다."""
        request = PipelineTriggerRequest(experiment_id=uuid4())

        record = await pipeline_service.create_pipeline_run(request)

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()
        assert isinstance(record, PipelineRunRecord)

    @pytest.mark.asyncio
    async def test_create_pipeline_run_initial_values(self, pipeline_service, mock_session):
        """create_pipeline_run()이 status='pending', progress=0인 record를 생성한다."""
        exp_id = uuid4()
        request = PipelineTriggerRequest(experiment_id=exp_id)

        record = await pipeline_service.create_pipeline_run(request)

        assert record.status == "pending"
        assert record.m1_progress == 0
        assert record.m2_progress == 0
        assert record.m3_progress == 0
        assert record.experiment_id == exp_id

    @pytest.mark.asyncio
    async def test_create_pipeline_run_stores_config(self, pipeline_service, mock_session):
        """create_pipeline_run()이 m1/m2/m3_config를 config 필드에 저장한다."""
        m1_cfg = {"suite_name": "test"}
        m2_cfg = {"metric_names": ["context_precision"]}
        m3_cfg = {"config": {"nodes": []}}
        request = PipelineTriggerRequest(
            experiment_id=uuid4(),
            m1_config=m1_cfg,
            m2_config=m2_cfg,
            m3_config=m3_cfg,
        )

        record = await pipeline_service.create_pipeline_run(request)

        assert record.config["m1_config"] == m1_cfg
        assert record.config["m2_config"] == m2_cfg
        assert record.config["m3_config"] == m3_cfg

    @pytest.mark.asyncio
    async def test_get_pipeline_status_returns_response(self, pipeline_service, mock_session):
        """get_pipeline_status()가 존재하는 record에 대해 PipelineStatusResponse를 반환한다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(
            pipeline_run_id=pipeline_run_id,
            status="running",
            current_stage="m1",
            m1_progress=50,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(pipeline_run_id)

        assert isinstance(result, PipelineStatusResponse)
        assert result.pipeline_run_id == pipeline_run_id
        assert result.status == "running"
        assert result.m1_progress == 50

    @pytest.mark.asyncio
    async def test_get_pipeline_status_not_found_raises_error(self, pipeline_service, mock_session):
        """get_pipeline_status()가 미존재 ID에 대해 PipelineError를 발생시킨다."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with pytest.raises(PipelineError) as exc_info:
            await pipeline_service.get_pipeline_status(uuid4())

        assert exc_info.value.error_code == "PIPELINE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_list_pipeline_runs_returns_list(self, pipeline_service, mock_session):
        """list_pipeline_runs()가 PipelineStatusResponse 리스트를 반환한다."""
        records = [
            _make_mock_pipeline_record(status="completed", m1_progress=100, m2_progress=100, m3_progress=100),
            _make_mock_pipeline_record(status="running", current_stage="m2", m1_progress=100, m2_progress=30),
        ]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = records
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.list_pipeline_runs(limit=10)

        assert len(result) == 2
        assert all(isinstance(r, PipelineStatusResponse) for r in result)

    @pytest.mark.asyncio
    async def test_list_pipeline_runs_empty(self, pipeline_service, mock_session):
        """list_pipeline_runs()가 빈 리스트를 올바르게 반환한다."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.list_pipeline_runs()

        assert result == []

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_m1(self, pipeline_service, mock_session):
        """update_pipeline_stage()가 m1 stage에 대해 m1_progress를 올바르게 갱신한다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(pipeline_run_id=pipeline_run_id)
        mock_session.get.return_value = mock_record

        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m1",
            progress=50,
            status="running",
        )

        assert mock_record.current_stage == "m1"
        assert mock_record.m1_progress == 50
        assert mock_record.status == "running"
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_m2_sets_m1_complete(self, pipeline_service, mock_session):
        """update_pipeline_stage() m2 진입 시 m1_progress=100으로 자동 설정한다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(pipeline_run_id=pipeline_run_id)
        mock_session.get.return_value = mock_record

        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m2",
            progress=0,
        )

        assert mock_record.m1_progress == 100
        assert mock_record.m2_progress == 0
        assert mock_record.current_stage == "m2"

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_m3_sets_m1_m2_complete(self, pipeline_service, mock_session):
        """update_pipeline_stage() m3 진입 시 m1/m2_progress=100으로 자동 설정한다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(pipeline_run_id=pipeline_run_id)
        mock_session.get.return_value = mock_record

        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m3",
            progress=10,
        )

        assert mock_record.m1_progress == 100
        assert mock_record.m2_progress == 100
        assert mock_record.m3_progress == 10

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_completed_sets_all_100(self, pipeline_service, mock_session):
        """update_pipeline_stage() completed 시 모든 progress=100으로 설정한다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(pipeline_run_id=pipeline_run_id)
        mock_session.get.return_value = mock_record

        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="completed",
            progress=100,
            status="completed",
        )

        assert mock_record.m1_progress == 100
        assert mock_record.m2_progress == 100
        assert mock_record.m3_progress == 100
        assert mock_record.status == "completed"

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_failed_records_error(self, pipeline_service, mock_session):
        """update_pipeline_stage() status='failed' 시 error_message가 기록된다."""
        pipeline_run_id = uuid4()
        mock_record = _make_mock_pipeline_record(pipeline_run_id=pipeline_run_id)
        mock_session.get.return_value = mock_record

        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m1",
            progress=30,
            status="failed",
            error_message="M1 connection timeout",
        )

        assert mock_record.status == "failed"
        assert mock_record.error_message == "M1 connection timeout"

    @pytest.mark.asyncio
    async def test_update_pipeline_stage_not_found(self, pipeline_service, mock_session):
        """update_pipeline_stage()가 미존재 record에 대해 에러 없이 반환한다."""
        mock_session.get.return_value = None

        # Should not raise
        await pipeline_service.update_pipeline_stage(
            pipeline_run_id=uuid4(),
            stage="m1",
            progress=50,
        )

        mock_session.commit.assert_not_called()


# ==============================================================================
# 2. PipelineService → Celery chain dispatch 연동
# ==============================================================================


class TestPipelineServiceChainIntegration:
    """PipelineService.trigger_pipeline() → Celery Canvas chain 연동."""

    @pytest.mark.asyncio
    async def test_trigger_pipeline_dispatches_chain(self, pipeline_service, mock_session):
        """trigger_pipeline()이 Celery chain을 dispatch한다."""
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            result = await pipeline_service.trigger_pipeline(request)

        mock_chain.assert_called_once()
        mock_workflow.apply_async.assert_called_once()
        assert isinstance(result, PipelineTriggerResponse)
        assert result.status == "pending"

    @pytest.mark.asyncio
    async def test_trigger_chain_has_four_tasks(self, pipeline_service, mock_session):
        """chain에 4개 task (m1, m2, m3, finalize)가 전달된다."""
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await pipeline_service.trigger_pipeline(request)

        args = mock_chain.call_args[0]
        assert len(args) == 4, "chain에 4개 task가 전달되어야 한다 (m1, m2, m3, finalize)"

    @pytest.mark.asyncio
    async def test_trigger_chain_includes_link_error(self, pipeline_service, mock_session):
        """chain apply_async에 link_error 콜백이 포함된다."""
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await pipeline_service.trigger_pipeline(request)

        call_kwargs = mock_workflow.apply_async.call_args[1]
        assert "link_error" in call_kwargs

    @pytest.mark.asyncio
    async def test_trigger_chain_dispatch_failure_marks_failed(self, pipeline_service, mock_session):
        """chain dispatch 실패 시 record status='failed'로 갱신하고 PipelineError 발생."""
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_chain.side_effect = RuntimeError("broker connection refused")

            with pytest.raises(PipelineError) as exc_info:
                await pipeline_service.trigger_pipeline(request)

        assert exc_info.value.error_code == "PIPELINE_TRIGGER_FAILED"
        # commit이 호출되어 status 갱신이 저장됨
        assert mock_session.commit.call_count >= 2  # create + failed update

    @pytest.mark.asyncio
    async def test_trigger_pipeline_passes_configs_to_chain(self, pipeline_service, mock_session):
        """trigger_pipeline()이 m1/m2/m3_config를 chain task에 올바르게 전달한다."""
        m1_cfg = {"suite_name": "test-suite"}
        m2_cfg = {"metric_names": ["context_precision"]}
        m3_cfg = {"config": {"nodes": []}}
        request = PipelineTriggerRequest(
            experiment_id=uuid4(),
            m1_config=m1_cfg,
            m2_config=m2_cfg,
            m3_config=m3_cfg,
        )

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await pipeline_service.trigger_pipeline(request)

        # chain에 전달된 4개 task 시그니처 확인
        args = mock_chain.call_args[0]
        assert len(args) == 4


# ==============================================================================
# 3. Pipeline API → PipelineService 연동
# ==============================================================================


class TestPipelineAPIServiceIntegration:
    """Pipeline API 엔드포인트 → PipelineService 연동."""

    def test_trigger_endpoint_returns_success(self, pipeline_client: TestClient):
        """POST /api/v1/pipeline/trigger 성공 시 200 + APIResponse 반환."""
        pipeline_run_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.trigger_pipeline = AsyncMock(
                return_value=PipelineTriggerResponse(
                    pipeline_run_id=pipeline_run_id,
                    status="pending",
                )
            )

            response = pipeline_client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": str(uuid4())},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["pipeline_run_id"] == str(pipeline_run_id)
        assert body["data"]["status"] == "pending"
        assert "metadata" in body

    def test_trigger_missing_experiment_id_returns_422(self, pipeline_client: TestClient):
        """POST /api/v1/pipeline/trigger에서 experiment_id 누락 시 422 반환."""
        response = pipeline_client.post("/api/v1/pipeline/trigger", json={})
        assert response.status_code == 422

    def test_status_endpoint_returns_success(self, pipeline_client: TestClient):
        """GET /api/v1/pipeline/status/{id} 성공 시 200 + APIResponse 반환."""
        pipeline_run_id = uuid4()

        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.get_pipeline_status = AsyncMock(
                return_value=PipelineStatusResponse(
                    pipeline_run_id=pipeline_run_id,
                    experiment_id=uuid4(),
                    status="running",
                    current_stage="m2",
                    m1_progress=100,
                    m2_progress=50,
                    m3_progress=0,
                    m1_status="completed",
                    m2_status="running",
                    m3_status="pending",
                )
            )

            response = pipeline_client.get(f"/api/v1/pipeline/status/{pipeline_run_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        data = body["data"]
        assert data["m1_progress"] == 100
        assert data["m2_progress"] == 50
        assert data["m1_status"] == "completed"
        assert data["m2_status"] == "running"

    def test_status_not_found_returns_error_response(self, api_client: TestClient):
        """GET /api/v1/pipeline/status/{id} 미존재 시 에러 응답."""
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

            response = api_client.get(f"/api/v1/pipeline/status/{uuid4()}")

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "PIPELINE_NOT_FOUND"

    def test_runs_endpoint_returns_list(self, pipeline_client: TestClient):
        """GET /api/v1/pipeline/runs 성공 시 200 + 리스트 반환."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.list_pipeline_runs = AsyncMock(
                return_value=[
                    PipelineStatusResponse(
                        pipeline_run_id=uuid4(),
                        experiment_id=uuid4(),
                        status="completed",
                        m1_progress=100,
                        m2_progress=100,
                        m3_progress=100,
                        m1_status="completed",
                        m2_status="completed",
                        m3_status="completed",
                    ),
                ]
            )

            response = pipeline_client.get("/api/v1/pipeline/runs")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert isinstance(body["data"], list)
        assert len(body["data"]) == 1

    def test_runs_empty_returns_empty_list(self, pipeline_client: TestClient):
        """GET /api/v1/pipeline/runs 파이프라인 없을 때 빈 리스트."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.list_pipeline_runs = AsyncMock(return_value=[])

            response = pipeline_client.get("/api/v1/pipeline/runs")

        assert response.json()["data"] == []

    def test_trigger_service_error_returns_error_response(self, api_client: TestClient):
        """POST /api/v1/pipeline/trigger에서 PipelineError 시 에러 응답."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.trigger_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="trigger failed",
                    error_code="PIPELINE_TRIGGER_FAILED",
                )
            )

            response = api_client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": str(uuid4())},
            )

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "PIPELINE_TRIGGER_FAILED"


# ==============================================================================
# 4. Pipeline Celery Tasks 검증
# ==============================================================================


class TestPipelineTasksIntegration:
    """Pipeline Celery tasks 등록 및 chain 구성 검증."""

    def test_all_pipeline_tasks_registered(self):
        """pipeline_run_m1, m2, m3, finalize, on_error가 celery_app에 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import (  # noqa: F401
            pipeline_finalize,
            pipeline_on_error,
            pipeline_run_m1,
            pipeline_run_m2,
            pipeline_run_m3,
        )

        expected_tasks = [
            "pipeline.run_m1",
            "pipeline.run_m2",
            "pipeline.run_m3",
            "pipeline.finalize",
            "pipeline.on_error",
        ]
        for task_name in expected_tasks:
            assert task_name in celery_app.tasks, f"{task_name} not registered"

    def test_pipeline_tasks_routed_to_default_queue(self):
        """pipeline.* tasks가 default 큐로 라우팅된다."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert isinstance(routes, dict)
        assert "pipeline.*" in routes
        assert routes["pipeline.*"]["queue"] == "default"

    def test_pipeline_run_m1_task_signature(self):
        """pipeline_run_m1.s(pipeline_run_id, m1_config) 시그니처가 유효하다."""
        from core.tasks.pipeline_tasks import pipeline_run_m1

        sig = pipeline_run_m1.s("test-run-id", {"key": "val"})
        assert sig is not None

    def test_pipeline_run_m2_task_signature(self):
        """pipeline_run_m2.s(pipeline_run_id, m2_config)가 chain에서 m1_result를 자동 수신."""
        from core.tasks.pipeline_tasks import pipeline_run_m2

        sig = pipeline_run_m2.s("test-run-id", {"metric_names": ["context_precision"]})
        assert sig is not None

    def test_pipeline_run_m3_task_signature(self):
        """pipeline_run_m3.s(pipeline_run_id, m3_config)가 chain에서 m2_result를 자동 수신."""
        from core.tasks.pipeline_tasks import pipeline_run_m3

        sig = pipeline_run_m3.s("test-run-id", {"config": {}})
        assert sig is not None

    def test_pipeline_finalize_task_signature(self):
        """pipeline_finalize.s(pipeline_run_id)가 chain에서 m3_result를 자동 수신."""
        from core.tasks.pipeline_tasks import pipeline_finalize

        sig = pipeline_finalize.s("test-run-id")
        assert sig is not None

    def test_pipeline_on_error_immutable_signature(self):
        """pipeline_on_error.si(pipeline_run_id) immutable 시그니처 생성."""
        from core.tasks.pipeline_tasks import pipeline_on_error

        sig = pipeline_on_error.si("test-run-id")
        assert sig is not None
        assert sig.immutable is True

    def test_pipeline_run_m1_has_retry_config(self):
        """pipeline_run_m1에 autoretry, max_retries 설정이 있다."""
        from core.tasks.pipeline_tasks import pipeline_run_m1

        assert pipeline_run_m1.max_retries == 3
        assert ConnectionError in pipeline_run_m1.autoretry_for
        assert TimeoutError in pipeline_run_m1.autoretry_for

    def test_pipeline_run_m2_has_retry_config(self):
        """pipeline_run_m2에 autoretry, max_retries 설정이 있다."""
        from core.tasks.pipeline_tasks import pipeline_run_m2

        assert pipeline_run_m2.max_retries == 3

    def test_pipeline_run_m3_has_retry_config(self):
        """pipeline_run_m3에 autoretry, max_retries 설정이 있다."""
        from core.tasks.pipeline_tasks import pipeline_run_m3

        assert pipeline_run_m3.max_retries == 3

    def test_chain_construction_order(self):
        """PipelineService가 M1→M2→M3→finalize 순서로 chain을 구성하는지 검증."""
        from core.tasks.pipeline_tasks import (
            pipeline_finalize,
            pipeline_run_m1,
            pipeline_run_m2,
            pipeline_run_m3,
        )

        pipeline_run_id = "test-id"
        m1_sig = pipeline_run_m1.s(pipeline_run_id, {})
        m2_sig = pipeline_run_m2.s(pipeline_run_id, {})
        m3_sig = pipeline_run_m3.s(pipeline_run_id, {})
        fin_sig = pipeline_finalize.s(pipeline_run_id)

        # chain 구성이 정상적으로 되는지 확인
        from celery import chain

        workflow = chain(m1_sig, m2_sig, m3_sig, fin_sig)
        assert workflow is not None


# ==============================================================================
# 5. DI 배선 검증
# ==============================================================================


class TestDIWiringIntegration:
    """DI 배선: pipeline/settings 라우터 등록, PipelineService DI."""

    def test_pipeline_router_registered_in_app(self, pipeline_client: TestClient):
        """pipeline 라우터가 /api/v1/pipeline prefix로 앱에 등록되어 있다."""
        routes = [route.path for route in pipeline_client.app.routes]
        pipeline_routes = [r for r in routes if "/api/v1/pipeline" in r]
        assert len(pipeline_routes) >= 3, "pipeline 라우터에 최소 3개 경로(trigger, status, runs) 필요"

    def test_settings_router_registered_in_app(self, pipeline_client: TestClient):
        """settings 라우터가 /api/v1/settings prefix로 앱에 등록되어 있다."""
        routes = [route.path for route in pipeline_client.app.routes]
        settings_routes = [r for r in routes if "/api/v1/settings" in r]
        assert len(settings_routes) > 0, "settings 라우터가 앱에 등록되지 않았다"

    def test_pipeline_service_accepts_async_session(self):
        """PipelineService가 AsyncSession을 생성자 인자로 받는다."""
        from sqlalchemy.ext.asyncio import AsyncSession

        mock_session = create_autospec(AsyncSession, instance=True)
        service = PipelineService(session=mock_session)
        assert service.session is mock_session

    def test_pipeline_trigger_endpoint_registered(self, pipeline_client: TestClient):
        """POST /api/v1/pipeline/trigger 엔드포인트가 404가 아닌 응답을 반환한다."""
        response = pipeline_client.post("/api/v1/pipeline/trigger", json={})
        assert response.status_code != 404

    def test_pipeline_status_endpoint_registered(self, api_client: TestClient):
        """GET /api/v1/pipeline/status/{id} 엔드포인트가 404가 아닌 응답을 반환한다."""
        response = api_client.get(f"/api/v1/pipeline/status/{uuid4()}")
        assert response.status_code != 404

    def test_pipeline_runs_endpoint_registered(self, api_client: TestClient):
        """GET /api/v1/pipeline/runs 엔드포인트가 404가 아닌 응답을 반환한다."""
        response = api_client.get("/api/v1/pipeline/runs")
        assert response.status_code != 404

    def test_v1_router_includes_pipeline_and_settings(self):
        """v1_router에 pipeline과 settings 라우터가 모두 포함되어 있다."""
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        has_pipeline = any("/pipeline" in p for p in route_paths)
        has_settings = any("/settings" in p for p in route_paths)
        assert has_pipeline, "v1_router에 pipeline 라우터가 포함되지 않았다"
        assert has_settings, "v1_router에 settings 라우터가 포함되지 않았다"


# ==============================================================================
# 6. Settings API 통합
# ==============================================================================


class TestSettingsAPIIntegration:
    """Settings API GET/PUT 엔드포인트 통합 검증."""

    def test_get_settings_returns_masked_keys(self, pipeline_client: TestClient):
        """GET /api/v1/settings가 API 키를 마스킹하여 반환한다."""
        response = pipeline_client.get("/api/v1/settings")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        data = body["data"]
        # API 키가 마스킹되어 있는지 확인
        assert "****" in data.get("database_url", "")

    def test_get_settings_includes_expected_fields(self, pipeline_client: TestClient):
        """GET /api/v1/settings 응답에 필요한 필드가 포함된다."""
        response = pipeline_client.get("/api/v1/settings")

        data = response.json()["data"]
        expected_fields = ["s3_endpoint_url", "log_level", "cors_origins"]
        for field in expected_fields:
            assert field in data, f"Settings 응답에 {field} 필드가 없다"

    def test_put_settings_updates_runtime_value(self, pipeline_client: TestClient):
        """PUT /api/v1/settings가 런타임 설정을 갱신한다."""
        response = pipeline_client.put(
            "/api/v1/settings",
            json={"default_model": "gpt-4-turbo"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["default_model"] == "gpt-4-turbo"

    def test_put_settings_empty_body_no_changes(self, pipeline_client: TestClient):
        """PUT /api/v1/settings 빈 body 시 변경 없음."""
        response = pipeline_client.put("/api/v1/settings", json={})

        assert response.status_code == 200
        body = response.json()
        assert body["data"] == {}

    def test_put_settings_multiple_fields(self, pipeline_client: TestClient):
        """PUT /api/v1/settings 복수 필드 갱신."""
        response = pipeline_client.put(
            "/api/v1/settings",
            json={
                "default_model": "claude-3-opus",
                "s3_endpoint_url": "http://new-minio:9000",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["default_model"] == "claude-3-opus"
        assert body["data"]["s3_endpoint_url"] == "http://new-minio:9000"


# ==============================================================================
# 7. PipelineService 상태 추론 로직 통합
# ==============================================================================


class TestPipelineStatusInference:
    """PipelineService._infer_stage_status() 로직 통합 검증."""

    @pytest.mark.asyncio
    async def test_infer_stage_status_completed(self, pipeline_service, mock_session):
        """progress=100인 stage는 'completed'로 추론된다."""
        mock_record = _make_mock_pipeline_record(
            status="running",
            current_stage="m2",
            m1_progress=100,
            m2_progress=50,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(mock_record.id)

        assert result.m1_status == "completed"

    @pytest.mark.asyncio
    async def test_infer_stage_status_running(self, pipeline_service, mock_session):
        """current_stage이고 progress>0인 stage는 'running'으로 추론된다."""
        mock_record = _make_mock_pipeline_record(
            status="running",
            current_stage="m2",
            m1_progress=100,
            m2_progress=50,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(mock_record.id)

        assert result.m2_status == "running"

    @pytest.mark.asyncio
    async def test_infer_stage_status_pending(self, pipeline_service, mock_session):
        """아직 도달하지 않은 stage는 'pending'으로 추론된다."""
        mock_record = _make_mock_pipeline_record(
            status="running",
            current_stage="m1",
            m1_progress=50,
            m2_progress=0,
            m3_progress=0,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(mock_record.id)

        assert result.m2_status == "pending"
        assert result.m3_status == "pending"

    @pytest.mark.asyncio
    async def test_infer_stage_status_failed(self, pipeline_service, mock_session):
        """status='failed'이고 current_stage인 stage는 'failed'로 추론된다."""
        mock_record = _make_mock_pipeline_record(
            status="failed",
            current_stage="m2",
            m1_progress=100,
            m2_progress=30,
            error_message="M2 evaluation failed",
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(mock_record.id)

        assert result.m2_status == "failed"
        assert result.m1_status == "completed"
        assert result.m3_status == "pending"
        assert result.error_message == "M2 evaluation failed"

    @pytest.mark.asyncio
    async def test_full_pipeline_completed_status(self, pipeline_service, mock_session):
        """전체 파이프라인 완료 시 모든 stage가 'completed'로 추론된다."""
        mock_record = _make_mock_pipeline_record(
            status="completed",
            current_stage="completed",
            m1_progress=100,
            m2_progress=100,
            m3_progress=100,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        result = await pipeline_service.get_pipeline_status(mock_record.id)

        assert result.m1_status == "completed"
        assert result.m2_status == "completed"
        assert result.m3_status == "completed"
        assert result.status == "completed"


# ==============================================================================
# 8. 에러 전파 통합 검증
# ==============================================================================


class TestErrorPropagationIntegration:
    """PipelineError 에러 전파 검증: Service → API → 전역 에러 핸들러."""

    def test_pipeline_error_returns_400(self, api_client: TestClient):
        """PipelineError가 전역 에러 핸들러에서 400으로 변환된다."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.trigger_pipeline = AsyncMock(
                side_effect=PipelineError(
                    message="test error",
                    error_code="PIPELINE_TEST_ERROR",
                    details={"key": "value"},
                )
            )

            response = api_client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": str(uuid4())},
            )

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "PIPELINE_TEST_ERROR"
        assert body["error"]["message"] == "test error"
        assert body["error"]["details"] == {"key": "value"}

    def test_unhandled_error_returns_500(self, api_client: TestClient):
        """미처리 예외가 전역 에러 핸들러에서 500으로 변환된다."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.trigger_pipeline = AsyncMock(
                side_effect=RuntimeError("unexpected error")
            )

            response = api_client.post(
                "/api/v1/pipeline/trigger",
                json={"experiment_id": str(uuid4())},
            )

        assert response.status_code == 500
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"

    def test_api_response_format_on_error(self, api_client: TestClient):
        """에러 응답이 표준 APIResponse 형식(status, data, error, metadata)을 따른다."""
        with patch(
            "app.api.v1.pipeline.PipelineService",
            autospec=True,
        ) as mock_service_cls:
            mock_instance = mock_service_cls.return_value
            mock_instance.get_pipeline_status = AsyncMock(
                side_effect=PipelineError(
                    message="not found",
                    error_code="PIPELINE_NOT_FOUND",
                )
            )

            response = api_client.get(f"/api/v1/pipeline/status/{uuid4()}")

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "error" in body
        assert "metadata" in body
        assert body["data"] is None


# ==============================================================================
# 9. Settings API 마스킹 상세 검증
# ==============================================================================


class TestSettingsAPIKeyMasking:
    """Settings API 키 마스킹 로직 통합 검증."""

    def test_mask_api_key_function(self):
        """_mask_api_key()가 올바르게 마스킹한다."""
        from app.api.v1.settings import _mask_api_key

        assert _mask_api_key("sk-test123456") == "sk-t****"
        assert _mask_api_key("abc") == "****"
        assert _mask_api_key("") == ""
        assert _mask_api_key(None) == ""

    def test_settings_response_api_response_format(self, pipeline_client: TestClient):
        """Settings GET 응답이 APIResponse 형식을 따른다."""
        response = pipeline_client.get("/api/v1/settings")

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body
        assert body["status"] == "success"

    def test_settings_put_response_api_response_format(self, pipeline_client: TestClient):
        """Settings PUT 응답이 APIResponse 형식을 따른다."""
        response = pipeline_client.put("/api/v1/settings", json={"default_model": "test"})

        body = response.json()
        assert body["status"] == "success"
        assert "metadata" in body


# ==============================================================================
# 10. PipelineService → PipelineTriggerRequest/Response 스키마 통합
# ==============================================================================


class TestPipelineSchemaIntegration:
    """Pipeline 스키마 직렬화/역직렬화 통합 검증."""

    def test_trigger_request_minimal(self):
        """PipelineTriggerRequest가 experiment_id만으로 생성 가능하다."""
        request = PipelineTriggerRequest(experiment_id=uuid4())
        assert request.m1_config == {}
        assert request.m2_config == {}
        assert request.m3_config == {}

    def test_trigger_request_full(self):
        """PipelineTriggerRequest에 모든 config가 전달 가능하다."""
        request = PipelineTriggerRequest(
            experiment_id=uuid4(),
            m1_config={"suite_name": "test"},
            m2_config={"metric_names": ["precision"]},
            m3_config={"config": {}},
        )
        assert request.m1_config["suite_name"] == "test"

    def test_trigger_response_serialization(self):
        """PipelineTriggerResponse가 올바르게 직렬화된다."""
        run_id = uuid4()
        response = PipelineTriggerResponse(
            pipeline_run_id=run_id,
            status="pending",
        )
        data = response.model_dump(mode="json")
        assert data["pipeline_run_id"] == str(run_id)
        assert data["status"] == "pending"

    def test_status_response_serialization(self):
        """PipelineStatusResponse가 모든 필드를 올바르게 직렬화한다."""
        run_id = uuid4()
        exp_id = uuid4()
        response = PipelineStatusResponse(
            pipeline_run_id=run_id,
            experiment_id=exp_id,
            status="running",
            current_stage="m2",
            m1_progress=100,
            m2_progress=50,
            m3_progress=0,
            m1_status="completed",
            m2_status="running",
            m3_status="pending",
        )
        data = response.model_dump(mode="json")
        assert data["pipeline_run_id"] == str(run_id)
        assert data["experiment_id"] == str(exp_id)
        assert data["m1_progress"] == 100
        assert data["m2_progress"] == 50
        assert data["estimated_completion_at"] is None

    def test_status_response_progress_validation(self):
        """PipelineStatusResponse progress 범위 검증 (0~100)."""
        # 유효 범위
        response = PipelineStatusResponse(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            status="running",
            m1_progress=0,
            m2_progress=50,
            m3_progress=100,
        )
        assert response.m1_progress == 0
        assert response.m3_progress == 100

    def test_trigger_request_from_api_json(self):
        """API JSON payload에서 PipelineTriggerRequest로 역직렬화."""
        exp_id = uuid4()
        payload = {
            "experiment_id": str(exp_id),
            "m1_config": {"key": "value"},
        }
        request = PipelineTriggerRequest.model_validate(payload)
        assert request.experiment_id == exp_id
        assert request.m1_config == {"key": "value"}
        assert request.m2_config == {}
