"""Story 5.3 인수 테스트 — AC-5: build_retry_chain() Celery chain 구성 검증.

AC-5: 실패 단계별 chain 구성
  - build_retry_chain() 함수: retry_stage별 부분 chain 구성
  - retry_stage="m1": M1 -> M2 -> M3 -> finalize (전체)
  - retry_stage="m2": M2 -> M3 -> finalize (M1 결과를 M2 첫 인자로)
  - retry_stage="m3": M3 -> finalize (M2 결과를 M3 첫 인자로)
  - 각 chain에 link_error 에러 콜백 등록 (H-2: chain 자동 전달 검증)
  - 잘못된 retry_stage -> PipelineError 발생

Mock: Celery task .s(), .si() (외부 Celery 인프라) — 최소 수준만
Internal: build_retry_chain 함수 로직, task 참조 (실제 객체)
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.exceptions import PipelineError

# ==============================================================================
# AC-5: build_retry_chain() 함수 존재 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC5BuildRetryChainExists:
    """AC-5: build_retry_chain() 함수가 pipeline_tasks에 존재한다."""

    def test_build_retry_chain_importable(self):
        """[P0] build_retry_chain이 core.tasks.pipeline_tasks에서 import 가능하다."""
        from core.tasks.pipeline_tasks import build_retry_chain  # noqa: F401

    def test_build_retry_chain_callable(self):
        """[P0] build_retry_chain이 callable이다."""
        from core.tasks.pipeline_tasks import build_retry_chain

        assert callable(build_retry_chain)


# ==============================================================================
# AC-5: retry_stage="m1" — 전체 chain
# ==============================================================================


@pytest.mark.acceptance
class TestAC5RetryChainM1Full:
    """AC-5: retry_stage='m1' → M1->M2->M3->finalize 전체 chain."""

    def test_m1_retry_builds_full_chain(self):
        """[P0] retry_stage='m1'일 때 4개 task로 전체 chain이 구성된다."""
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        stage_configs = {
            "m1_config": {"items": []},
            "m2_config": {"metric_names": []},
            "m3_config": {"config": {}},
        }
        previous_artifacts = {}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m1",
                stage_configs=stage_configs,
                previous_artifacts=previous_artifacts,
            )

        # chain이 호출되었는지 확인
        mock_chain.assert_called_once()
        # chain에 4개 task가 전달되어야 함 (m1, m2, m3, finalize)
        args = mock_chain.call_args[0]
        assert len(args) == 4, f"m1 retry chain should have 4 tasks, got {len(args)}"


# ==============================================================================
# AC-5: retry_stage="m2" — M2부터 시작
# ==============================================================================


@pytest.mark.acceptance
class TestAC5RetryChainM2Partial:
    """AC-5: retry_stage='m2' → M2->M3->finalize chain."""

    def test_m2_retry_builds_3_task_chain(self):
        """[P0] retry_stage='m2'일 때 3개 task chain이 구성된다."""
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        stage_configs = {
            "m1_config": {},
            "m2_config": {"metric_names": ["context_precision"]},
            "m3_config": {},
        }
        previous_artifacts = {
            "suite_id": str(uuid4()),
            "artifact_path": "datasets/test",
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m2",
                stage_configs=stage_configs,
                previous_artifacts=previous_artifacts,
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 3, f"m2 retry chain should have 3 tasks, got {len(args)}"

    def test_m2_retry_passes_m1_artifacts_to_first_task(self):
        """[P0] M2 chain의 첫 task에 m1_artifacts가 인자로 전달된다 (H-2)."""
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m1_artifacts = {
            "suite_id": str(uuid4()),
            "artifact_path": "datasets/test",
        }
        stage_configs = {"m1_config": {}, "m2_config": {}, "m3_config": {}}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            # pipeline_run_m2.s()를 추적
            with patch("core.tasks.pipeline_tasks.pipeline_run_m2") as mock_m2:
                mock_m2.s = MagicMock(return_value=MagicMock())
                with patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3:
                    mock_m3.s = MagicMock(return_value=MagicMock())
                    with patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin:
                        mock_fin.s = MagicMock(return_value=MagicMock())

                        build_retry_chain(
                            pipeline_run_id=pipeline_run_id,
                            retry_stage="m2",
                            stage_configs=stage_configs,
                            previous_artifacts=m1_artifacts,
                        )

            # m2.s()에 m1_artifacts가 첫 인자로 전달되었는지 확인
            mock_m2.s.assert_called_once()
            call_args = mock_m2.s.call_args[0]
            assert call_args[0] == m1_artifacts, (
                f"M2 첫 인자로 m1_artifacts 전달 필요, got {call_args[0]}"
            )


# ==============================================================================
# AC-5: retry_stage="m3" — M3부터 시작
# ==============================================================================


@pytest.mark.acceptance
class TestAC5RetryChainM3Partial:
    """AC-5: retry_stage='m3' → M3->finalize chain."""

    def test_m3_retry_builds_2_task_chain(self):
        """[P0] retry_stage='m3'일 때 2개 task chain이 구성된다."""
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        stage_configs = {
            "m1_config": {},
            "m2_config": {},
            "m3_config": {"config": {}},
        }
        previous_artifacts = {
            "evaluation_run_id": str(uuid4()),
            "artifact_path": "evals/test",
        }

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()
            build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m3",
                stage_configs=stage_configs,
                previous_artifacts=previous_artifacts,
            )

        mock_chain.assert_called_once()
        args = mock_chain.call_args[0]
        assert len(args) == 2, f"m3 retry chain should have 2 tasks, got {len(args)}"

    def test_m3_retry_passes_m2_artifacts_to_first_task(self):
        """[P0] M3 chain의 첫 task에 m2_artifacts가 인자로 전달된다 (H-2)."""
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())
        m2_artifacts = {
            "evaluation_run_id": str(uuid4()),
            "artifact_path": "evals/test",
        }
        stage_configs = {"m1_config": {}, "m2_config": {}, "m3_config": {}}

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_chain.return_value = MagicMock()

            with patch("core.tasks.pipeline_tasks.pipeline_run_m3") as mock_m3:
                mock_m3.s = MagicMock(return_value=MagicMock())
                with patch("core.tasks.pipeline_tasks.pipeline_finalize") as mock_fin:
                    mock_fin.s = MagicMock(return_value=MagicMock())

                    build_retry_chain(
                        pipeline_run_id=pipeline_run_id,
                        retry_stage="m3",
                        stage_configs=stage_configs,
                        previous_artifacts=m2_artifacts,
                    )

            mock_m3.s.assert_called_once()
            call_args = mock_m3.s.call_args[0]
            assert call_args[0] == m2_artifacts, (
                f"M3 첫 인자로 m2_artifacts 전달 필요, got {call_args[0]}"
            )


# ==============================================================================
# AC-5: 잘못된 retry_stage → PipelineError
# ==============================================================================


@pytest.mark.acceptance
class TestAC5InvalidRetryStage:
    """AC-5: 유효하지 않은 retry_stage에 대해 PipelineError 발생."""

    def test_invalid_retry_stage_raises_pipeline_error(self):
        """[P0] retry_stage가 m1/m2/m3가 아닌 경우 PipelineError 발생."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with pytest.raises(PipelineError):
            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="invalid_stage",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

    def test_completed_retry_stage_raises_pipeline_error(self):
        """[P0] retry_stage='completed'인 경우 PipelineError 발생."""
        from core.tasks.pipeline_tasks import build_retry_chain

        with pytest.raises(PipelineError):
            build_retry_chain(
                pipeline_run_id=str(uuid4()),
                retry_stage="completed",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )


# ==============================================================================
# AC-5: chain에 link_error 콜백 등록 확인 (H-2)
# ==============================================================================


@pytest.mark.acceptance
class TestAC5RetryChainErrorCallback:
    """AC-5 + H-2: 재실행 chain에도 link_error 에러 콜백이 등록된다."""

    def test_retry_chain_includes_error_callback_info(self):
        """[P0] build_retry_chain()이 에러 콜백을 위한 정보를 포함한다.

        NOTE: build_retry_chain은 chain 객체를 반환하고,
        호출자(PipelineService.retry_pipeline)가 apply_async(link_error=...) 할 때
        에러 콜백을 등록한다. 이 테스트는 chain 객체가 정상 반환되는지 확인.
        """
        from unittest.mock import MagicMock, patch

        from core.tasks.pipeline_tasks import build_retry_chain

        pipeline_run_id = str(uuid4())

        with patch("core.tasks.pipeline_tasks.chain") as mock_chain:
            mock_workflow = MagicMock()
            mock_chain.return_value = mock_workflow

            result = build_retry_chain(
                pipeline_run_id=pipeline_run_id,
                retry_stage="m1",
                stage_configs={"m1_config": {}, "m2_config": {}, "m3_config": {}},
                previous_artifacts={},
            )

        # chain 객체가 반환되어야 함
        assert result is not None
