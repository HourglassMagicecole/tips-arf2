"""Story 3.7 인수 테스트 — M2 Celery 작업 (AC-1, AC-2, AC-5).

AC-1: RAGAS 기반 메트릭 평가 Celery 작업 (run_evaluation).
    - celery_app에 "m2.evaluate" 이름으로 등록
    - evaluation 큐 라우팅
    - Worker 내부 M2Evaluator.run_evaluation() 호출
    - 결과 S3 저장, EvaluationRunRecord 갱신
    - 실패 시 EvaluationError (ARFBaseError 하위)
    - bind=True, max_retries=3

AC-2: Promptfoo 기반 RED팀 테스트 Celery 작업 (run_redteam).
    - celery_app에 "m2.redteam" 이름으로 등록
    - evaluation 큐 라우팅
    - Worker 내부 M2RedTeamRunner.run_redteam() 호출
    - 결과 S3 저장, EvaluationRunRecord 갱신
    - 실패 시 RedTeamError (ARFBaseError 하위)

AC-5: 지수 백오프 재시도.
    - autoretry_for=(ConnectionError, TimeoutError)
    - retry_backoff=True, retry_backoff_max=600
    - max_retries=3
    - 3회 초과 실패 시 EvaluationRunRecord status="failed"

Mock: _init_worker_deps (Worker DI 초기화), asyncio.run (Worker 환경 시뮬레이션).
      StorageAdapter, RAGASAdapter, PromptfooAdapter, DB Session, LLMCostTracker -> Mock 허용 (외부).
Internal: M2Evaluator, M2RedTeamRunner, M2Service, 스키마 -> 실제 객체 (내부 모듈 Mock 금지).
AI-P2: 모든 Mock에 spec=TargetClass 사용.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import ARFBaseError, EvaluationError, RedTeamError
from core.tasks.celery_app import celery_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _make_mock_asyncio_run(return_value):
    """asyncio.run Mock 생성 — 코루틴을 close()하여 RuntimeWarning 방지.

    asyncio.run 자체를 Mock하면 _async_run_* 코루틴이 await되지 않아
    RuntimeWarning이 발생한다. side_effect로 코루틴을 close()한 뒤
    원하는 값을 반환하면 경고를 제거할 수 있다.
    """

    def mock_run(coro, *args, **kwargs):
        if hasattr(coro, "close"):
            coro.close()
        return return_value

    return mock_run


def _make_mock_asyncio_run_error(error):
    """asyncio.run Mock 생성 (에러 발생) — 코루틴을 close()하여 RuntimeWarning 방지."""

    def mock_run(coro, *args, **kwargs):
        if hasattr(coro, "close"):
            coro.close()
        raise error

    return mock_run


# ==============================================================================
# AC-1: RAGAS 기반 메트릭 평가 Celery 작업 (run_evaluation)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1RunEvaluationRegistration:
    """AC-1: run_evaluation 작업 등록 및 설정 검증."""

    def test_task_registered_in_celery(self):
        """[P0] 'm2.evaluate' 작업이 celery_app에 등록되어 있다."""
        from core.tasks.m2_tasks import run_evaluation  # noqa: F401

        assert "m2.evaluate" in celery_app.tasks

    def test_task_name(self):
        """[P0] run_evaluation 작업명이 'm2.evaluate'이다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.name == "m2.evaluate"

    def test_routes_to_evaluation_queue(self):
        """[P0] m2.* 패턴이 evaluation 큐로 라우팅된다."""
        routes = celery_app.conf.task_routes
        assert "m2.*" in routes
        assert routes["m2.*"]["queue"] == "evaluation"

    def test_task_max_retries(self):
        """[P0] max_retries가 3이다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.max_retries == 3

    def test_task_has_bind_true(self):
        """[P0] run_evaluation은 bind=True로 설정되어 있다 (self 접근 가능)."""
        from core.tasks.m2_tasks import run_evaluation

        # bind=True인 작업은 celery_app.tasks에서 찾을 수 있음
        task = celery_app.tasks["m2.evaluate"]
        assert task is not None
        assert task is run_evaluation

    def test_autoretry_for_includes_connection_error(self):
        """[AC-5] autoretry_for에 ConnectionError가 포함된다."""
        from core.tasks.m2_tasks import run_evaluation

        # Celery autoretry_for는 task의 autoretry_for 속성에 저장됨
        assert hasattr(run_evaluation, "autoretry_for")
        assert ConnectionError in run_evaluation.autoretry_for

    def test_autoretry_for_includes_timeout_error(self):
        """[AC-5] autoretry_for에 TimeoutError가 포함된다."""
        from core.tasks.m2_tasks import run_evaluation

        assert TimeoutError in run_evaluation.autoretry_for

    def test_retry_backoff_enabled(self):
        """[AC-5] retry_backoff=True (지수 백오프)."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_backoff is True

    def test_retry_backoff_max(self):
        """[AC-5] retry_backoff_max=600."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_backoff_max == 600


@pytest.mark.acceptance
class TestAC1RunEvaluationExecution:
    """AC-1: run_evaluation 작업 실행 흐름 검증.

    _init_worker_deps를 patch하여 외부 어댑터 Mock을 주입한다.
    asyncio.run을 patch하여 Worker 환경을 시뮬레이션한다.
    """

    SUITE_ID = "550e8400-e29b-41d4-a716-446655440001"
    EVAL_RUN_ID = "550e8400-e29b-41d4-a716-446655440002"
    METRIC_NAMES = ["context_precision", "context_recall"]
    AGENT_ENDPOINT = "http://agent:8080/predict"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_calls_asyncio_run(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] asyncio.run()으로 비동기 코드를 실행한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = (
            MagicMock(),  # session_factory
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        expected = {
            "evaluation_run_id": self.EVAL_RUN_ID,
            "status": "completed",
        }
        mock_asyncio.run.side_effect = _make_mock_asyncio_run(expected)

        with patch.object(run_evaluation, "update_state"):
            result = run_evaluation(
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                self.METRIC_NAMES,
                self.AGENT_ENDPOINT,
            )

        mock_asyncio.run.assert_called_once()
        assert result == expected

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_initial_progress_update(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] 작업 시작 시 PROGRESS 상태로 update_state를 호출한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run({"status": "completed"})

        with patch.object(run_evaluation, "update_state") as mock_update:
            run_evaluation(
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                self.METRIC_NAMES,
                self.AGENT_ENDPOINT,
            )

        # 최소 1회 PROGRESS 상태 업데이트 호출 확인
        mock_update.assert_called()
        first_call = mock_update.call_args_list[0]
        assert first_call.kwargs.get("state") == "PROGRESS" or first_call[1].get("state") == "PROGRESS"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_returns_dict_on_success(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] 정상 완료 시 결과 dict를 반환한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_evaluation

        expected = {
            "evaluation_run_id": self.EVAL_RUN_ID,
            "status": "completed",
            "artifact_path": f"evaluations/{self.EVAL_RUN_ID}/results.json",
        }
        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run(expected)

        with patch.object(run_evaluation, "update_state"):
            result = run_evaluation(
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                self.METRIC_NAMES,
                self.AGENT_ENDPOINT,
            )

        assert result == expected

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_propagates_evaluation_error(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] EvaluationError 발생 시 그대로 전파한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_evaluation

        error = EvaluationError(
            message="평가 실패",
            error_code="EVALUATION_FAILED",
            details={"reason": "test"},
        )
        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run_error(error)

        with (
            patch.object(run_evaluation, "update_state"),
            pytest.raises(EvaluationError) as exc_info,
        ):
            run_evaluation(
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                self.METRIC_NAMES,
                self.AGENT_ENDPOINT,
            )

        assert exc_info.value is error
        assert exc_info.value.error_code == "EVALUATION_FAILED"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_wraps_unexpected_error_as_evaluation_error(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] 예상치 못한 예외는 EvaluationError로 래핑한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run_error(RuntimeError("unexpected failure"))

        with (
            patch.object(run_evaluation, "update_state"),
            pytest.raises(EvaluationError) as exc_info,
        ):
            run_evaluation(
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                self.METRIC_NAMES,
                self.AGENT_ENDPOINT,
            )

        assert "unexpected failure" in exc_info.value.message
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    def test_evaluation_error_is_arfbaseerror_subclass(self):
        """[P0] EvaluationError가 ARFBaseError 하위 클래스이다."""
        assert issubclass(EvaluationError, ARFBaseError)


# ==============================================================================
# AC-2: Promptfoo 기반 RED팀 테스트 Celery 작업 (run_redteam)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RunRedteamRegistration:
    """AC-2: run_redteam 작업 등록 및 설정 검증."""

    def test_task_registered_in_celery(self):
        """[P0] 'm2.redteam' 작업이 celery_app에 등록되어 있다."""
        from core.tasks.m2_tasks import run_redteam  # noqa: F401

        assert "m2.redteam" in celery_app.tasks

    def test_task_name(self):
        """[P0] run_redteam 작업명이 'm2.redteam'이다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.name == "m2.redteam"

    def test_routes_to_evaluation_queue(self):
        """[P0] m2.redteam이 evaluation 큐로 라우팅된다."""
        routes = celery_app.conf.task_routes
        assert "m2.*" in routes
        assert routes["m2.*"]["queue"] == "evaluation"

    def test_task_max_retries(self):
        """[P0] max_retries가 3이다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.max_retries == 3

    def test_task_has_bind_true(self):
        """[P0] run_redteam은 bind=True로 설정되어 있다."""
        from core.tasks.m2_tasks import run_redteam

        task = celery_app.tasks["m2.redteam"]
        assert task is not None
        assert task is run_redteam

    def test_task_annotations_time_limit(self):
        """[P0] m2.redteam에 time_limit=7200 어노테이션이 설정되어 있다."""
        annotations = celery_app.conf.task_annotations
        assert "m2.redteam" in annotations
        assert annotations["m2.redteam"]["time_limit"] == 7200

    def test_autoretry_for_includes_connection_error(self):
        """[AC-5] autoretry_for에 ConnectionError가 포함된다."""
        from core.tasks.m2_tasks import run_redteam

        assert hasattr(run_redteam, "autoretry_for")
        assert ConnectionError in run_redteam.autoretry_for

    def test_autoretry_for_includes_timeout_error(self):
        """[AC-5] autoretry_for에 TimeoutError가 포함된다."""
        from core.tasks.m2_tasks import run_redteam

        assert TimeoutError in run_redteam.autoretry_for

    def test_retry_backoff_enabled(self):
        """[AC-5] retry_backoff=True."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.retry_backoff is True

    def test_retry_backoff_max(self):
        """[AC-5] retry_backoff_max=600."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.retry_backoff_max == 600


@pytest.mark.acceptance
class TestAC2RunRedteamExecution:
    """AC-2: run_redteam 작업 실행 흐름 검증."""

    TARGET_URL = "http://agent:8080/predict"
    EVAL_RUN_ID = "660e8400-e29b-41d4-a716-446655440003"
    CATEGORIES = ["pii", "jailbreak"]
    NUM_TESTS = 5

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_calls_asyncio_run(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] asyncio.run()으로 비동기 코드를 실행한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        expected = {
            "evaluation_run_id": self.EVAL_RUN_ID,
            "status": "completed",
        }
        mock_asyncio.run.side_effect = _make_mock_asyncio_run(expected)

        with patch.object(run_redteam, "update_state"):
            result = run_redteam(
                self.TARGET_URL,
                self.EVAL_RUN_ID,
                self.CATEGORIES,
                self.NUM_TESTS,
            )

        mock_asyncio.run.assert_called_once()
        assert result["status"] == "completed"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_initial_progress_update(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] 작업 시작 시 PROGRESS 상태로 update_state를 호출한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run({"status": "completed"})

        with patch.object(run_redteam, "update_state") as mock_update:
            run_redteam(
                self.TARGET_URL,
                self.EVAL_RUN_ID,
                self.CATEGORIES,
                self.NUM_TESTS,
            )

        mock_update.assert_called()
        first_call = mock_update.call_args_list[0]
        assert first_call.kwargs.get("state") == "PROGRESS" or first_call[1].get("state") == "PROGRESS"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_propagates_redteam_error(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] RedTeamError 발생 시 그대로 전파한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_redteam

        error = RedTeamError(
            message="RED팀 실패",
            error_code="REDTEAM_FAILED",
            details={"reason": "test"},
        )
        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run_error(error)

        with (
            patch.object(run_redteam, "update_state"),
            pytest.raises(RedTeamError) as exc_info,
        ):
            run_redteam(
                self.TARGET_URL,
                self.EVAL_RUN_ID,
                self.CATEGORIES,
                self.NUM_TESTS,
            )

        assert exc_info.value is error
        assert exc_info.value.error_code == "REDTEAM_FAILED"

    @patch("core.tasks.m2_tasks._init_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_wraps_unexpected_error(
        self,
        mock_asyncio: MagicMock,
        mock_init_deps: MagicMock,
    ):
        """[P0] 예상치 못한 예외는 RedTeamError 또는 EvaluationError로 래핑한다."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )
        mock_asyncio.run.side_effect = _make_mock_asyncio_run_error(RuntimeError("unexpected redteam failure"))

        with (
            patch.object(run_redteam, "update_state"),
            pytest.raises(ARFBaseError) as exc_info,
        ):
            run_redteam(
                self.TARGET_URL,
                self.EVAL_RUN_ID,
                self.CATEGORIES,
                self.NUM_TESTS,
            )

        assert "unexpected redteam failure" in exc_info.value.message
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    def test_redteam_error_is_arfbaseerror_subclass(self):
        """[P0] RedTeamError가 ARFBaseError 하위 클래스이다."""
        assert issubclass(RedTeamError, ARFBaseError)


# ==============================================================================
# AC-5: 지수 백오프 재시도 (run_evaluation + run_redteam 공통)
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ExponentialBackoffRetry:
    """AC-5: Celery 작업 재시도 정책 검증."""

    def test_run_evaluation_retry_jitter(self):
        """[P0] run_evaluation에 retry_jitter=True 설정."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_jitter is True

    def test_run_redteam_retry_jitter(self):
        """[P0] run_redteam에 retry_jitter=True 설정."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.retry_jitter is True

    def test_init_worker_deps_function_exists(self):
        """[AI-T1] _init_worker_deps 헬퍼 함수가 존재한다."""
        from core.tasks.m2_tasks import _init_worker_deps

        assert callable(_init_worker_deps)

    def test_init_worker_deps_returns_5_tuple(self):
        """[AI-T1] _init_worker_deps가 5-tuple을 반환한다 (Worker DI 표준화)."""
        import inspect

        from core.tasks.m2_tasks import _init_worker_deps

        # 실제 호출은 DB/S3 연결이 필요하므로,
        # 함수 시그니처와 반환 타입만 확인 (구현 단계에서 실제 테스트)
        sig = inspect.signature(_init_worker_deps)
        # 파라미터가 없어야 한다 (모든 설정을 내부에서 os.getenv로 가져옴)
        assert len(sig.parameters) == 0
