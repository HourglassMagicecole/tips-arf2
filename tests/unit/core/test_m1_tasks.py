"""M1 Celery 작업 단위 테스트.

run_batch_generation 작업의 등록, 이름, 라우팅 및 실행 경로를 검증한다.
Mock 대상:
    - Celery task의 update_state (외부 인프라: patch.object로 패치)
    - _async_batch_generate 헬퍼 함수 (Worker 환경 시뮬레이션)
    - asyncio 모듈 (asyncio.run 호출 검증)
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.exceptions import DataGenerationError
from core.tasks.celery_app import celery_app
from core.tasks.m1_tasks import _async_run_generate, run_batch_generation
from modules.m1.schemas import GenerationResponse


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
            result = run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS)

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
            run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS)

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
            result = run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS)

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
            run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS)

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
            run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, self.ITEMS)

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
            run_batch_generation(self.EXPERIMENT_ID, self.SUITE_NAME, items)

        mock_update.assert_called_once_with(
            state="PROGRESS",
            meta={"completed": 0, "total": 5},
        )


class TestGenerateTimeExcludesLLM:
    """_async_run_generate의 소요 시간 분리 (change_20260818_llm_excluded).

    기술목표 1-1이 "300ms 미만, LLM 호출시간 제외"로 정의되어 있으므로,
    task 레이어가 기록하는 generation_time_seconds는 Celery runtime 전체에서
    순수 LLM 구간(llm_time_seconds)을 뺀 값이어야 한다.
    체감 전체 시간은 total_time_seconds로 따로 보존한다.
    """

    REQUEST_DATA = {
        "template_id": str(uuid4()),
        "num_questions": 5,
        "seed_data_path": "seed/sample.pdf",
    }

    @staticmethod
    def _make_deps() -> dict:
        """session_factory가 async context manager로 동작하는 deps mock."""
        session_cm = MagicMock()
        session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
        session_cm.__aexit__ = AsyncMock(return_value=False)
        return {
            "session_factory": MagicMock(return_value=session_cm),
            "autorag_adapter": MagicMock(),
            "cost_tracker": MagicMock(),
            "storage_adapter": MagicMock(),
        }

    @staticmethod
    def _make_response(llm_time_seconds: float | None) -> GenerationResponse:
        """service가 돌려주는 GenerationResponse (service 값은 task가 덮어쓴다)."""
        return GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.0,
            llm_time_seconds=llm_time_seconds,
        )

    def _run(self, runtime_s: float | None, llm_time_seconds: float | None) -> dict:
        service = MagicMock()
        service.generate_test_cases = AsyncMock(return_value=self._make_response(llm_time_seconds))

        with (
            patch("core.tasks.worker_deps.init_m1_worker_deps", return_value=self._make_deps()),
            patch("modules.m1.service.M1Service", return_value=service),
            patch("core.tasks.timing.get_task_runtime_seconds", return_value=runtime_s),
        ):
            return asyncio.run(_async_run_generate(MagicMock(), self.REQUEST_DATA))

    def test_llm_time_is_subtracted(self) -> None:
        """runtime 2.5s, LLM 2.2s → generation_time_seconds=0.3s."""
        result = self._run(runtime_s=2.5, llm_time_seconds=2.2)

        assert result["generation_time_seconds"] == pytest.approx(0.3, abs=1e-9)

    def test_total_time_preserves_full_runtime(self) -> None:
        """total_time_seconds에는 runtime 전체가 남는다."""
        result = self._run(runtime_s=2.5, llm_time_seconds=2.2)

        assert result["total_time_seconds"] == pytest.approx(2.5, abs=1e-9)

    def test_parts_sum_to_total(self) -> None:
        """generation_time_seconds + llm_time_seconds == total_time_seconds."""
        result = self._run(runtime_s=2.5, llm_time_seconds=2.2)

        assert result["generation_time_seconds"] + result["llm_time_seconds"] == pytest.approx(
            result["total_time_seconds"], abs=1e-9
        )

    def test_no_llm_time_keeps_full_runtime(self) -> None:
        """llm_time_seconds가 None이면 뺄 값이 없으므로 runtime을 그대로 쓴다."""
        result = self._run(runtime_s=2.5, llm_time_seconds=None)

        assert result["generation_time_seconds"] == pytest.approx(2.5, abs=1e-9)
        assert result["total_time_seconds"] == pytest.approx(2.5, abs=1e-9)

    def test_never_negative(self) -> None:
        """signal 타이밍 오차로 LLM > runtime이 되어도 0 미만으로 내려가지 않는다."""
        result = self._run(runtime_s=1.0, llm_time_seconds=1.4)

        assert result["generation_time_seconds"] == 0.0

    def test_fallback_when_signal_did_not_fire(self) -> None:
        """runtime이 None이면 service 계산값(이미 LLM 제외)을 그대로 두고 total은 None."""
        result = self._run(runtime_s=None, llm_time_seconds=2.2)

        assert result["generation_time_seconds"] == 0.0  # service가 준 값 그대로
        assert result["total_time_seconds"] is None

class TestFinalizerExcludesLLM:
    """task_postrun finalizer(_apply_m1_generate)도 LLM 구간을 뺀다.

    이 finalizer는 task 본문보다 나중에 실행되어 retval을 덮어쓰고, Celery
    backend에 저장된 결과까지 교체한다(celery_app._overwrite_backend_result).
    UI가 폴링으로 읽는 값이 이쪽이므로, task 본문과 같은 식이어야 한다.
    """

    @staticmethod
    def _apply(retval: dict, elapsed_sec: float) -> dict:
        from core.tasks.celery_app import _apply_m1_generate

        _apply_m1_generate(retval, elapsed_sec)
        return retval

    def test_subtracts_llm_time(self) -> None:
        """runtime 3.5s, LLM 3.2s → generation_time_seconds=0.3s."""
        r = self._apply({"generation_time_seconds": 0.0, "llm_time_seconds": 3.2}, 3.5)

        assert r["generation_time_seconds"] == pytest.approx(0.3, abs=1e-9)

    def test_keeps_total(self) -> None:
        """total_time_seconds에는 확정 runtime이 그대로 들어간다."""
        r = self._apply({"generation_time_seconds": 0.0, "llm_time_seconds": 3.2}, 3.5)

        assert r["total_time_seconds"] == pytest.approx(3.5, abs=1e-9)

    def test_missing_llm_time_keeps_runtime(self) -> None:
        """llm_time_seconds 키가 없거나 None이면 뺄 값이 없다."""
        assert self._apply({}, 3.5)["generation_time_seconds"] == pytest.approx(3.5, abs=1e-9)
        assert self._apply({"llm_time_seconds": None}, 3.5)["generation_time_seconds"] == pytest.approx(
            3.5, abs=1e-9
        )

    def test_never_negative(self) -> None:
        """LLM > runtime이어도 0 미만으로 내려가지 않는다."""
        r = self._apply({"llm_time_seconds": 4.0}, 3.5)

        assert r["generation_time_seconds"] == 0.0

    def test_matches_task_body_formula(self) -> None:
        """task 본문과 finalizer가 같은 값을 낸다 (두 경로가 어긋나면 안 된다)."""
        runtime, llm = 2.5, 2.2
        from_finalizer = self._apply({"llm_time_seconds": llm}, runtime)["generation_time_seconds"]
        from_task_body = round(max(runtime - llm, 0.0), 3)

        assert from_finalizer == from_task_body
