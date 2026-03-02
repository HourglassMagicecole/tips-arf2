"""Task 6 단위 테스트 — build_retry_chain() Celery chain 구성 검증.

retry_stage별 부분 chain 구성, 이전 단계 산출물 전달, 에러 처리를 확인한다.

Mock: Celery task .s() (외부 인프라)
Internal: build_retry_chain 함수 로직 (실제 객체)
"""

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from core.exceptions import PipelineError


class TestBuildRetryChainM1:
    """retry_stage='m1' -> 전체 chain (4 tasks)."""

    def test_m1_retry_builds_4_task_chain(self):
        """retry_stage='m1'일 때 4개 task로 전체 chain이 구성된다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        stage_configs = {
            "m1_config": {"items": []},
            "m2_config": {"metric_names": []},
            "m3_config": {"config": {}},
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m1",
                stage_configs=stage_configs,
                previous_artifacts={},
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 4


class TestBuildRetryChainM2:
    """retry_stage='m2' -> 3 tasks (M2, M3, finalize)."""

    def test_m2_retry_builds_3_task_chain(self):
        """retry_stage='m2'일 때 3개 task chain이 구성된다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m1_artifacts = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m2",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts=m1_artifacts,
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 3

    def test_m2_retry_passes_m1_artifacts_to_first_task(self):
        """M2 chain의 첫 task에 m1_artifacts가 인자로 전달된다 (H-2)."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m1_artifacts = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2:
                mock_m2.s = MagicMock(return_value=MagicMock())
                with patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3:
                    mock_m3.s = MagicMock(return_value=MagicMock())
                    with patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin:
                        mock_fin.s = MagicMock(return_value=MagicMock())
                        build_retry_chain(
                            pipeline_run_id=pipeline_run_id,
                            retry_stage="m2",
                            stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                            previous_artifacts=m1_artifacts,
                        )

            mock_m2.s.assert_called_once()
            call_args = mock_m2.s.call_args[0]
            assert call_args[0] == m1_artifacts


class TestBuildRetryChainM3:
    """retry_stage='m3' -> 2 tasks (M3, finalize)."""

    def test_m3_retry_builds_2_task_chain(self):
        """retry_stage='m3'일 때 2개 task chain이 구성된다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m2_artifacts = {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m3",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts=m2_artifacts,
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 2

    def test_m3_retry_passes_m2_artifacts_to_first_task(self):
        """M3 chain의 첫 task에 m2_artifacts가 인자로 전달된다 (H-2)."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m2_artifacts = {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            with patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3:
                mock_m3.s = MagicMock(return_value=MagicMock())
                with patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin:
                    mock_fin.s = MagicMock(return_value=MagicMock())
                    build_retry_chain(
                        pipeline_run_id=pipeline_run_id,
                        retry_stage="m3",
                        stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                        previous_artifacts=m2_artifacts,
                    )

            mock_m3.s.assert_called_once()
            call_args = mock_m3.s.call_args[0]
            assert call_args[0] == m2_artifacts


class TestBuildRetryChainInvalidStage:
    """유효하지 않은 retry_stage에 대해 PipelineError 발생."""

    def test_invalid_stage_raises_error(self):
        from core.tasks.pipeline_tasks import build_retry_chain

        with pytest.raises(PipelineError):
            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="invalid",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

    def test_completed_stage_raises_error(self):
        from core.tasks.pipeline_tasks import build_retry_chain

        with pytest.raises(PipelineError):
            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="completed",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )


class TestBuildRetryChainReturns:
    """build_retry_chain이 chain 객체를 반환한다."""

    def test_returns_chain_object(self):
        from core.tasks.pipeline_tasks import build_retry_chain

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow

            result = build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="m1",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

        assert result is not None
