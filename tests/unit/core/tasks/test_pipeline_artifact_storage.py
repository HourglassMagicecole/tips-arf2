"""Task 8 단위 테스트 — 단계 완료 시 result_metadata에 산출물 저장 (H-1).

_async_pipeline_run_m1, _async_pipeline_run_m2 완료 시
PipelineRunRecord.result_metadata에 m1_result, m2_result가 저장되는지 검증한다.

Mock: DB session_factory, M1Service/M2Service (외부 서비스 관점), StorageAdapter
Internal: _async_pipeline_run_m1/m2 내부 호출 흐름 (실제 함수)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest


class TestM1ArtifactStorage:
    """_async_pipeline_run_m1 완료 시 result_metadata에 m1_result 저장."""

    @pytest.mark.asyncio
    async def test_m1_stores_result_in_result_metadata(self):
        """M1 완료 시 update_pipeline_result_metadata가 m1_result 키로 호출된다."""
        pipeline_run_id = str(uuid4())
        m1_config = {"experiment_id": str(uuid4()), "suite_name": "test", "items": []}
        expected_result = {
            "suite_id": str(uuid4()),
            "artifact_path": "datasets/test",
        }

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        mock_session_factory = MagicMock(return_value=mock_session)

        mock_batch_result = MagicMock()
        mock_batch_result.suite_id = expected_result["suite_id"]
        mock_batch_result.artifact_path = expected_result["artifact_path"]

        with (
            patch(
                "core.tasks.pipeline_tasks.init_pipeline_worker_deps",
                return_value={
                    "session_factory": mock_session_factory,
                    "autorag_adapter": MagicMock(),
                    "cost_tracker": MagicMock(),
                    "storage_adapter": MagicMock(),
                },
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_run",
                new_callable=AsyncMock,
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_result_metadata",
                new_callable=AsyncMock,
            ) as mock_update_metadata,
            patch("modules.m1.service.M1Service", autospec=True) as mock_m1_cls,
        ):
            mock_m1_instance = mock_m1_cls.return_value
            mock_m1_instance.process_batch = AsyncMock(return_value=mock_batch_result)

            from core.tasks.pipeline_tasks import _async_pipeline_run_m1

            task_self = MagicMock()
            result = await _async_pipeline_run_m1(task_self, pipeline_run_id, m1_config)

            # result_metadata에 m1_result가 저장되어야 한다
            mock_update_metadata.assert_called_once_with(
                mock_session_factory,
                pipeline_run_id,
                "m1_result",
                result,
            )

    @pytest.mark.asyncio
    async def test_m1_result_contains_expected_keys(self):
        """M1 결과 dict에 suite_id, artifact_path가 포함된다."""
        pipeline_run_id = str(uuid4())
        suite_id = str(uuid4())
        m1_config = {"experiment_id": str(uuid4()), "suite_name": "test", "items": []}

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_session)

        mock_batch_result = MagicMock()
        mock_batch_result.suite_id = suite_id
        mock_batch_result.artifact_path = "datasets/test"

        with (
            patch(
                "core.tasks.pipeline_tasks.init_pipeline_worker_deps",
                return_value={
                    "session_factory": mock_session_factory,
                    "autorag_adapter": MagicMock(),
                    "cost_tracker": MagicMock(),
                    "storage_adapter": MagicMock(),
                },
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_run",
                new_callable=AsyncMock,
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_result_metadata",
                new_callable=AsyncMock,
            ),
            patch("modules.m1.service.M1Service", autospec=True) as mock_m1_cls,
        ):
            mock_m1_instance = mock_m1_cls.return_value
            mock_m1_instance.process_batch = AsyncMock(return_value=mock_batch_result)

            from core.tasks.pipeline_tasks import _async_pipeline_run_m1

            result = await _async_pipeline_run_m1(MagicMock(), pipeline_run_id, m1_config)

            assert "suite_id" in result
            assert "artifact_path" in result
            assert result["suite_id"] == suite_id


class TestM2ArtifactStorage:
    """_async_pipeline_run_m2 완료 시 result_metadata에 m2_result 저장."""

    @pytest.mark.asyncio
    async def test_m2_stores_result_in_result_metadata(self):
        """M2 완료 시 update_pipeline_result_metadata가 m2_result 키로 호출된다."""
        pipeline_run_id = str(uuid4())
        m1_result = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}
        m2_config = {
            "metric_names": ["context_precision"],
            "agent_endpoint": "http://test",
            "auto_configure_agent": True,
            "experiment_id": str(uuid4()),
        }
        eval_run_id = str(uuid4())

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_session)

        mock_eval_run = MagicMock()
        mock_eval_run.id = eval_run_id

        mock_eval_response = MagicMock()
        mock_eval_response.model_dump.return_value = {"scores": {}}
        mock_eval_response.metric_scores = MagicMock()
        mock_eval_response.metric_scores.model_dump.return_value = {}
        mock_eval_response.total_cases = 10

        mock_storage = MagicMock()
        mock_storage.default_bucket = "test-bucket"

        with (
            patch(
                "core.tasks.pipeline_tasks.init_pipeline_worker_deps",
                return_value={
                    "session_factory": mock_session_factory,
                    "storage_adapter": mock_storage,
                    "cost_tracker": MagicMock(),
                },
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_run",
                new_callable=AsyncMock,
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_result_metadata",
                new_callable=AsyncMock,
            ) as mock_update_metadata,
            patch("core.adapters.ragas_adapter.RAGASAdapter"),
            patch("modules.m2.service.M2Service", autospec=True) as mock_m2_cls,
            patch("modules.m2.evaluator.M2Evaluator", autospec=True) as mock_eval_cls,
            patch(
                "core.tasks.pipeline_tasks._configure_test_agent",
                new_callable=AsyncMock,
                return_value={"status": "configured", "document_count": 0, "chunk_count": 0},
            ),
        ):
            mock_m2_instance = mock_m2_cls.return_value
            mock_m2_instance.create_evaluation_run = AsyncMock(return_value=mock_eval_run)
            mock_m2_instance.update_evaluation_run = AsyncMock()

            mock_eval_instance = mock_eval_cls.return_value
            mock_eval_instance.run_evaluation = AsyncMock(return_value=mock_eval_response)

            from core.tasks.pipeline_tasks import _async_pipeline_run_m2

            task_self = MagicMock()
            result = await _async_pipeline_run_m2(task_self, m1_result, pipeline_run_id, m2_config)

            # result_metadata에 m2_result가 저장되어야 한다
            mock_update_metadata.assert_called_once_with(
                mock_session_factory,
                pipeline_run_id,
                "m2_result",
                result,
            )

    @pytest.mark.asyncio
    async def test_m2_result_contains_expected_keys(self):
        """M2 결과 dict에 evaluation_run_id, artifact_path가 포함된다."""
        pipeline_run_id = str(uuid4())
        m1_result = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}
        m2_config = {
            "metric_names": ["context_precision"],
            "agent_endpoint": "http://test",
            "auto_configure_agent": True,
            "experiment_id": str(uuid4()),
        }
        eval_run_id = str(uuid4())

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory = MagicMock(return_value=mock_session)

        mock_eval_run = MagicMock()
        mock_eval_run.id = eval_run_id

        mock_eval_response = MagicMock()
        mock_eval_response.model_dump.return_value = {"scores": {}}
        mock_eval_response.metric_scores = MagicMock()
        mock_eval_response.metric_scores.model_dump.return_value = {}
        mock_eval_response.total_cases = 10

        mock_storage = MagicMock()
        mock_storage.default_bucket = "test-bucket"

        with (
            patch(
                "core.tasks.pipeline_tasks.init_pipeline_worker_deps",
                return_value={
                    "session_factory": mock_session_factory,
                    "storage_adapter": mock_storage,
                    "cost_tracker": MagicMock(),
                },
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_run",
                new_callable=AsyncMock,
            ),
            patch(
                "core.tasks.pipeline_tasks.update_pipeline_result_metadata",
                new_callable=AsyncMock,
            ),
            patch("core.adapters.ragas_adapter.RAGASAdapter"),
            patch("modules.m2.service.M2Service", autospec=True) as mock_m2_cls,
            patch("modules.m2.evaluator.M2Evaluator", autospec=True) as mock_eval_cls,
            patch(
                "core.tasks.pipeline_tasks._configure_test_agent",
                new_callable=AsyncMock,
                return_value={"status": "configured", "document_count": 0, "chunk_count": 0},
            ),
        ):
            mock_m2_instance = mock_m2_cls.return_value
            mock_m2_instance.create_evaluation_run = AsyncMock(return_value=mock_eval_run)
            mock_m2_instance.update_evaluation_run = AsyncMock()

            mock_eval_instance = mock_eval_cls.return_value
            mock_eval_instance.run_evaluation = AsyncMock(return_value=mock_eval_response)

            from core.tasks.pipeline_tasks import _async_pipeline_run_m2

            result = await _async_pipeline_run_m2(MagicMock(), m1_result, pipeline_run_id, m2_config)

            assert "evaluation_run_id" in result
            assert "artifact_path" in result
            assert result["evaluation_run_id"] == str(eval_run_id)


class TestExistingConfigNotOverwritten:
    """result_metadata 저장 시 기존 config가 변경되지 않는다 (H-1)."""

    @pytest.mark.asyncio
    async def test_update_result_metadata_does_not_touch_config(self):
        """update_pipeline_result_metadata는 config JSONB가 아닌 result_metadata를 갱신한다."""
        from core.tasks.pipeline_tasks import update_pipeline_result_metadata

        pipeline_run_id = str(uuid4())
        original_config = {"m1_config": {"items": []}, "m2_config": {}}

        mock_record = MagicMock()
        mock_record.config = original_config
        mock_record.result_metadata = None

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()

        mock_session_factory = MagicMock(return_value=mock_session)

        await update_pipeline_result_metadata(
            mock_session_factory,
            pipeline_run_id,
            "m1_result",
            {"suite_id": "abc", "artifact_path": "test/path"},
        )

        # config는 변경되지 않아야 한다
        assert mock_record.config == original_config

        # result_metadata에 m1_result가 저장되어야 한다
        assert mock_record.result_metadata is not None
        assert "m1_result" in mock_record.result_metadata
        assert mock_record.result_metadata["m1_result"]["suite_id"] == "abc"

    @pytest.mark.asyncio
    async def test_update_result_metadata_merges_with_existing(self):
        """기존 result_metadata가 있으면 병합한다."""
        from core.tasks.pipeline_tasks import update_pipeline_result_metadata

        pipeline_run_id = str(uuid4())
        existing_metadata = {"m1_result": {"suite_id": "old", "artifact_path": "old"}}

        mock_record = MagicMock()
        mock_record.result_metadata = existing_metadata

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_record

        mock_session = AsyncMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.commit = AsyncMock()

        mock_session_factory = MagicMock(return_value=mock_session)

        await update_pipeline_result_metadata(
            mock_session_factory,
            pipeline_run_id,
            "m2_result",
            {"evaluation_run_id": "new", "artifact_path": "new"},
        )

        # 기존 m1_result도 유지되어야 한다
        assert "m1_result" in mock_record.result_metadata
        assert mock_record.result_metadata["m1_result"]["suite_id"] == "old"

        # m2_result가 추가되어야 한다
        assert "m2_result" in mock_record.result_metadata
        assert mock_record.result_metadata["m2_result"]["evaluation_run_id"] == "new"
