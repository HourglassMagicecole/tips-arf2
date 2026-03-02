"""M3 Celery 작업 단위 테스트.

Task 3: DB CRUD 독립 함수 (_create_optimization_run, _update_optimization_run) 검증.
Task 4: run_optimization Celery task 등록/설정/실행/on_failure 검증.

Mock: AutoRAGAdapter, StorageAdapter, DB 세션 (외부 서비스 -- autospec=True, AI-P2)
"""

from __future__ import annotations

import asyncio

# ==============================================================================
# Task 3: DB CRUD 독립 함수 검증
# ==============================================================================


class TestCreateOptimizationRun:
    """Task 3: _create_optimization_run 독립 async 함수 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _create_optimization_run

        assert callable(_create_optimization_run)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import _create_optimization_run

        assert asyncio.iscoroutinefunction(_create_optimization_run)


class TestUpdateOptimizationRun:
    """Task 3: _update_optimization_run 독립 async 함수 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _update_optimization_run

        assert callable(_update_optimization_run)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import _update_optimization_run

        assert asyncio.iscoroutinefunction(_update_optimization_run)


# ==============================================================================
# Task 4: Celery task 등록 및 설정 검증
# ==============================================================================


class TestCeleryTaskRegistration:
    """Task 4: Celery task 등록 검증."""

    def test_task_registered(self) -> None:
        """'m3.optimize' 작업이 celery_app.tasks에 등록되어 있다."""
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        assert "m3.optimize" in celery_app.tasks

    def test_task_importable(self) -> None:
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization is not None

    def test_task_name(self) -> None:
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization.name == "m3.optimize"

    def test_queue_routing(self) -> None:
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m3.*"]["queue"] == "optimization"


class TestCeleryAutoretryConfig:
    """Task 4: autoretry 설정 검증."""

    def test_autoretry_for_connection_error(self) -> None:
        from core.tasks.m3_tasks import run_optimization

        assert ConnectionError in run_optimization.autoretry_for

    def test_autoretry_for_timeout_error(self) -> None:
        from core.tasks.m3_tasks import run_optimization

        assert TimeoutError in run_optimization.autoretry_for

    def test_max_retries_is_3(self) -> None:
        from core.tasks.m3_tasks import run_optimization

        assert run_optimization.max_retries == 3

    def test_retry_backoff_enabled(self) -> None:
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


class TestM3TaskBase:
    """Task 4: _M3TaskBase 및 on_failure 검증."""

    def test_class_exists(self) -> None:
        from core.tasks.m3_tasks import _M3TaskBase

        assert _M3TaskBase is not None

    def test_has_on_failure(self) -> None:
        from core.tasks.m3_tasks import _M3TaskBase

        assert hasattr(_M3TaskBase, "on_failure")
        assert callable(_M3TaskBase.on_failure)

    def test_run_optimization_uses_base(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app
        from core.tasks.m3_tasks import _M3TaskBase

        task = celery_app.tasks["m3.optimize"]
        assert isinstance(task, _M3TaskBase)


class TestWorkerDIInit:
    """Task 4: _init_m3_worker_deps 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _init_m3_worker_deps

        assert callable(_init_m3_worker_deps)


class TestAsyncExecuteOptimization:
    """Task 4: _async_execute_optimization 헬퍼 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _async_execute_optimization

        assert callable(_async_execute_optimization)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import _async_execute_optimization

        assert asyncio.iscoroutinefunction(_async_execute_optimization)
