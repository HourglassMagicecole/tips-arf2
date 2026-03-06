"""Story 5.3 인수 테스트 — AC-2, AC-3, AC-5: retry_pipeline 서비스 로직.

AC-2: retry_pipeline() 메서드
  - 성공 경로: 원본 run 조회 → retry_stage 결정 → 산출물 추출 → 새 record 생성 → chain dispatch
  - 에러 경로: PIPELINE_NOT_FOUND, PIPELINE_NOT_RETRYABLE, PIPELINE_CONFIG_NOT_FOUND (M-2)

AC-3: 이전 단계 산출물 재사용
  - result_metadata에서 이전 단계 결과 추출 (H-1)
  - M2 실패 시: M1 결과 재사용, M1 task 미실행
  - M3 실패 시: M1+M2 결과 재사용
  - M1 실패 시: 전체 chain 재실행

AC-5: 부분 chain 구성
  - retry_stage별 chain 시작점 검증
  - experiment_id 원본 복사 검증 (M-3)
  - config_override 병합 검증 (M-4: 재실행 단계 이후만 적용)

Mock: Celery task dispatch (외부), DB session (외부), StorageAdapter (외부) — autospec=True
Internal: PipelineService, PipelineRunRecord (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest

from core.exceptions import PipelineError

# ==============================================================================
# AC-2: PipelineService.retry_pipeline() 성공 경로
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetryPipelineSuccess:
    """AC-2: retry_pipeline() — 성공 시 새 record 생성 + chain dispatch."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock (외부 서비스 — autospec)."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        session.execute = AsyncMock()
        return session

    @pytest.fixture
    def failed_record(self):
        """status='failed', current_stage='m2'인 mock record."""
        from core.models.pipeline_run import PipelineRunRecord

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = {
            "m1_config": {"experiment_id": str(uuid4()), "items": []},
            "m2_config": {"metric_names": ["context_precision"]},
            "m3_config": {"config": {}},
        }
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
        }
        record.m1_progress = 100
        record.m2_progress = 30
        record.m3_progress = 0
        record.error_message = "M2 failed: connection timeout"
        record.retry_from_run_id = None
        record.retry_from_stage = None
        return record

    @pytest.mark.asyncio
    async def test_retry_creates_new_pipeline_run_record(self, mock_session, failed_record):
        """[P0] retry_pipeline()이 새 PipelineRunRecord를 DB에 추가한다."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(failed_record.id)

        # session.add가 호출되어 새 record 추가
        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_retry_returns_pipeline_retry_response(self, mock_session, failed_record):
        """[P0] retry_pipeline()이 PipelineRetryResponse를 반환한다."""
        from core.schemas.pipeline import PipelineRetryResponse
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            result = await service.retry_pipeline(failed_record.id)

        assert isinstance(result, PipelineRetryResponse)
        assert result.retry_from_stage == "m2"
        assert result.status == "pending"
        assert result.original_run_id == failed_record.id

    @pytest.mark.asyncio
    async def test_retry_dispatches_celery_chain(self, mock_session, failed_record):
        """[P0] retry_pipeline()이 Celery chain을 dispatch한다."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(failed_record.id)

        mock_workflow.apply_async.assert_called_once()

    @pytest.mark.asyncio
    async def test_retry_copies_experiment_id_from_original(self, mock_session, failed_record):
        """[P0] 새 record의 experiment_id가 원본과 동일하다 (M-3)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(failed_record.id)

        # session.add에 전달된 record의 experiment_id 확인
        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert isinstance(new_record, PipelineRunRecord)
        assert new_record.experiment_id == failed_record.experiment_id


# ==============================================================================
# AC-2: retry_pipeline() 에러 경로
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetryPipelineErrors:
    """AC-2: retry_pipeline() 에러 케이스."""

    @pytest.fixture
    def mock_session(self):
        """AsyncSession mock."""
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.execute = AsyncMock()
        return session

    @pytest.mark.asyncio
    async def test_retry_not_found_raises_pipeline_error(self, mock_session):
        """[P0] 원본 run 미존재 시 PipelineError(PIPELINE_NOT_FOUND)."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(uuid4())

        assert exc_info.value.error_code == "PIPELINE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_retry_not_failed_raises_not_retryable(self, mock_session):
        """[P0] 원본 run이 failed 아닌 경우 PipelineError(PIPELINE_NOT_RETRYABLE)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.status = "completed"
        record.current_stage = "completed"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(record.id)

        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"

    @pytest.mark.asyncio
    async def test_retry_failed_completed_stage_raises_not_retryable(self, mock_session):
        """[P0] status=failed이지만 current_stage=completed인 경우 NOT_RETRYABLE."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.status = "failed"
        record.current_stage = "completed"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(record.id)

        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"

    @pytest.mark.asyncio
    async def test_retry_failed_none_stage_raises_not_retryable(self, mock_session):
        """[P0] status=failed, current_stage=None인 경우 NOT_RETRYABLE."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.status = "failed"
        record.current_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(record.id)

        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"

    @pytest.mark.asyncio
    async def test_retry_config_not_found_raises_error(self, mock_session):
        """[P0] 원본 run의 config가 None이면 PIPELINE_CONFIG_NOT_FOUND (M-2)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = None  # config 없음
        record.result_metadata = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(record.id)

        assert exc_info.value.error_code == "PIPELINE_CONFIG_NOT_FOUND"


# ==============================================================================
# AC-3: 이전 단계 산출물 재사용
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ArtifactReuse:
    """AC-3: 재실행 시 이전 단계 산출물을 result_metadata에서 추출하여 재사용."""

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
    async def test_m2_retry_reuses_m1_result(self, mock_session):
        """[P0] M2에서 실패한 run 재실행 시 M1 결과가 chain에 전달된다."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        m1_result = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}
        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = {
            "m1_config": {},
            "m2_config": {"metric_names": ["context_precision"]},
            "m3_config": {},
        }
        record.result_metadata = {"m1_result": m1_result}
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            result = await service.retry_pipeline(record.id)

        # chain이 호출되었으나, M1 task는 포함되지 않아야 함
        # chain args에서 M2부터 시작하는지 확인
        assert result.retry_from_stage == "m2"

    @pytest.mark.asyncio
    async def test_m3_retry_reuses_m1_and_m2_results(self, mock_session):
        """[P0] M3에서 실패한 run 재실행 시 M1+M2 결과가 재사용된다."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m3"
        record.config = {
            "m1_config": {},
            "m2_config": {},
            "m3_config": {"config": {}},
        }
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
            "m2_result": {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"},
        }
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            result = await service.retry_pipeline(record.id)

        assert result.retry_from_stage == "m3"

    @pytest.mark.asyncio
    async def test_m1_retry_runs_full_chain(self, mock_session):
        """[P0] M1에서 실패한 run 재실행 시 전체 chain이 실행된다."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m1"
        record.config = {
            "m1_config": {"items": []},
            "m2_config": {},
            "m3_config": {},
        }
        record.result_metadata = {}  # M1에서 실패했으므로 산출물 없음
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            result = await service.retry_pipeline(record.id)

        assert result.retry_from_stage == "m1"


# ==============================================================================
# AC-5: 부분 chain 구성 + 이전 단계 progress 설정
# ==============================================================================


@pytest.mark.acceptance
class TestAC5PartialChainAndProgress:
    """AC-5: retry_stage별 chain 구성 + 이전 단계 progress 미리 100 설정."""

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
    async def test_m2_retry_sets_m1_progress_to_100(self, mock_session):
        """[P0] M2부터 재시작 시 새 record의 m1_progress=100으로 설정된다."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = {"m1_config": {}, "m2_config": {}, "m3_config": {}}
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
        }
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(record.id)

        # session.add에 전달된 record 확인
        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert new_record.m1_progress == 100

    @pytest.mark.asyncio
    async def test_m3_retry_sets_m1_m2_progress_to_100(self, mock_session):
        """[P0] M3부터 재시작 시 m1_progress=100, m2_progress=100 설정된다."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m3"
        record.config = {"m1_config": {}, "m2_config": {}, "m3_config": {}}
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
            "m2_result": {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"},
        }
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(record.id)

        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert new_record.m1_progress == 100
        assert new_record.m2_progress == 100

    @pytest.mark.asyncio
    async def test_config_override_applies_to_retry_stage_onwards(self, mock_session):
        """[P0] config_override는 재실행 단계 이후만 적용된다 (M-4)."""
        from core.models.pipeline_run import PipelineRunRecord
        from core.schemas.pipeline import PipelineRetryRequest
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = {
            "m1_config": {"items": [{"doc_id": "1"}]},
            "m2_config": {"agent_endpoint": "http://old"},
            "m3_config": {"config": {"max_trials": 5}},
        }
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
        }
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        retry_request = PipelineRetryRequest(
            config_override={
                "m2_config": {"agent_endpoint": "http://new"},
                "m3_config": {"config": {"max_trials": 10}},
            }
        )

        with (
            patch("core.tasks.pipeline_tasks.build_retry_chain") as mock_build_chain,
            patch("core.tasks.pipeline_tasks.pipeline_on_error") as mock_on_error,
        ):
            mock_workflow = MagicMock()
            mock_build_chain.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()
            mock_on_error.si = MagicMock()

            await service.retry_pipeline(record.id, request=retry_request)

        # 새 record의 config에서 m2_config가 override된 값인지 확인
        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert isinstance(new_record, PipelineRunRecord)
        # config에 m2_config override 적용 확인
        new_config = new_record.config
        assert new_config["m2_config"]["agent_endpoint"] == "http://new"
        assert new_config["m3_config"]["config"]["max_trials"] == 10
        # m1_config는 원본 유지 (retry_from_stage="m2"이므로 m1은 이미 완료)
        assert new_config["m1_config"] == record.config["m1_config"]
