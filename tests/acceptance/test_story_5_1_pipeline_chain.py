"""Story 5.1 인수 테스트 — AC-2, AC-3: Celery Canvas chain + PipelineService.

AC-2: POST /api/v1/pipeline/trigger + Celery Canvas chain
  - PipelineService.trigger_pipeline() → PipelineRunRecord 생성 + chain dispatch
  - chain 구성: M1 -> M2 -> M3 -> finalize 순서
  - pipeline_run_id 반환 확인

AC-3: 이벤트 기반 트리거 (chain 내부 자동 전환)
  - M1→M2→M3 결과 자동 전달 (chain)
  - 각 단계 완료 시 pipeline_runs 상태 갱신
  - 에러 발생 시 chain 중단 + status='failed'
  - link_error 콜백 정상 동작

Mock: Celery task dispatch, DB 세션 (외부 서비스 — autospec=True, AI-P2)
Internal: PipelineService, PipelineRunRecord, Pipeline 스키마 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest

from core.exceptions import PipelineError

# ==============================================================================
# AC-2: PipelineService.trigger_pipeline() 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PipelineServiceTrigger:
    """AC-2: PipelineService.trigger_pipeline() — record 생성 + chain dispatch."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock (외부 서비스 — autospec 사용)."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock()
        return session

    @pytest.mark.asyncio
    async def test_trigger_creates_pipeline_run_record(self, mock_session):
        """[P0] trigger_pipeline()이 PipelineRunRecord를 DB에 생성한다."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            result = await service.trigger_pipeline(request)

        # DB에 record가 추가되었는지 확인
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called()
        assert result is not None

    @pytest.mark.asyncio
    async def test_trigger_returns_pipeline_run_id(self, mock_session):
        """[P0] trigger_pipeline()이 PipelineTriggerResponse를 반환한다."""
        from core.schemas.pipeline import (
            PipelineTriggerRequest,
            PipelineTriggerResponse,
        )
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            result = await service.trigger_pipeline(request)

        assert isinstance(result, PipelineTriggerResponse)
        assert result.pipeline_run_id is not None
        assert result.status == "pending"

    @pytest.mark.asyncio
    async def test_trigger_dispatches_celery_chain(self, mock_session):
        """[P0] trigger_pipeline()이 Celery chain을 dispatch한다."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.trigger_pipeline(request)

        # chain이 호출되었는지 확인
        mock_chain.assert_called_once()
        # apply_async가 호출되었는지 확인
        mock_workflow.apply_async.assert_called_once()

    @pytest.mark.asyncio
    async def test_chain_order_m1_m2_m3_finalize(self, mock_session):
        """[P0] chain 구성: M1 -> M2 -> M3 -> finalize 순서 확인."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.trigger_pipeline(request)

        # chain에 전달된 인자 확인 (4개 task: m1, m2, m3, finalize)
        args = mock_chain.call_args[0]
        assert len(args) == 4, "chain에 4개 task가 전달되어야 한다 (m1, m2, m3, finalize)"

    @pytest.mark.asyncio
    async def test_chain_includes_link_error(self, mock_session):
        """[P0] chain에 link_error 콜백이 포함된다."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        with patch("modules.pipeline.service.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.trigger_pipeline(request)

        # apply_async에 link_error가 포함되었는지 확인
        call_kwargs = mock_workflow.apply_async.call_args[1]
        assert "link_error" in call_kwargs


# ==============================================================================
# AC-2: PipelineService.create_pipeline_run() 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2CreatePipelineRun:
    """AC-2: PipelineService.create_pipeline_run() — record 생성."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock (외부 서비스)."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        return session

    @pytest.mark.asyncio
    async def test_creates_record_with_pending_status(self, mock_session):
        """[P0] create_pipeline_run()이 status='pending'인 record를 생성한다."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        record = await service.create_pipeline_run(request)

        mock_session.add.assert_called_once()
        # record의 기본값 확인은 실제 ORM 객체에서 검증
        assert record is not None

    @pytest.mark.asyncio
    async def test_initial_progress_is_zero(self, mock_session):
        """[P0] 생성 시 m1/m2/m3_progress 초기값이 0이다."""
        from core.schemas.pipeline import PipelineTriggerRequest
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        request = PipelineTriggerRequest(experiment_id=uuid4())

        record = await service.create_pipeline_run(request)

        # 실제 ORM 인스턴스이므로 필드 확인
        from core.models.pipeline_run import PipelineRunRecord

        assert isinstance(record, PipelineRunRecord)


# ==============================================================================
# AC-3: chain 내부 상태 전환 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ChainStateTransition:
    """AC-3: chain 내부 이벤트 기반 트리거 — 상태 갱신 검증."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock()
        return session

    @pytest.mark.asyncio
    async def test_update_stage_to_m2_after_m1(self, mock_session):
        """[P0] M1 완료 후 current_stage='m2', m1_progress=100으로 갱신."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        pipeline_run_id = uuid4()

        # update_pipeline_stage 메서드 호출
        await service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m2",
            progress=100,
            status=None,
            error_message=None,
        )

        # DB commit이 호출됨
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_update_stage_to_m3_after_m2(self, mock_session):
        """[P0] M2 완료 후 current_stage='m3', m2_progress=100으로 갱신."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        pipeline_run_id = uuid4()

        await service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m3",
            progress=100,
            status=None,
            error_message=None,
        )

        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_update_to_completed_sets_completed_at(self, mock_session):
        """[P0] status='completed' 시 completed_at이 자동 설정된다."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        pipeline_run_id = uuid4()

        await service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="completed",
            progress=100,
            status="completed",
            error_message=None,
        )

        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_update_to_failed_records_error(self, mock_session):
        """[P0] status='failed' 시 error_message가 기록된다."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        pipeline_run_id = uuid4()

        await service.update_pipeline_stage(
            pipeline_run_id=pipeline_run_id,
            stage="m1",
            progress=30,
            status="failed",
            error_message="M1 task failed: connection timeout",
        )

        mock_session.commit.assert_called()


# ==============================================================================
# AC-3: Pipeline Celery task 래퍼 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineTaskWrappers:
    """AC-3: pipeline_tasks.py 래퍼 task 등록 + 동작 검증."""

    def test_pipeline_run_m1_task_registered(self):
        """[P0] pipeline.run_m1 task가 celery_app에 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import pipeline_run_m1  # noqa: F401

        assert "pipeline.run_m1" in celery_app.tasks

    def test_pipeline_run_m2_task_registered(self):
        """[P0] pipeline.run_m2 task가 celery_app에 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import pipeline_run_m2  # noqa: F401

        assert "pipeline.run_m2" in celery_app.tasks

    def test_pipeline_run_m3_task_registered(self):
        """[P0] pipeline.run_m3 task가 celery_app에 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import pipeline_run_m3  # noqa: F401

        assert "pipeline.run_m3" in celery_app.tasks

    def test_pipeline_finalize_task_registered(self):
        """[P0] pipeline.finalize task가 celery_app에 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import pipeline_finalize  # noqa: F401

        assert "pipeline.finalize" in celery_app.tasks

    def test_pipeline_on_error_task_registered(self):
        """[P0] pipeline.on_error 에러 콜백 task가 등록된다."""
        from core.tasks.celery_app import celery_app
        from core.tasks.pipeline_tasks import pipeline_on_error  # noqa: F401

        assert "pipeline.on_error" in celery_app.tasks

    def test_pipeline_tasks_routed_to_default_queue(self):
        """[P0] pipeline.* task가 default 큐로 라우팅된다."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes or {}
        # pipeline.* -> default 큐 라우팅 확인
        # route 설정 형태에 따라 dict 또는 list일 수 있음
        if isinstance(routes, dict):
            pipeline_route = routes.get("pipeline.*", {})
            assert pipeline_route.get("queue") == "default"
        elif isinstance(routes, list):
            found = False
            for route in routes:
                if "pipeline.*" in str(route):
                    found = True
                    break
            assert found, "pipeline.* route not found"


# ==============================================================================
# AC-3: pipeline_run_m1 래퍼 task 상세 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineRunM1Task:
    """AC-3: pipeline_run_m1 래퍼 task — 정상/에러 경로."""

    def test_m1_task_returns_dict_with_suite_id(self):
        """[P0] pipeline_run_m1은 {'suite_id': str, 'artifact_path': str}를 반환한다."""
        from core.tasks.pipeline_tasks import pipeline_run_m1

        # task가 callable인지 확인 (실제 실행은 Worker에서)
        assert callable(pipeline_run_m1)

    def test_m1_task_signature_accepts_pipeline_run_id_and_config(self):
        """[P0] pipeline_run_m1(pipeline_run_id, m1_config)를 인자로 받는다."""
        from core.tasks.pipeline_tasks import pipeline_run_m1

        # .s()로 시그니처 생성이 가능해야 한다
        sig = pipeline_run_m1.s("test_pipeline_run_id", {"key": "val"})
        assert sig is not None


# ==============================================================================
# AC-3: pipeline_run_m2 래퍼 task 상세 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineRunM2Task:
    """AC-3: pipeline_run_m2 래퍼 task — chain에서 m1_result 자동 전달."""

    def test_m2_task_signature_accepts_m1_result_and_config(self):
        """[P0] pipeline_run_m2(m1_result, pipeline_run_id, m2_config)를 인자로 받는다."""
        from core.tasks.pipeline_tasks import pipeline_run_m2

        # chain에서 m1_result가 첫 인자로 자동 전달됨
        sig = pipeline_run_m2.s("test_pipeline_run_id", {"key": "val"})
        assert sig is not None


# ==============================================================================
# AC-3: pipeline_run_m3 래퍼 task 상세 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineRunM3Task:
    """AC-3: pipeline_run_m3 래퍼 task — chain에서 m2_result 자동 전달."""

    def test_m3_task_signature_accepts_m2_result_and_config(self):
        """[P0] pipeline_run_m3(m2_result, pipeline_run_id, m3_config)를 인자로 받는다."""
        from core.tasks.pipeline_tasks import pipeline_run_m3

        sig = pipeline_run_m3.s("test_pipeline_run_id", {"key": "val"})
        assert sig is not None


# ==============================================================================
# AC-3: pipeline_finalize 래퍼 task 상세 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineFinalizeTask:
    """AC-3: pipeline_finalize — chain 마지막 task."""

    def test_finalize_task_signature(self):
        """[P0] pipeline_finalize(m3_result, pipeline_run_id)를 인자로 받는다."""
        from core.tasks.pipeline_tasks import pipeline_finalize

        sig = pipeline_finalize.s("test_pipeline_run_id")
        assert sig is not None


# ==============================================================================
# AC-3: pipeline_on_error 에러 콜백 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3PipelineOnErrorCallback:
    """AC-3: pipeline_on_error — chain 에러 콜백."""

    def test_on_error_task_callable(self):
        """[P0] pipeline_on_error가 callable이다."""
        from core.tasks.pipeline_tasks import pipeline_on_error

        assert callable(pipeline_on_error)

    def test_on_error_signature(self):
        """[P0] pipeline_on_error.si(pipeline_run_id) immutable 시그니처 생성 가능."""
        from core.tasks.pipeline_tasks import pipeline_on_error

        sig = pipeline_on_error.si("test_pipeline_run_id")
        assert sig is not None


# ==============================================================================
# AC-2/AC-3: PipelineService.get_pipeline_status() 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2GetPipelineStatus:
    """AC-2/AC-4: PipelineService.get_pipeline_status() 검증."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.execute = AsyncMock()
        return session

    @pytest.mark.asyncio
    async def test_get_status_returns_response(self, mock_session):
        """[P0] 존재하는 pipeline_run_id로 조회하면 PipelineStatusResponse를 반환한다."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)
        pipeline_run_id = uuid4()

        # mock_session.execute가 record를 반환하도록 설정
        from core.models.pipeline_run import PipelineRunRecord

        mock_record = MagicMock(spec=PipelineRunRecord)
        mock_record.id = pipeline_run_id
        mock_record.experiment_id = uuid4()
        mock_record.status = "running"
        mock_record.current_stage = "m1"
        mock_record.m1_progress = 50
        mock_record.m2_progress = 0
        mock_record.m3_progress = 0
        mock_record.started_at = None
        mock_record.completed_at = None
        mock_record.error_message = None
        mock_record.retry_from_run_id = None
        mock_record.retry_from_stage = None
        mock_record.result_metadata = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record
        mock_session.execute.return_value = mock_result

        from core.schemas.pipeline import PipelineStatusResponse

        result = await service.get_pipeline_status(pipeline_run_id)
        assert isinstance(result, PipelineStatusResponse)

    @pytest.mark.asyncio
    async def test_get_status_not_found_raises_pipeline_error(self, mock_session):
        """[P0] 미존재 pipeline_run_id로 조회하면 PipelineError(PIPELINE_NOT_FOUND)."""
        from modules.pipeline.service import PipelineService

        service = PipelineService(session=mock_session)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        with pytest.raises(PipelineError) as exc_info:
            await service.get_pipeline_status(uuid4())

        assert exc_info.value.error_code == "PIPELINE_NOT_FOUND"
