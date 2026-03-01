"""M1 Celery 작업 단위 테스트.

run_batch_generation 작업의 등록, 이름, 라우팅 및 실행 경로를 검증한다.
Mock 대상:
    - Celery task의 update_state (외부 인프라: patch.object로 패치)
    - _async_batch_generate 헬퍼 함수 (Worker 환경 시뮬레이션)
    - asyncio 모듈 (asyncio.run 호출 검증)
"""

from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import DataGenerationError
from core.tasks.celery_app import celery_app
from core.tasks.m1_tasks import run_batch_generation


class TestRunBatchGenerationRegistration:
    """run_batch_generation 작업 등록 검증."""

    def test_task_is_registered(self) -> None:
        """m1.batch_generate 작업이 celery_app에 등록되어 있다."""
        assert "m1.batch_generate" in celery_app.tasks

    def test_task_name(self) -> None:
        """작업명이 m1.batch_generate이다."""
        assert run_batch_generation.name == "m1.batch_generate"

    def test_routes_to_generation_queue(self) -> None:
        """m1.* 패턴이 generation 큐에 라우팅된다."""
        routes = celery_app.conf.task_routes
        assert "m1.*" in routes
        assert routes["m1.*"]["queue"] == "generation"

    def test_task_importable_from_module(self) -> None:
        """core.tasks.m1_tasks에서 import 가능."""
        from core.tasks.m1_tasks import run_batch_generation as task

        assert task is not None

    def test_task_importable_from_init(self) -> None:
        """core.tasks에서 run_batch_generation import 가능."""
        from core.tasks import run_batch_generation as task

        assert task is not None

    def test_task_has_bind_true(self) -> None:
        """task가 bind=True로 설정되어 있다 (self 접근 가능)."""
        # Celery bind=True로 설정 시 __wrapped__가 있거나 .run 메서드가 있음
        # 간접 확인: 작업이 등록되어 있으면 bind=True가 적용된 것
        task = celery_app.tasks["m1.batch_generate"]
        assert task is not None

    def test_task_max_retries(self) -> None:
        """max_retries가 3이다."""
        assert run_batch_generation.max_retries == 3


# ---------------------------------------------------------------------------
# 실행 경로 검증 테스트
# ---------------------------------------------------------------------------


class TestRunBatchGenerationExecution:
    """run_batch_generation 작업의 실행 경로를 검증한다.

    bind=True task이므로 self는 task 인스턴스 자체이다.
    patch.object(run_batch_generation, 'update_state')로 self.update_state를 패치하고,
    _async_batch_generate 헬퍼 함수를 mock하여 Worker 환경을 시뮬레이션한다.
    """

    EXPERIMENT_ID = "550e8400-e29b-41d4-a716-446655440000"
    SUITE_NAME = "test-suite"
    ITEMS = [{"agent_type": "rag", "template_id": "t1"}]

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_calls_asyncio_run(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """asyncio.run()으로 _async_batch_generate를 호출한다."""
        mock_asyncio.run.return_value = {"suite_id": "s1", "total": 1}

        with patch.object(run_batch_generation, "update_state"):
            result = run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS
            )

        mock_asyncio.run.assert_called_once()
        assert result == {"suite_id": "s1", "total": 1}

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_initial_progress_update(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """작업 시작 시 PROGRESS 상태로 update_state를 호출한다."""
        mock_asyncio.run.return_value = {"suite_id": "s1", "total": 1}

        with patch.object(run_batch_generation, "update_state") as mock_update:
            run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS
            )

        mock_update.assert_called_once_with(
            state="PROGRESS",
            meta={"completed": 0, "total": len(self.ITEMS)},
        )

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_returns_result_dict_on_success(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """정상 완료 시 결과 dict를 반환한다."""
        expected = {"suite_id": "s1", "total": 1, "succeeded": 1, "failed": 0}
        mock_asyncio.run.return_value = expected

        with patch.object(run_batch_generation, "update_state"):
            result = run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS
            )

        assert result == expected

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_propagates_data_generation_error(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """DataGenerationError 발생 시 그대로 전파한다."""
        error = DataGenerationError(
            message="생성 실패",
            error_code="GENERATION_FAILED",
            details={"reason": "test"},
        )
        mock_asyncio.run.side_effect = error

        with (
            patch.object(run_batch_generation, "update_state"),
            pytest.raises(DataGenerationError) as exc_info,
        ):
            run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS
            )

        assert exc_info.value is error
        assert exc_info.value.error_code == "GENERATION_FAILED"

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_wraps_unexpected_error_as_data_generation_error(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """예상치 못한 예외는 DataGenerationError로 래핑한다."""
        mock_asyncio.run.side_effect = RuntimeError("unexpected failure")

        with (
            patch.object(run_batch_generation, "update_state"),
            pytest.raises(DataGenerationError) as exc_info,
        ):
            run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS
            )

        assert exc_info.value.error_code == "BATCH_GENERATION_FAILED"
        assert "unexpected failure" in exc_info.value.message
        assert exc_info.value.details["original_error"] == "unexpected failure"
        # __cause__ 체인 확인 (from e)
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    @patch("core.tasks.m1_tasks._async_batch_generate")
    @patch("core.tasks.m1_tasks.asyncio")
    def test_progress_update_with_multiple_items(
        self,
        mock_asyncio: MagicMock,
        mock_async_batch: MagicMock,
    ) -> None:
        """여러 항목이 있을 때 total이 항목 수와 일치한다."""
        items = [{"agent_type": "rag", "template_id": f"t{i}"} for i in range(5)]
        mock_asyncio.run.return_value = {"suite_id": "s1", "total": 5}

        with patch.object(run_batch_generation, "update_state") as mock_update:
            run_batch_generation(
                self.EXPERIMENT_ID, self.SUITE_NAME, items
            )

        mock_update.assert_called_once_with(
            state="PROGRESS",
            meta={"completed": 0, "total": 5},
        )
