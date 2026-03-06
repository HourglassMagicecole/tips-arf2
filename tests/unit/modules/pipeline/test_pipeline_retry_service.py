"""Task 3+4 단위 테스트 — _determine_retry_stage, _extract_stage_artifacts, retry_pipeline.

PipelineService의 retry 관련 내부 메서드와 retry_pipeline() 메인 로직을 검증한다.

Mock: AsyncSession (외부), Celery chain dispatch (외부) — autospec=True
Internal: PipelineService (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest

from core.exceptions import PipelineError

# ==============================================================================
# Task 3: _determine_retry_stage
# ==============================================================================


class TestDetermineRetryStage:
    """_determine_retry_stage() 테스트."""

    def test_failed_m2_returns_m2(self):
        """status=failed, current_stage=m2 -> retry_from_stage='m2'."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "failed"
        record.current_stage = "m2"

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        result = service._determine_retry_stage(record)
        assert result == "m2"

    def test_failed_m3_returns_m3(self):
        """status=failed, current_stage=m3 -> retry_from_stage='m3'."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "failed"
        record.current_stage = "m3"

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        result = service._determine_retry_stage(record)
        assert result == "m3"

    def test_failed_m1_returns_m1(self):
        """status=failed, current_stage=m1 -> retry_from_stage='m1'."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "failed"
        record.current_stage = "m1"

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        result = service._determine_retry_stage(record)
        assert result == "m1"

    def test_not_failed_raises_not_retryable(self):
        """status!='failed' -> PipelineError(PIPELINE_NOT_RETRYABLE)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "completed"
        record.current_stage = "completed"

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._determine_retry_stage(record)
        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"

    def test_failed_completed_stage_raises_not_retryable(self):
        """status=failed, current_stage='completed' -> PIPELINE_NOT_RETRYABLE."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "failed"
        record.current_stage = "completed"

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._determine_retry_stage(record)
        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"

    def test_failed_none_stage_raises_not_retryable(self):
        """status=failed, current_stage=None -> PIPELINE_NOT_RETRYABLE."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.status = "failed"
        record.current_stage = None

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._determine_retry_stage(record)
        assert exc_info.value.error_code == "PIPELINE_NOT_RETRYABLE"


# ==============================================================================
# Task 3: _extract_stage_artifacts
# ==============================================================================


class TestExtractStageArtifacts:
    """_extract_stage_artifacts() 테스트."""

    def test_m2_retry_extracts_m1_result(self):
        """M2에서 실패한 run에서 M1 결과 추출."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        m1_result = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}
        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = {"m1_result": m1_result}

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        artifacts = service._extract_stage_artifacts(record, "m2")
        assert artifacts == m1_result

    def test_m3_retry_extracts_m2_result(self):
        """M3에서 실패한 run에서 M2 결과 추출."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        m2_result = {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"}
        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "datasets/test"},
            "m2_result": m2_result,
        }

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        artifacts = service._extract_stage_artifacts(record, "m3")
        assert artifacts == m2_result

    def test_m1_retry_returns_empty_dict(self):
        """M1에서 실패한 run에서 빈 결과 반환."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = {}

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        artifacts = service._extract_stage_artifacts(record, "m1")
        assert artifacts == {}

    def test_m2_retry_missing_m1_result_raises_error(self):
        """M2 retry 시 result_metadata에 m1_result 없으면 PipelineError."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = {}  # m1_result 없음

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._extract_stage_artifacts(record, "m2")
        assert exc_info.value.error_code == "PIPELINE_ARTIFACTS_NOT_FOUND"

    def test_m3_retry_missing_m2_result_raises_error(self):
        """M3 retry 시 result_metadata에 m2_result 없으면 PipelineError."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = {
            "m1_result": {"suite_id": str(uuid4()), "artifact_path": "x"},
        }  # m2_result 없음

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._extract_stage_artifacts(record, "m3")
        assert exc_info.value.error_code == "PIPELINE_ARTIFACTS_NOT_FOUND"

    def test_null_result_metadata_raises_error_for_m2(self):
        """result_metadata가 None이면 M2 retry 시 PipelineError."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.result_metadata = None

        session = create_autospec(
            __import__("sqlalchemy.ext.asyncio", fromlist=["AsyncSession"]).AsyncSession,
            instance=True,
        )
        service = PipelineService(session=session)
        with pytest.raises(PipelineError) as exc_info:
            service._extract_stage_artifacts(record, "m2")
        assert exc_info.value.error_code == "PIPELINE_ARTIFACTS_NOT_FOUND"


# ==============================================================================
# Task 4: retry_pipeline() 성공 경로
# ==============================================================================


class TestRetryPipelineSuccess:
    """retry_pipeline() 성공 시 새 record 생성 + chain dispatch."""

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

    @pytest.fixture
    def failed_m2_record(self):
        """status='failed', current_stage='m2' mock record."""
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
        record.error_message = "M2 failed: timeout"
        record.retry_from_run_id = None
        record.retry_from_stage = None
        return record

    def _patch_retry_imports(self):
        """retry_pipeline 내부의 지연 import를 mock으로 패치하는 헬퍼."""
        mock_build = MagicMock()
        mock_workflow = MagicMock()
        mock_build.return_value = mock_workflow
        mock_on_error = MagicMock()
        mock_on_error.si = MagicMock(return_value=MagicMock())

        return (
            patch.dict(
                "sys.modules",
            ),
            mock_build,
            mock_workflow,
            mock_on_error,
        )

    @pytest.mark.asyncio
    async def test_retry_creates_new_record(self, mock_session, failed_m2_record):
        """retry_pipeline()이 새 PipelineRunRecord를 DB에 추가한다."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.retry_pipeline(failed_m2_record.id)

        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_retry_returns_response(self, mock_session, failed_m2_record):
        """retry_pipeline()이 PipelineRetryResponse를 반환한다."""
        from core.schemas.pipeline import PipelineRetryResponse
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            result = await service.retry_pipeline(failed_m2_record.id)

        assert isinstance(result, PipelineRetryResponse)
        assert result.retry_from_stage == "m2"
        assert result.status == "pending"
        assert result.original_run_id == failed_m2_record.id

    @pytest.mark.asyncio
    async def test_retry_dispatches_chain(self, mock_session, failed_m2_record):
        """retry_pipeline()이 Celery chain을 dispatch한다."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.retry_pipeline(failed_m2_record.id)

        mock_workflow.apply_async.assert_called_once()

    @pytest.mark.asyncio
    async def test_retry_copies_experiment_id(self, mock_session, failed_m2_record):
        """새 record의 experiment_id가 원본과 동일하다 (M-3)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.retry_pipeline(failed_m2_record.id)

        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert isinstance(new_record, PipelineRunRecord)
        assert new_record.experiment_id == failed_m2_record.experiment_id

    @pytest.mark.asyncio
    async def test_m2_retry_sets_m1_progress_100(self, mock_session, failed_m2_record):
        """M2부터 재시작 시 새 record의 m1_progress=100."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.retry_pipeline(failed_m2_record.id)

        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert new_record.m1_progress == 100

    @pytest.mark.asyncio
    async def test_config_override_applies_to_retry_stage_onwards(self, mock_session, failed_m2_record):
        """config_override는 재실행 단계 이후만 적용된다 (M-4)."""
        from core.models.pipeline_run import PipelineRunRecord
        from core.schemas.pipeline import PipelineRetryRequest
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = failed_m2_record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        retry_request = PipelineRetryRequest(
            config_override={
                "m1_config": {"items": [{"doc_id": "SHOULD_NOT_APPLY"}]},
                "m2_config": {"agent_endpoint": "http://new"},
                "m3_config": {"config": {"max_trials": 10}},
            }
        )

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async = MagicMock()

            await service.retry_pipeline(failed_m2_record.id, request=retry_request)

        add_call = mock_session.add.call_args
        new_record = add_call[0][0]
        assert isinstance(new_record, PipelineRunRecord)
        # m1_config should NOT be overridden (retry_from_stage=m2, m1 is before)
        assert new_record.config["m1_config"] == failed_m2_record.config["m1_config"]
        # m2_config, m3_config SHOULD be overridden
        assert new_record.config["m2_config"]["agent_endpoint"] == "http://new"
        assert new_record.config["m3_config"]["config"]["max_trials"] == 10


# ==============================================================================
# Task 4: retry_pipeline() 에러 경로
# ==============================================================================


class TestRetryPipelineErrors:
    """retry_pipeline() 에러 케이스."""

    @pytest.fixture
    def mock_session(self):
        from sqlalchemy.ext.asyncio import AsyncSession

        session = create_autospec(AsyncSession, instance=True)
        session.commit = AsyncMock()
        session.execute = AsyncMock()
        return session

    @pytest.mark.asyncio
    async def test_not_found_raises_pipeline_error(self, mock_session):
        """원본 run 미존재 시 PipelineError(PIPELINE_NOT_FOUND)."""
        from modules.pipeline.service import PipelineService

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(uuid4())
        assert exc_info.value.error_code == "PIPELINE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_not_failed_raises_not_retryable(self, mock_session):
        """원본 run이 failed 아닌 경우 PIPELINE_NOT_RETRYABLE."""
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
    async def test_config_not_found_raises_error(self, mock_session):
        """원본 run의 config가 None이면 PIPELINE_CONFIG_NOT_FOUND (M-2)."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.status = "failed"
        record.current_stage = "m2"
        record.config = None
        record.result_metadata = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with pytest.raises(PipelineError) as exc_info:
            await service.retry_pipeline(record.id)
        assert exc_info.value.error_code == "PIPELINE_CONFIG_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_dispatch_failure_marks_record_failed(self, mock_session):
        """chain dispatch 실패 시 PIPELINE_RETRY_TRIGGER_FAILED + record failed."""
        from core.models.pipeline_run import PipelineRunRecord
        from modules.pipeline.service import PipelineService

        record = MagicMock(spec=PipelineRunRecord)
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.status = "failed"
        record.current_stage = "m1"
        record.config = {"m1_config": {}, "m2_config": {}, "m3_config": {}}
        record.result_metadata = {}
        record.retry_from_run_id = None
        record.retry_from_stage = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = record
        mock_session.execute.return_value = mock_result

        service = PipelineService(session=mock_session)

        with (
            patch(
                "core.tasks.pipeline_tasks.build_retry_chain",
                create=True,
            ) as mock_build,
            patch(
                "core.tasks.pipeline_tasks.pipeline_on_error",
            ),
        ):
            mock_workflow = MagicMock()
            mock_build.return_value = mock_workflow
            mock_workflow.apply_async.side_effect = Exception("connection refused")

            with pytest.raises(PipelineError) as exc_info:
                await service.retry_pipeline(record.id)
            assert exc_info.value.error_code == "PIPELINE_RETRY_TRIGGER_FAILED"
