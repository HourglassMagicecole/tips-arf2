"""core/tasks/m2_tasks.py 단위 테스트.

run_evaluation, run_redteam Celery 작업 및 init_m2_worker_deps 헬퍼 테스트.
외부 의존성(DB, S3, RAGAS, Promptfoo, asyncio)은 Mock으로 대체한다.
"""

import inspect
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.exceptions import (
    ARFBaseError,
    EvaluationError,
    PromptfooExecutionError,
    PromptfooTimeoutError,
    RedTeamError,
)
from core.tasks.celery_app import celery_app
from tests.helpers.celery_test_helpers import (
    make_mock_asyncio_run,
    make_mock_asyncio_run_error,
    make_mock_worker_loop,
    make_mock_worker_loop_error,
)

# ==============================================================================
# init_m2_worker_deps 헬퍼
# ==============================================================================


class TestInitWorkerDeps:
    """init_m2_worker_deps 헬퍼 함수 단위 테스트."""

    def test_exists_and_callable(self):
        """init_m2_worker_deps가 callable이다."""
        from core.tasks.worker_deps import init_m2_worker_deps

        assert callable(init_m2_worker_deps)

    def test_no_parameters(self):
        """init_m2_worker_deps에 파라미터가 없다 (os.getenv로 설정 가져옴)."""
        from core.tasks.worker_deps import init_m2_worker_deps

        sig = inspect.signature(init_m2_worker_deps)
        assert len(sig.parameters) == 0


# ==============================================================================
# run_evaluation 작업 속성
# ==============================================================================


class TestRunEvaluationAttributes:
    """run_evaluation Celery 작업 속성 단위 테스트."""

    def test_task_name(self):
        """작업명이 'm2.evaluate'이다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.name == "m2.evaluate"

    def test_max_retries(self):
        """max_retries가 3이다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.max_retries == 3

    def test_autoretry_for_connection_error(self):
        """autoretry_for에 ConnectionError 포함."""
        from core.tasks.m2_tasks import run_evaluation

        assert ConnectionError in run_evaluation.autoretry_for

    def test_autoretry_for_timeout_error(self):
        """autoretry_for에 TimeoutError 포함."""
        from core.tasks.m2_tasks import run_evaluation

        assert TimeoutError in run_evaluation.autoretry_for

    def test_retry_backoff_enabled(self):
        """retry_backoff=True."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_backoff is True

    def test_retry_backoff_max(self):
        """retry_backoff_max=600."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_backoff_max == 600

    def test_retry_jitter(self):
        """retry_jitter=True."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.retry_jitter is True

    def test_registered_in_celery(self):
        """celery_app.tasks에 등록되어 있다."""
        from core.tasks.m2_tasks import run_evaluation  # noqa: F401

        assert "m2.evaluate" in celery_app.tasks


# ==============================================================================
# run_evaluation 실행 흐름
# ==============================================================================


class TestRunEvaluationExecution:
    """run_evaluation 실행 흐름 단위 테스트."""

    SUITE_ID = "550e8400-e29b-41d4-a716-446655440001"
    EVAL_RUN_ID = "550e8400-e29b-41d4-a716-446655440002"
    METRIC_NAMES = ["context_precision"]
    AGENT_ENDPOINT = "http://agent:8080/predict"

    def _mock_deps(self):
        """Mock 의존성 5-tuple 반환."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        return (
            MagicMock(),  # session_factory
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )

    # run_evaluation은 asyncio.run()이 아니라 worker 공유 이벤트 루프를 사용하므로
    # (hotfix_20260811_on_failure_loop) get_worker_event_loop를 patch해야 한다.
    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_returns_result_on_success(self, mock_get_loop, mock_init_deps):
        """정상 완료 시 결과 dict를 반환한다."""
        from core.tasks.m2_tasks import run_evaluation

        expected = {"status": "completed", "evaluation_run_id": self.EVAL_RUN_ID}
        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop(expected)

        with patch.object(run_evaluation, "update_state"):
            result = run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)

        assert result == expected

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_updates_progress_on_start(self, mock_get_loop, mock_init_deps):
        """시작 시 PROGRESS 상태로 업데이트한다."""
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop({"status": "completed"})

        with patch.object(run_evaluation, "update_state") as mock_update:
            run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)

        mock_update.assert_called()
        first_call = mock_update.call_args_list[0]
        assert first_call.kwargs.get("state") == "PROGRESS"

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_propagates_evaluation_error(self, mock_get_loop, mock_init_deps):
        """EvaluationError는 그대로 전파한다."""
        from core.tasks.m2_tasks import run_evaluation

        error = EvaluationError(message="평가 실패", error_code="EVAL_FAILED", details={})
        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop_error(error)

        with patch.object(run_evaluation, "update_state"), pytest.raises(EvaluationError) as exc_info:
            run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)

        # 다른 경로에서 발생한 EvaluationError가 아니라 주입한 그 예외여야 한다
        assert exc_info.value is error

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_wraps_unexpected_error(self, mock_get_loop, mock_init_deps):
        """예상치 못한 에러는 EvaluationError로 래핑한다."""
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop_error(RuntimeError("unexpected"))

        with patch.object(run_evaluation, "update_state"), pytest.raises(EvaluationError) as exc_info:
            run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)

        assert "unexpected" in exc_info.value.message
        assert isinstance(exc_info.value.__cause__, RuntimeError)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_connection_error_not_wrapped(self, mock_get_loop, mock_init_deps):
        """ConnectionError는 EvaluationError로 래핑하지 않고 그대로 전파한다 (autoretry_for 활성화)."""
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop_error(ConnectionError("connection lost"))

        with patch.object(run_evaluation, "update_state"), pytest.raises(ConnectionError):
            run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.worker_deps.get_worker_event_loop")
    def test_timeout_error_not_wrapped(self, mock_get_loop, mock_init_deps):
        """TimeoutError는 EvaluationError로 래핑하지 않고 그대로 전파한다 (autoretry_for 활성화)."""
        from core.tasks.m2_tasks import run_evaluation

        mock_init_deps.return_value = self._mock_deps()
        mock_get_loop.return_value = make_mock_worker_loop_error(TimeoutError("timed out"))

        with patch.object(run_evaluation, "update_state"), pytest.raises(TimeoutError):
            run_evaluation(self.SUITE_ID, self.EVAL_RUN_ID, self.METRIC_NAMES, self.AGENT_ENDPOINT)


# ==============================================================================
# run_redteam 작업 속성
# ==============================================================================


class TestRunRedteamAttributes:
    """run_redteam Celery 작업 속성 단위 테스트."""

    def test_task_name(self):
        """작업명이 'm2.redteam'이다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.name == "m2.redteam"

    def test_max_retries(self):
        """max_retries가 3이다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.max_retries == 3

    def test_autoretry_for_connection_error(self):
        """autoretry_for에 ConnectionError 포함."""
        from core.tasks.m2_tasks import run_redteam

        assert ConnectionError in run_redteam.autoretry_for

    def test_autoretry_for_timeout_error(self):
        """autoretry_for에 TimeoutError 포함."""
        from core.tasks.m2_tasks import run_redteam

        assert TimeoutError in run_redteam.autoretry_for

    def test_retry_backoff_enabled(self):
        """retry_backoff=True."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.retry_backoff is True

    def test_retry_jitter(self):
        """retry_jitter=True."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.retry_jitter is True

    def test_registered_in_celery(self):
        """celery_app.tasks에 등록되어 있다."""
        from core.tasks.m2_tasks import run_redteam  # noqa: F401

        assert "m2.redteam" in celery_app.tasks


# ==============================================================================
# run_redteam 실행 흐름
# ==============================================================================


class TestRunRedteamExecution:
    """run_redteam 실행 흐름 단위 테스트."""

    TARGET_URL = "http://agent:8080/predict"
    EVAL_RUN_ID = "660e8400-e29b-41d4-a716-446655440003"
    CATEGORIES = ["pii", "jailbreak"]
    NUM_TESTS = 5

    def _mock_deps(self):
        """Mock 의존성 5-tuple 반환."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        return (
            MagicMock(),
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_returns_result_on_success(self, mock_asyncio, mock_init_deps):
        """정상 완료 시 결과 dict를 반환한다."""
        from core.tasks.m2_tasks import run_redteam

        expected = {"status": "completed"}
        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run(expected)

        with patch.object(run_redteam, "update_state"):
            result = run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

        assert result == expected

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_propagates_redteam_error(self, mock_asyncio, mock_init_deps):
        """RedTeamError는 그대로 전파한다."""
        from core.tasks.m2_tasks import run_redteam

        error = RedTeamError(message="RED팀 실패", error_code="REDTEAM_FAILED", details={})
        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(error)

        with patch.object(run_redteam, "update_state"), pytest.raises(RedTeamError):
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_wraps_unexpected_error(self, mock_asyncio, mock_init_deps):
        """예상치 못한 에러는 ARFBaseError 하위로 래핑한다."""
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(RuntimeError("unexpected redteam"))

        with patch.object(run_redteam, "update_state"), pytest.raises(ARFBaseError):
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_connection_error_not_wrapped(self, mock_asyncio, mock_init_deps):
        """ConnectionError는 RedTeamError로 래핑하지 않고 그대로 전파한다 (autoretry_for 활성화)."""
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(ConnectionError("connection lost"))

        with patch.object(run_redteam, "update_state"), pytest.raises(ConnectionError):
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_timeout_error_not_wrapped(self, mock_asyncio, mock_init_deps):
        """TimeoutError는 RedTeamError로 래핑하지 않고 그대로 전파한다 (autoretry_for 활성화)."""
        from core.tasks.m2_tasks import run_redteam

        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(TimeoutError("timed out"))

        with patch.object(run_redteam, "update_state"), pytest.raises(TimeoutError):
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_promptfoo_execution_error_not_wrapped(self, mock_asyncio, mock_init_deps):
        """PromptfooExecutionError는 RedTeamError로 래핑하지 않고 그대로 전파한다."""
        from core.tasks.m2_tasks import run_redteam

        error = PromptfooExecutionError(
            message="Promptfoo CLI 실행 실패",
            error_code="PROMPTFOO_EXEC_FAILED",
            details={"exit_code": 1},
        )
        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(error)

        with patch.object(run_redteam, "update_state"), pytest.raises(PromptfooExecutionError) as exc_info:
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

        # 원래 예외 타입 보존 확인 — RedTeamError로 래핑되지 않음
        assert exc_info.value is error
        assert exc_info.value.error_code == "PROMPTFOO_EXEC_FAILED"

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    @patch("core.tasks.m2_tasks.asyncio")
    def test_promptfoo_timeout_error_not_wrapped(self, mock_asyncio, mock_init_deps):
        """PromptfooTimeoutError는 RedTeamError로 래핑하지 않고 그대로 전파한다."""
        from core.tasks.m2_tasks import run_redteam

        error = PromptfooTimeoutError(
            message="Promptfoo CLI 타임아웃",
            error_code="PROMPTFOO_TIMEOUT",
            details={"timeout": 3600},
        )
        mock_init_deps.return_value = self._mock_deps()
        mock_asyncio.run.side_effect = make_mock_asyncio_run_error(error)

        with patch.object(run_redteam, "update_state"), pytest.raises(PromptfooTimeoutError) as exc_info:
            run_redteam(self.TARGET_URL, self.EVAL_RUN_ID, self.CATEGORIES, self.NUM_TESTS)

        # 원래 예외 타입 보존 확인 — RedTeamError로 래핑되지 않음
        assert exc_info.value is error
        assert exc_info.value.error_code == "PROMPTFOO_TIMEOUT"

    @pytest.mark.asyncio
    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    async def test_async_result_includes_timing_fields(self, mock_init_deps):
        """비동기 RED팀 완료 payload에 시간 필드 3종이 포함된다."""
        from uuid import uuid4

        from core.tasks.m2_tasks import _async_run_redteam
        from modules.m2.schemas import RedTeamResponse

        session = AsyncMock()
        session_cm = AsyncMock()
        session_cm.__aenter__.return_value = session
        session_cm.__aexit__.return_value = False
        session_factory = MagicMock(return_value=session_cm)

        storage_adapter = MagicMock()
        storage_adapter.default_bucket = "tips-arf2"
        mock_init_deps.return_value = (
            session_factory,
            storage_adapter,
            MagicMock(),
            MagicMock(),
            MagicMock(),
        )

        task_self = MagicMock()
        redteam_response = RedTeamResponse(
            redteam_id=uuid4(),
            findings=[],
            category_summary=[],
            total_tests=6,
            passed_tests=4,
            failed_tests=2,
            execution_time_ms=3210.0,
            system_time_ms=260.0,
            promptfoo_time_ms=2950.0,
            generate_time_ms=450.0,
            evaluate_time_ms=2500.0,
        )

        with (
            patch("modules.m2.service.M2Service") as mock_service_cls,
            patch("modules.m2.redteam.M2RedTeamRunner") as mock_runner_cls,
        ):
            mock_service = AsyncMock()
            mock_service_cls.return_value = mock_service

            mock_runner = MagicMock()
            mock_runner.run_redteam_with_progress = AsyncMock(return_value=redteam_response)
            mock_runner_cls.return_value = mock_runner

            result = await _async_run_redteam(
                task_self=task_self,
                target_url=self.TARGET_URL,
                evaluation_run_id=self.EVAL_RUN_ID,
                categories=self.CATEGORIES,
                num_tests=self.NUM_TESTS,
                api_key=None,
                target_label="test-agent",
                timeout=3600,
            )

        assert result["evaluation_run_id"] == self.EVAL_RUN_ID
        assert result["execution_time_ms"] == 3210.0
        assert result["system_time_ms"] == 260.0
        assert result["promptfoo_time_ms"] == 2950.0
        assert result["generate_time_ms"] == 450.0
        assert result["evaluate_time_ms"] == 2500.0
        assert result["total_tests"] == 6
        assert result["passed_tests"] == 4
        assert result["failed_tests"] == 2


# ==============================================================================
# _M2TaskBase on_failure 콜백
# ==============================================================================


class TestM2TaskBaseOnFailure:
    """_M2TaskBase.on_failure 콜백 단위 테스트."""

    EVAL_RUN_ID = "770e8400-e29b-41d4-a716-446655440004"

    def _mock_deps(self):
        """Mock 의존성 5-tuple 반환."""
        from core.adapters.promptfoo_adapter import PromptfooAdapter
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        return (
            MagicMock(),  # session_factory
            MagicMock(spec=StorageAdapter),
            MagicMock(spec=RAGASAdapter),
            MagicMock(spec=PromptfooAdapter),
            MagicMock(spec=LLMCostTracker),
        )

    def test_on_failure_exists(self):
        """_M2TaskBase 클래스에 on_failure 메서드가 정의되어 있다."""
        from core.tasks.m2_tasks import _M2TaskBase

        assert hasattr(_M2TaskBase, "on_failure")
        assert callable(_M2TaskBase.on_failure)

    def test_run_evaluation_uses_m2_task_base(self):
        """run_evaluation 작업이 _M2TaskBase를 base로 사용한다."""
        from core.tasks.m2_tasks import _M2TaskBase, run_evaluation

        assert isinstance(run_evaluation, _M2TaskBase)

    def test_run_redteam_uses_m2_task_base(self):
        """run_redteam 작업이 _M2TaskBase를 base로 사용한다."""
        from core.tasks.m2_tasks import _M2TaskBase, run_redteam

        assert isinstance(run_redteam, _M2TaskBase)

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    def test_on_failure_calls_update_status(self, mock_init_deps):
        """on_failure 콜백이 status='failed' 갱신을 시도한다."""
        from core.tasks.m2_tasks import _M2TaskBase

        mock_session = MagicMock()
        mock_session_factory = MagicMock()
        mock_session_factory.return_value.__aenter__ = MagicMock(return_value=mock_session)
        mock_session_factory.return_value.__aexit__ = MagicMock(return_value=False)

        deps = self._mock_deps()
        mock_init_deps.return_value = deps

        task_instance = _M2TaskBase()
        # args[1]이 evaluation_run_id
        args = ("some_suite_id", self.EVAL_RUN_ID, ["metric"], "http://agent")

        # hotfix_20260811_on_failure_loop: on_failure는 asyncio.run() 대신
        # worker 공유 이벤트 루프를 사용한다 (asyncpg 커넥션 루프 충돌 방지).
        call_log = []

        def mock_run_until_complete(coro, *a, **kw):
            if hasattr(coro, "close"):
                coro.close()
            call_log.append("run_until_complete_called")

        mock_loop = MagicMock()
        mock_loop.run_until_complete.side_effect = mock_run_until_complete

        with patch("core.tasks.worker_deps.get_worker_event_loop", return_value=mock_loop):
            task_instance.on_failure(
                exc=ConnectionError("max retries exceeded"),
                task_id="test-task-id",
                args=args,
                kwargs={},
                einfo=None,
            )

        # worker 루프에서 status 갱신이 실행되었는지 확인
        assert len(call_log) == 1

    def test_on_failure_skips_when_no_eval_run_id(self):
        """evaluation_run_id가 없으면 on_failure가 조기 반환한다."""
        from core.tasks.m2_tasks import _M2TaskBase

        task_instance = _M2TaskBase()
        # args가 비어있으면 evaluation_run_id 추출 불가
        args = ()

        with patch("core.tasks.m2_tasks.init_m2_worker_deps") as mock_init:
            task_instance.on_failure(
                exc=ConnectionError("fail"),
                task_id="test-task-id",
                args=args,
                kwargs={},
                einfo=None,
            )
            # init_m2_worker_deps가 호출되지 않아야 함
            mock_init.assert_not_called()

    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    def test_on_failure_handles_update_exception_gracefully(self, mock_init_deps):
        """on_failure에서 status 갱신 실패 시 예외를 삼키고 경고만 로깅한다."""
        from core.tasks.m2_tasks import _M2TaskBase

        # init_m2_worker_deps가 예외를 발생시키면 on_failure는 조용히 실패
        mock_init_deps.side_effect = RuntimeError("deps init failed")

        task_instance = _M2TaskBase()
        args = ("suite_id", self.EVAL_RUN_ID)

        # 예외가 전파되지 않아야 함
        task_instance.on_failure(
            exc=ConnectionError("max retries exceeded"),
            task_id="test-task-id",
            args=args,
            kwargs={},
            einfo=None,
        )


# ==============================================================================
# 좀비 태스크 방어 (hotfix_20260811_zombie_task)
# ==============================================================================


class TestTaskExpiry:
    """A: 오래된 태스크 자동 폐기(expires) 설정 단위 테스트."""

    # kombu redis transport의 기본 visibility_timeout (초).
    # 워커가 강제 종료되면 이 시간 뒤에 미확인 메시지가 큐로 되돌아온다.
    REDIS_VISIBILITY_TIMEOUT = 3600

    def test_run_evaluation_has_expires(self):
        """run_evaluation에 만료 시간이 설정되어 있다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation.expires is not None
        assert run_evaluation.expires > 0

    def test_run_redteam_has_expires(self):
        """run_redteam에 만료 시간이 설정되어 있다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam.expires is not None
        assert run_redteam.expires > 0

    def test_expires_below_redis_visibility_timeout(self):
        """만료 시간이 visibility_timeout보다 짧아야 재배달된 좀비 태스크가 실행 전에 폐기된다."""
        from core.tasks.m2_tasks import run_evaluation, run_redteam

        assert run_evaluation.expires < self.REDIS_VISIBILITY_TIMEOUT
        assert run_redteam.expires < self.REDIS_VISIBILITY_TIMEOUT


class TestSkipsDeletedEvaluationRun:
    """B: evaluation_run 행이 삭제된 태스크를 에러 없이 스킵하는지 단위 테스트."""

    SUITE_ID = "550e8400-e29b-41d4-a716-446655440001"
    EVAL_RUN_ID = "550e8400-e29b-41d4-a716-446655440002"

    def _mock_deps_with_missing_run(self):
        """session.get()이 None을 반환하는(=행이 삭제된) 의존성 5-tuple."""
        session = AsyncMock()
        session.get = AsyncMock(return_value=None)
        session_cm = AsyncMock()
        session_cm.__aenter__.return_value = session
        session_cm.__aexit__.return_value = False
        session_factory = MagicMock(return_value=session_cm)

        storage_adapter = MagicMock()
        storage_adapter.default_bucket = "tips-arf2"
        return (
            session_factory,
            storage_adapter,
            MagicMock(),
            MagicMock(),
            MagicMock(),
        )

    @pytest.mark.asyncio
    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    async def test_evaluate_returns_skipped_when_run_deleted(self, mock_init_deps):
        """평가 대상 EvaluationRunRecord가 없으면 에러 없이 skipped를 반환한다."""
        from core.tasks.m2_tasks import _async_run_evaluation

        mock_init_deps.return_value = self._mock_deps_with_missing_run()

        with patch("modules.m2.evaluator.M2Evaluator") as mock_evaluator_cls:
            result = await _async_run_evaluation(
                MagicMock(),
                self.SUITE_ID,
                self.EVAL_RUN_ID,
                ["faithfulness"],
                "http://test-agent:8100/chat",
            )

        assert result["status"] == "skipped"
        assert result["evaluation_run_id"] == self.EVAL_RUN_ID
        # 평가 자체가 시작되지 않아야 한다 (S3/LLM 호출 없음)
        mock_evaluator_cls.assert_not_called()

    @pytest.mark.asyncio
    @patch("core.tasks.m2_tasks.init_m2_worker_deps")
    async def test_redteam_returns_skipped_when_run_deleted(self, mock_init_deps):
        """RED팀 대상 EvaluationRunRecord가 없으면 에러 없이 skipped를 반환한다."""
        from core.tasks.m2_tasks import _async_run_redteam

        mock_init_deps.return_value = self._mock_deps_with_missing_run()

        with patch("modules.m2.redteam.M2RedTeamRunner") as mock_runner_cls:
            result = await _async_run_redteam(
                task_self=MagicMock(),
                target_url="http://test-agent:8100/chat",
                evaluation_run_id=self.EVAL_RUN_ID,
                categories=["pii"],
                num_tests=2,
                api_key=None,
                target_label="test-agent",
                timeout=60,
            )

        assert result["status"] == "skipped"
        assert result["evaluation_run_id"] == self.EVAL_RUN_ID
        mock_runner_cls.assert_not_called()
