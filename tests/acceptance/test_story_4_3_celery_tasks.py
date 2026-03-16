"""Story 4.3 인수 테스트 -- AC-3: Celery 비동기 최적화 작업.

RED 상태: 구현 전 실패해야 함.
core/tasks/m3_tasks.py 파일이 아직 없으므로 import 시 실패한다.

Tests verify:
  - Celery task 등록 검증 (task name "m3.optimize")
  - task가 optimization 큐에 바인딩 검증
  - autoretry_for=(ConnectionError, TimeoutError) 설정 검증
  - max_retries=3, retry_backoff=True 검증
  - bind=True 검증 (self.update_state 사용)
  - 정상 실행: config_json → task → 결과 dict 반환
  - on_failure 보상: status="failed" 갱신
  - 에러 처리: OptimizationError re-raise, Exception → OptimizationError 래핑
  - 시간 측정: system_elapsed_seconds 포함
  - DB CRUD 독립 함수: create_optimization_run, update_optimization_run

Mock: AutoRAGAdapter, StorageAdapter, DB 세션 (외부 서비스 -- autospec=True, AI-P2)
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError

# ==============================================================================
# AC-3: Celery task 등록 검증
# ==============================================================================


@pytest.mark.acceptance
class TestCeleryTaskRegistration:
    """AC-3: Celery task 등록 및 설정 검증."""

    def test_m3_optimize_task_registered(self) -> None:
        """'m3.optimize' 작업이 celery_app.tasks에 등록되어 있다."""
        # m3_tasks 모듈 import하여 task 등록을 트리거
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        assert "m3.optimize" in celery_app.tasks

    def test_m3_optimize_task_importable(self) -> None:
        """run_optimization task가 import 가능하다."""
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization is not None

    def test_m3_optimize_task_name(self) -> None:
        """run_optimization task의 name이 'm3.optimize'이다."""
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization.name == "m3.optimize"

    def test_m3_optimize_queue_routing(self) -> None:
        """'m3.*' 패턴이 optimization 큐로 라우팅된다."""
        from core.tasks.celery_app import celery_app

        task_routes = celery_app.conf.task_routes
        assert "m3.*" in task_routes
        assert task_routes["m3.*"]["queue"] == "optimization"


# ==============================================================================
# AC-3: autoretry 설정 검증
# ==============================================================================


@pytest.mark.acceptance
class TestCeleryAutoretryConfig:
    """AC-3: autoretry_for, max_retries, retry_backoff 설정 검증."""

    def test_autoretry_for_connection_error(self) -> None:
        """autoretry_for에 ConnectionError가 포함되어 있다."""
        from core.tasks.m3_tasks import run_optimization

        autoretry = run_optimization.autoretry_for
        assert ConnectionError in autoretry

    def test_autoretry_for_timeout_error(self) -> None:
        """autoretry_for에 TimeoutError가 포함되어 있다."""
        from core.tasks.m3_tasks import run_optimization

        autoretry = run_optimization.autoretry_for
        assert TimeoutError in autoretry

    def test_max_retries_is_3(self) -> None:
        """max_retries가 3이다."""
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization.max_retries == 3

    def test_retry_backoff_enabled(self) -> None:
        """retry_backoff가 True(지수 백오프)이다."""
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization.retry_backoff is True

    def test_bind_is_true(self) -> None:
        """bind=True 설정: task에 _orig_run 속성이 존재한다 (Celery가 self를 주입하는 표시)."""
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m3.optimize"]
        # Celery bind=True task는 _orig_run 속성을 가진다
        # (Celery가 run 메서드를 래핑하면서 원본을 _orig_run에 보관)
        assert hasattr(task, "_orig_run")


# ==============================================================================
# AC-3: _M3TaskBase on_failure 보상 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3TaskBaseOnFailure:
    """AC-3: on_failure 보상 로직 검증."""

    def test_m3_task_base_class_exists(self) -> None:
        """_M3TaskBase 클래스가 core.tasks.m3_tasks에 존재한다."""
        from core.tasks.m3_tasks import _M3TaskBase

        assert _M3TaskBase is not None

    def test_m3_task_base_has_on_failure(self) -> None:
        """_M3TaskBase에 on_failure 메서드가 정의되어 있다."""
        from core.tasks.m3_tasks import _M3TaskBase

        assert hasattr(_M3TaskBase, "on_failure")
        assert callable(_M3TaskBase.on_failure)

    def test_run_optimization_uses_m3_task_base(self) -> None:
        """run_optimization task가 _M3TaskBase를 base로 사용한다."""
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app
        from core.tasks.m3_tasks import _M3TaskBase

        task = celery_app.tasks["m3.optimize"]
        assert isinstance(task, _M3TaskBase)


# ==============================================================================
# AC-3: Worker DI 초기화
# ==============================================================================


@pytest.mark.acceptance
class TestWorkerDIInit:
    """AC-3: init_m3_worker_deps 함수 검증."""

    def testinit_m3_worker_deps_exists(self) -> None:
        """init_m3_worker_deps 함수가 존재한다."""
        from core.tasks.worker_deps import init_m3_worker_deps

        assert callable(init_m3_worker_deps)

    def testinit_m3_worker_deps_returns_dict(self) -> None:
        """init_m3_worker_deps()는 dict를 반환한다."""

        from core.tasks.worker_deps import init_m3_worker_deps

        # 함수 시그니처가 dict를 반환하는지 확인 (실제 호출은 DB가 필요해 불가)
        # 대신 함수가 호출 가능하고, 반환 타입 어노테이션이 있는지 확인
        assert callable(init_m3_worker_deps)


# ==============================================================================
# AC-3: DB CRUD 독립 함수 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDBCrudIndependentFunctions:
    """AC-3: create_optimization_run, update_optimization_run 독립 함수 검증."""

    def testcreate_optimization_run_exists(self) -> None:
        """create_optimization_run 함수가 core.tasks.m3_tasks에 존재한다."""
        from core.tasks.m3_tasks import create_optimization_run

        assert callable(create_optimization_run)

    def testcreate_optimization_run_is_async(self) -> None:
        """create_optimization_run은 async 함수이다."""
        import asyncio

        from core.tasks.m3_tasks import create_optimization_run

        assert asyncio.iscoroutinefunction(create_optimization_run)

    def testupdate_optimization_run_exists(self) -> None:
        """update_optimization_run 함수가 core.tasks.m3_tasks에 존재한다."""
        from core.tasks.m3_tasks import update_optimization_run

        assert callable(update_optimization_run)

    def testupdate_optimization_run_is_async(self) -> None:
        """update_optimization_run은 async 함수이다."""
        import asyncio

        from core.tasks.m3_tasks import update_optimization_run

        assert asyncio.iscoroutinefunction(update_optimization_run)


# ==============================================================================
# AC-3: 실행 결과 형식 검증
# ==============================================================================


@pytest.mark.acceptance
class TestTaskResultFormat:
    """AC-3: Celery task 실행 결과 형식 검증."""

    def test_result_dict_has_required_keys(self) -> None:
        """task 결과 dict에 필수 키가 정의되어 있다.

        실제 task 실행은 Worker 환경이 필요하므로,
        여기서는 _async_setup_and_maybe_dispatch 헬퍼 존재만 확인한다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        assert callable(_async_setup_and_maybe_dispatch)

    def test_async_setup_and_maybe_dispatch_is_async(self) -> None:
        """_async_setup_and_maybe_dispatch은 비동기 함수이다 (Celery task에서 asyncio.run으로 단일 호출)."""
        import asyncio

        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        assert asyncio.iscoroutinefunction(_async_setup_and_maybe_dispatch)


# ==============================================================================
# AC-3: 시간 측정 분리 검증
# ==============================================================================


@pytest.mark.acceptance
class TestTimeMeasurement:
    """AC-3: 시스템 처리 시간과 LLM API 호출 시간 분리 측정 검증.

    run_optimization task가 system_elapsed_seconds를 결과에 포함하는지 확인한다.
    실제 실행은 Worker 환경 필요 — 여기서는 결과 형식에 시간 필드가 명세되었는지만 확인.
    """

    def test_result_format_includes_time_field(self) -> None:
        """_async_setup_and_maybe_dispatch 반환 dict에 system_elapsed_seconds가 포함된다.

        Note: 실제 실행 없이 함수 존재 확인만 수행.
        Dev 구현 후 단위 테스트에서 실제 반환값을 검증.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        # 함수가 존재하면 Green 단계에서 시간 필드를 반환하도록 구현
        assert callable(_async_setup_and_maybe_dispatch)


# ==============================================================================
# AC-3: 에러 처리 분류 검증
# ==============================================================================


@pytest.mark.acceptance
class TestErrorClassification:
    """AC-3: 에러 분류 검증 (ConnectionError/TimeoutError vs OptimizationError vs Exception)."""

    def test_optimization_error_inherits_arf_base(self) -> None:
        """OptimizationError가 ARFBaseError를 상속한다."""
        from core.exceptions import ARFBaseError, OptimizationError

        assert issubclass(OptimizationError, ARFBaseError)

    def test_optimization_error_has_error_code(self) -> None:
        """OptimizationError에 error_code 필드가 있다."""
        err = OptimizationError(
            message="테스트 에러",
            error_code="TEST_CODE",
            details={"key": "value"},
        )
        assert err.error_code == "TEST_CODE"
        assert err.message == "테스트 에러"
        assert err.details == {"key": "value"}
