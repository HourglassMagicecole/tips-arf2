"""M3 Celery 작업 단위 테스트.

Task 3: DB CRUD 헬퍼 함수 (create_optimization_run, update_optimization_run) 검증.
Task 4: run_optimization Celery task 등록/설정/실행/on_failure 검증.
Task 병렬: run_combination, finalize_optimization 등록/설정 검증.

Mock: AutoRAGAdapter, StorageAdapter, DB 세션 (외부 서비스 -- autospec=True, AI-P2)
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.schemas.evaluation_result import MetricScores
from core.schemas.optimization_result import OptimizationResult, TrialEvaluationBatch, TrialResult
from core.schemas.test_case import TestCase, TestCaseExpectedOutput, TestCaseInput
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service

# ==============================================================================
# Task 3: DB CRUD 독립 함수 검증
# ==============================================================================


class TestCreateOptimizationRun:
    """Task 3: create_optimization_run 독립 async 함수 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import create_optimization_run

        assert callable(create_optimization_run)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import create_optimization_run

        assert asyncio.iscoroutinefunction(create_optimization_run)


class TestUpdateOptimizationRun:
    """Task 3: update_optimization_run 독립 async 함수 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import update_optimization_run

        assert callable(update_optimization_run)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import update_optimization_run

        assert asyncio.iscoroutinefunction(update_optimization_run)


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
    """Task 4: init_m3_worker_deps 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.worker_deps import init_m3_worker_deps

        assert callable(init_m3_worker_deps)


class TestAsyncExecuteOptimization:
    """Task 4: _async_setup_and_maybe_dispatch 헬퍼 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        assert callable(_async_setup_and_maybe_dispatch)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        assert asyncio.iscoroutinefunction(_async_setup_and_maybe_dispatch)


class TestRunScopedConfig:
    """최적화 실행별 project_dir 분리 검증."""

    def test_build_run_scoped_config_json_appends_optimization_run_id(self) -> None:
        from core.tasks.m3_tasks import _build_run_scoped_config_json

        config_json = {
            "project_dir": "autorag/test-suite",
            "qa_data_path": "qa.json",
            "corpus_data_path": "corpus.txt",
        }

        result = _build_run_scoped_config_json(config_json, "opt-run-123")

        assert result["project_dir"] == "autorag/test-suite/opt-run-123"
        assert result["qa_data_path"] == "qa.json"
        assert result["corpus_data_path"] == "corpus.txt"
        assert config_json["project_dir"] == "autorag/test-suite"


class TestReevaluateTrialsWithM2:
    """M2 재평가 helper 검증."""

    @pytest.mark.asyncio
    async def test_updates_trial_metrics_and_best_trial_using_objective_metrics(self) -> None:
        from core.tasks.m3_tasks import _reevaluate_trials_with_m2

        test_case = TestCase(
            input=TestCaseInput(query="질문", context=["원본 문맥"]),
            expected_output=TestCaseExpectedOutput(response="정답", retrieval_gt=["doc-1"]),
        )
        batch = TrialEvaluationBatch(
            test_cases=[test_case],
            actual_outputs=["실제 응답"],
            retrieved_contexts=[["재검색 문맥"]],
        )
        initial_result = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={"retrieval": {"module_type": "bm25"}},
            improvement_rate=0.0,
            trials=[
                TrialResult(
                    trial_id=0,
                    config={"retrieval": {"module_type": "bm25"}},
                    metrics={"retrieval_f1": 0.9},
                    duration_seconds=1.0,
                    status="completed",
                    project_dir="/tmp/trial_0",
                    local_trial_id=0,
                ),
                TrialResult(
                    trial_id=1,
                    config={"retrieval": {"module_type": "vectordb"}},
                    metrics={"retrieval_f1": 0.8},
                    duration_seconds=1.0,
                    status="completed",
                    project_dir="/tmp/trial_1",
                    local_trial_id=0,
                ),
            ],
            candidate_comparisons=[],
            weak_points=[],
            total_trials=2,
            best_trial_id=0,
        )

        mock_session = AsyncMock()
        mock_session_manager = MagicMock()
        mock_session_manager.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_manager.__aexit__ = AsyncMock(return_value=None)
        session_factory = MagicMock(return_value=mock_session_manager)

        deps = {
            "session_factory": session_factory,
            "storage_adapter": MagicMock(),
            "ragas_adapter": MagicMock(),
            "cost_tracker": MagicMock(),
            "autorag_adapter": MagicMock(),
            "service": M3Service(
                autorag_adapter=MagicMock(),
                storage_adapter=MagicMock(),
                analyzer=M3Analyzer(threshold=0.7),
            ),
        }
        deps["autorag_adapter"].extract_trial_evaluation_batch.return_value = batch

        evaluation_results = [
            MagicMock(metric_scores=MetricScores(answer_relevancy=0.6)),
            MagicMock(metric_scores=MetricScores(answer_relevancy=0.9)),
        ]
        mock_evaluator = MagicMock()
        mock_evaluator.run_evaluation_with_outputs = AsyncMock(side_effect=evaluation_results)
        deps["m2_evaluator_factory"] = MagicMock(return_value=mock_evaluator)

        result = await _reevaluate_trials_with_m2(
            deps=deps,
            result=initial_result,
            objective_metrics=["answer_relevancy"],
        )

        assert result.best_trial_id == 1
        assert result.best_config == {"retrieval": {"module_type": "vectordb"}}
        assert result.trials[0].metrics == {"answer_relevancy": 0.6}
        assert result.trials[1].metrics == {"answer_relevancy": 0.9}
        assert result.candidate_comparisons == []
        assert result.weak_points == []
        assert result.suggested_testcases == []

    @pytest.mark.asyncio
    async def test_rebuilds_feedback_from_best_trial_metrics(self) -> None:
        from core.tasks.m3_tasks import _reevaluate_trials_with_m2

        test_case = TestCase(
            input=TestCaseInput(query="질문", context=["원본 문맥"]),
            expected_output=TestCaseExpectedOutput(response="정답", retrieval_gt=["doc-1"]),
        )
        batch = TrialEvaluationBatch(
            test_cases=[test_case],
            actual_outputs=["실제 응답"],
            retrieved_contexts=[["재검색 문맥"]],
        )
        initial_result = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={"generator": {"module_type": "openaillm"}},
            improvement_rate=0.0,
            trials=[
                TrialResult(
                    trial_id=0,
                    config={"generator": {"module_type": "openaillm"}},
                    metrics={"answer_relevancy": 0.4},
                    duration_seconds=1.0,
                    status="completed",
                    project_dir="/tmp/trial_0",
                    local_trial_id=0,
                ),
            ],
            candidate_comparisons=[],
            weak_points=[],
            suggested_testcases=[],
            total_trials=1,
            best_trial_id=0,
        )

        mock_session = AsyncMock()
        mock_session_manager = MagicMock()
        mock_session_manager.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session_manager.__aexit__ = AsyncMock(return_value=None)
        session_factory = MagicMock(return_value=mock_session_manager)

        deps = {
            "session_factory": session_factory,
            "storage_adapter": MagicMock(),
            "ragas_adapter": MagicMock(),
            "cost_tracker": MagicMock(),
            "autorag_adapter": MagicMock(),
            "service": M3Service(
                autorag_adapter=MagicMock(),
                storage_adapter=MagicMock(),
                analyzer=M3Analyzer(threshold=0.7),
            ),
        }
        deps["autorag_adapter"].extract_trial_evaluation_batch.return_value = batch

        evaluation_result = MagicMock(metric_scores=MetricScores(answer_relevancy=0.4))
        mock_evaluator = MagicMock()
        mock_evaluator.run_evaluation_with_outputs = AsyncMock(return_value=evaluation_result)
        deps["m2_evaluator_factory"] = MagicMock(return_value=mock_evaluator)

        result = await _reevaluate_trials_with_m2(
            deps=deps,
            result=initial_result,
            objective_metrics=["answer_relevancy"],
        )

        assert len(result.weak_points) == 1
        assert result.weak_points[0].metric_name == "answer_relevancy"
        assert result.weak_points[0].area == "generation"
        assert len(result.suggested_testcases) == 1
        assert result.suggested_testcases[0].focus_area == "generation"


# ==============================================================================
# 병렬 실행: run_combination 태스크 등록/설정 검증
# ==============================================================================


class TestRunCombinationRegistration:
    """run_combination Celery task 등록 검증."""

    def test_task_registered(self) -> None:
        """'m3.run_combination' 작업이 celery_app.tasks에 등록되어 있다."""
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        assert "m3.run_combination" in celery_app.tasks

    def test_task_importable(self) -> None:
        from core.tasks.m3_tasks import run_combination

        assert run_combination is not None

    def test_task_name(self) -> None:
        from core.tasks.m3_tasks import run_combination

        assert run_combination.name == "m3.run_combination"

    def test_queue_routing(self) -> None:
        """m3.* 패턴으로 optimization 큐에 라우팅된다."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m3.*"]["queue"] == "optimization"

    def test_autoretry_for_connection_error(self) -> None:
        from core.tasks.m3_tasks import run_combination

        assert ConnectionError in run_combination.autoretry_for

    def test_autoretry_for_timeout_error(self) -> None:
        from core.tasks.m3_tasks import run_combination

        assert TimeoutError in run_combination.autoretry_for

    def test_max_retries_is_3(self) -> None:
        from core.tasks.m3_tasks import run_combination

        assert run_combination.max_retries == 3

    def test_bind_is_true(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m3.run_combination"]
        assert hasattr(task, "_orig_run")

    def test_time_limit_annotation(self) -> None:
        from core.tasks.celery_app import celery_app

        annotations = celery_app.conf.task_annotations
        assert "m3.run_combination" in annotations
        assert annotations["m3.run_combination"]["time_limit"] == 43200
        assert annotations["m3.run_combination"]["soft_time_limit"] == 36000


# ==============================================================================
# 병렬 실행: finalize_optimization 태스크 등록/설정 검증
# ==============================================================================


class TestFinalizeOptimizationRegistration:
    """finalize_optimization Celery task 등록 검증."""

    def test_task_registered(self) -> None:
        """'m3.finalize_optimization' 작업이 celery_app.tasks에 등록되어 있다."""
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        assert "m3.finalize_optimization" in celery_app.tasks

    def test_task_importable(self) -> None:
        from core.tasks.m3_tasks import finalize_optimization

        assert finalize_optimization is not None

    def test_task_name(self) -> None:
        from core.tasks.m3_tasks import finalize_optimization

        assert finalize_optimization.name == "m3.finalize_optimization"

    def test_uses_m3_task_base(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app
        from core.tasks.m3_tasks import _M3TaskBase

        task = celery_app.tasks["m3.finalize_optimization"]
        assert isinstance(task, _M3TaskBase)

    def test_autoretry_for_connection_error(self) -> None:
        from core.tasks.m3_tasks import finalize_optimization

        assert ConnectionError in finalize_optimization.autoretry_for

    def test_max_retries_is_3(self) -> None:
        from core.tasks.m3_tasks import finalize_optimization

        assert finalize_optimization.max_retries == 3

    def test_time_limit_annotation(self) -> None:
        from core.tasks.celery_app import celery_app

        annotations = celery_app.conf.task_annotations
        assert "m3.finalize_optimization" in annotations
        assert annotations["m3.finalize_optimization"]["time_limit"] == 86400

    def test_bind_is_true(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        task = celery_app.tasks["m3.finalize_optimization"]
        assert hasattr(task, "_orig_run")


class TestAsyncFinalizeOptimization:
    """_async_finalize_optimization 헬퍼 검증."""

    def test_exists_and_callable(self) -> None:
        from core.tasks.m3_tasks import _async_finalize_optimization

        assert callable(_async_finalize_optimization)

    def test_is_async(self) -> None:
        from core.tasks.m3_tasks import _async_finalize_optimization

        assert asyncio.iscoroutinefunction(_async_finalize_optimization)
