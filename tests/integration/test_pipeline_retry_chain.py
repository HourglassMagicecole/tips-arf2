"""Task 11.2 통합 테스트 — Pipeline Retry Celery chain 구성 검증.

build_retry_chain()이 실제로 올바른 task chain을 구성하는지 통합 수준에서 검증한다.

Mock: Celery task .s() (외부 인프라)
Internal: build_retry_chain 함수 로직 (실제 객체)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from core.exceptions import PipelineError


class TestRetryChainIntegrationM2:
    """M2에서 실패 후 재시작: M2 -> M3 -> finalize chain."""

    def test_m2_retry_chain_starts_with_m1_artifacts(self):
        """M2 retry chain은 m1_artifacts를 M2 task 첫 인자로 전달한다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m1_artifacts = {"suite_id": str(uuid4()), "artifact_path": "datasets/test"}
        stage_configs = {
            "m1_config": {},
            "m2_config": {"metric_names": ["precision"]},
            "m3_config": {},
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2,
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m2.s = MagicMock(return_value=MagicMock())
                mock_m3.s = MagicMock(return_value=MagicMock())
                mock_fin.s = MagicMock(return_value=MagicMock())

                build_retry_chain(
                    pipeline_run_id=pipeline_run_id,
                    retry_stage="m2",
                    stage_configs=stage_configs,
                    previous_artifacts=m1_artifacts,
                )

            # m2.s()의 첫 번째 인자가 m1_artifacts여야 함
            mock_m2.s.assert_called_once()
            call_args = mock_m2.s.call_args[0]
            assert call_args[0] == m1_artifacts
            assert call_args[1] == pipeline_run_id

    def test_m2_retry_chain_does_not_include_m1(self):
        """M2 retry chain에 M1 task가 포함되지 않는다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m1") as mock_m1,
                patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2,
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m2.s = MagicMock(return_value=MagicMock())
                mock_m3.s = MagicMock(return_value=MagicMock())
                mock_fin.s = MagicMock(return_value=MagicMock())

                build_retry_chain(
                    pipeline_run_id=str(uuid4()),
                    retry_stage="m2",
                    stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                    previous_artifacts={"suite_id": "test"},
                )

            # M1 task는 호출되지 않아야 한다
            mock_m1.s.assert_not_called()


class TestRetryChainIntegrationM3:
    """M3에서 실패 후 재시작: M3 -> finalize chain."""

    def test_m3_retry_chain_starts_with_m2_artifacts(self):
        """M3 retry chain은 m2_artifacts를 M3 task 첫 인자로 전달한다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m2_artifacts = {"evaluation_run_id": str(uuid4()), "artifact_path": "evals/test"}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m3.s = MagicMock(return_value=MagicMock())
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

    def test_m3_retry_chain_does_not_include_m1_m2(self):
        """M3 retry chain에 M1, M2 task가 포함되지 않는다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with (
                patch("core.tasks.pipeline_tasks.pipeline_run_m1") as mock_m1,
                patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2,
                patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3,
                patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin,
            ):
                mock_m3.s = MagicMock(return_value=MagicMock())
                mock_fin.s = MagicMock(return_value=MagicMock())

                build_retry_chain(
                    pipeline_run_id=str(uuid4()),
                    retry_stage="m3",
                    stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                    previous_artifacts={"evaluation_run_id": "test"},
                )

            mock_m1.s.assert_not_called()
            mock_m2.s.assert_not_called()


class TestRetryChainIntegrationM1:
    """M1에서 실패 후 재시작: 전체 chain."""

    def test_m1_retry_builds_full_chain(self):
        """M1 retry는 M1->M2->M3->finalize 전체 chain을 구성한다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="m1",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 4


class TestRetryChainIntegrationErrors:
    """잘못된 retry_stage에 대한 에러 검증."""

    def test_invalid_stage_raises_pipeline_error(self):
        """유효하지 않은 retry_stage는 PipelineError를 발생시킨다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with pytest.raises(PipelineError) as exc_info:
            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="finalize",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

        assert exc_info.value.error_code == "PIPELINE_INVALID_RETRY_STAGE"
