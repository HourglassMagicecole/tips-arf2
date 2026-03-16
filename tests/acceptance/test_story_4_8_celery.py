"""Story 4.8 인수 테스트 -- AC-1, AC-4: Celery 태스크 Trial별 진행 보고 검증.

AC-1: Celery 태스크 Trial별 진행 상태 보고
    - update_state meta에 current_trial, total_trials, trial_metrics 포함
    - 기존 5단계 progress와 호환
AC-4: M3Service Trial별 콜백 지원
    - _async_setup_and_maybe_dispatch 헬퍼에서 trial_metrics 파싱

TDD Red Phase: _async_setup_and_maybe_dispatch의 trial_metrics 로직이 미구현이므로 실패.
Mock: AutoRAGAdapter(autospec=True), StorageAdapter(autospec=True), DB session factory.
AI-P2: 모든 Mock에 autospec=True 또는 spec= 사용.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.optimization_result import OptimizationResult, TrialResult

# ==============================================================================
# Helpers
# ==============================================================================


def _mock_async_session_factory():
    """async with session_factory() as session: 패턴을 지원하는 mock."""
    mock_session = AsyncMock()
    mock_cm = AsyncMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock(return_value=mock_cm)
    return factory


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=StorageAdapter for AI-P2)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def mock_session_factory():
    """Async session factory mock."""
    factory = AsyncMock()
    session = AsyncMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    return factory


@pytest.fixture
def sample_optimization_result():
    """3개 Trial이 포함된 OptimizationResult 샘플."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config={"node1": {"module": "bm25"}},
        improvement_rate=7.5,
        trials=[
            TrialResult(
                trial_id=1,
                config={"node1": {"module": "bm25"}},
                metrics={"faithfulness": 0.80, "context_precision": 0.70},
                duration_seconds=10.0,
                status="completed",
                project_dir="/tmp/trial_1",
                local_trial_id=0,
            ),
            TrialResult(
                trial_id=2,
                config={"node1": {"module": "hyde"}},
                metrics={"faithfulness": 0.85, "context_precision": 0.75},
                duration_seconds=12.0,
                status="completed",
                project_dir="/tmp/trial_2",
                local_trial_id=0,
            ),
            TrialResult(
                trial_id=3,
                config={"node1": {"module": "query_decompose"}},
                metrics={"faithfulness": 0.0, "context_precision": 0.0},
                duration_seconds=5.0,
                status="failed",
                project_dir="/tmp/trial_3",
                local_trial_id=0,
            ),
        ],
        weak_points=[],
        suggested_testcases=[],
        total_trials=3,
        best_trial_id=2,
    )


@pytest.fixture
def sample_config_json():
    """PipelineConfigRequest 직렬화용 config dict."""
    return {
        "nodes": [
            {
                "node_type": "query_expansion",
                "modules": [{"module_type": "query_decompose", "parameters": {}}],
            }
        ],
        "metrics": ["faithfulness"],
        "project_dir": "/data/project",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
    }


# ==============================================================================
# AC-1: update_state meta 구조 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1CeleryTrialProgressMeta:
    """AC-1: Celery 태스크 update_state에 trial_metrics가 포함되는지 검증."""

    def test_update_state_contains_trial_metrics_after_optimization(
        self, sample_optimization_result, sample_config_json
    ):
        """[P0] Given 최적화가 완료된 후
        When _async_setup_and_maybe_dispatch이 update_state를 호출하면
        Then meta에 trial_metrics 리스트가 포함된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        # update_state 호출 중 trial_metrics가 포함된 호출이 있는지 확인
        found_trial_metrics = False
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                found_trial_metrics = True
                break
        assert found_trial_metrics, "update_state 호출에 trial_metrics가 포함되어야 한다"

    def test_trial_metrics_structure_in_meta(self, sample_optimization_result, sample_config_json):
        """[P0] Given trial_metrics가 meta에 포함될 때
        Then 각 항목이 trial_id, metrics, status 키를 가진 dict이다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        # trial_metrics가 포함된 update_state 호출을 찾아서 구조 검증
        trial_metrics = None
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                trial_metrics = meta["trial_metrics"]
                break

        assert trial_metrics is not None, "trial_metrics를 찾을 수 없다"
        assert isinstance(trial_metrics, list)
        for entry in trial_metrics:
            assert "trial_id" in entry
            assert "metrics" in entry
            assert "status" in entry

    def test_meta_contains_current_trial_and_total_trials(self, sample_optimization_result, sample_config_json):
        """[P0] Given 최적화 완료 후 trial_metrics가 meta에 포함될 때
        Then meta에 current_trial과 total_trials도 포함된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        # trial_metrics가 포함된 호출에서 current_trial, total_trials 확인
        found = False
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                assert "current_trial" in meta, "meta에 current_trial이 포함되어야 한다"
                assert "total_trials" in meta, "meta에 total_trials이 포함되어야 한다"
                assert isinstance(meta["current_trial"], int)
                assert isinstance(meta["total_trials"], int)
                found = True
                break
        assert found

    def test_meta_step_is_optimizing(self, sample_optimization_result, sample_config_json):
        """[P0] Given trial_metrics가 포함된 update_state 호출에서
        Then step은 'optimizing'이어야 한다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                assert meta.get("step") == "optimizing"
                break

    def test_meta_contains_optimization_run_id(self, sample_optimization_result, sample_config_json):
        """[P0] Given trial_metrics가 포함된 update_state 호출에서
        Then optimization_run_id가 포함된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                assert "optimization_run_id" in meta
                assert meta["optimization_run_id"] == "opt-run-123"
                break

    def test_service_receives_run_scoped_project_dir(self, sample_optimization_result, sample_config_json):
        """[P0] Given optimization_run_id가 생성된 후
        Then service.run_optimization에는 run ID가 붙은 project_dir가 전달된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        config_request = mock_service.run_optimization.call_args.kwargs["config_request"]
        assert config_request.project_dir == "/data/project/opt-run-123"


# ==============================================================================
# AC-1: 기존 5단계 progress 호환성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ExistingProgressCompatibility:
    """AC-1: 기존 5단계 progress 보고와의 호환성."""

    def test_existing_five_steps_still_reported(self, sample_optimization_result, sample_config_json):
        """[P0] Given trial_metrics 로직이 추가된 후에도
        Then 기존 5단계 step이 여전히 보고된다 (initializing, deps_ready, running, optimizing, saving).
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        # 기존 5단계에서 최소 deps_ready, running, optimizing, saving은 존재해야 함
        reported_steps = []
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "step" in meta:
                reported_steps.append(meta["step"])

        assert "deps_ready" in reported_steps, "deps_ready 단계가 보고되어야 한다"
        assert "running" in reported_steps, "running 단계가 보고되어야 한다"
        assert "optimizing" in reported_steps, "optimizing 단계가 보고되어야 한다"
        assert "saving" in reported_steps, "saving 단계가 보고되어야 한다"

    def test_existing_completed_total_keys_preserved(self, sample_optimization_result, sample_config_json):
        """[P0] Given 기존 meta에 completed/total 키가 있었을 때
        Then 비-trial 관련 step에서도 completed/total이 여전히 존재한다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        # saving 단계에서 completed/total이 여전히 존재하는지 확인
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and meta.get("step") == "saving":
                assert "completed" in meta, "saving 단계에서 completed 키가 유지되어야 한다"
                assert "total" in meta, "saving 단계에서 total 키가 유지되어야 한다"
                break


# ==============================================================================
# AC-4: trial_metrics 파싱 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4TrialMetricsParsing:
    """AC-4: _async_setup_and_maybe_dispatch에서 OptimizationResult.trials를 파싱하여 trial_metrics 구성."""

    def test_trial_metrics_count_matches_trials(self, sample_optimization_result, sample_config_json):
        """[P0] Given OptimizationResult에 3개 Trial이 있을 때
        Then trial_metrics에도 3개 항목이 포함된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        trial_metrics = None
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                trial_metrics = meta["trial_metrics"]
                break

        assert trial_metrics is not None
        assert len(trial_metrics) == 3

    def test_trial_metrics_preserves_trial_ids(self, sample_optimization_result, sample_config_json):
        """[P0] Given OptimizationResult.trials에 trial_id 1,2,3이 있을 때
        Then trial_metrics의 trial_id도 1,2,3이다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        trial_metrics = None
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                trial_metrics = meta["trial_metrics"]
                break

        assert trial_metrics is not None
        trial_ids = [t["trial_id"] for t in trial_metrics]
        assert trial_ids == [1, 2, 3]

    def test_trial_metrics_preserves_status(self, sample_optimization_result, sample_config_json):
        """[P0] Given OptimizationResult.trials에 completed와 failed Trial이 있을 때
        Then trial_metrics에서도 각 Trial의 status가 보존된다.
        """
        from core.tasks.m3_tasks import _async_setup_and_maybe_dispatch

        mock_task = MagicMock()
        mock_task.update_state = MagicMock()

        with (
            patch("core.tasks.m3_tasks.init_m3_worker_deps") as mock_deps,
            patch("core.tasks.m3_tasks.create_optimization_run", new_callable=AsyncMock) as mock_create,
            patch("core.tasks.m3_tasks.update_optimization_run", new_callable=AsyncMock),
            patch("core.tasks.m3_tasks._reevaluate_trials_with_m2", new_callable=AsyncMock) as mock_reeval,
            patch(
                "core.tasks.m3_tasks.get_evaluation_run_aggregate_metrics", new_callable=AsyncMock, return_value=None
            ),
        ):
            mock_service = MagicMock()
            mock_service.build_combination_requests.return_value = [MagicMock()]
            mock_service.run_optimization.return_value = sample_optimization_result
            mock_reeval.return_value = sample_optimization_result
            mock_storage = MagicMock(spec=StorageAdapter)
            mock_storage.default_bucket = "tips-arf2"
            mock_deps.return_value = {
                "session_factory": _mock_async_session_factory(),
                "service": mock_service,
                "storage_adapter": mock_storage,
                "cost_tracker": MagicMock(),
                "autorag_adapter": MagicMock(spec=AutoRAGAdapter),
                "m2_evaluator_factory": MagicMock(),
            }
            mock_create.return_value = "opt-run-123"

            asyncio.run(
                _async_setup_and_maybe_dispatch(
                    mock_task,
                    sample_config_json,
                    "eval-run-1",
                    "exp-1",
                )
            )

        trial_metrics = None
        for c in mock_task.update_state.call_args_list:
            meta = c.kwargs.get("meta") or (c.args[1] if len(c.args) > 1 else {})
            if isinstance(meta, dict) and "trial_metrics" in meta:
                trial_metrics = meta["trial_metrics"]
                break

        assert trial_metrics is not None
        statuses = [t["status"] for t in trial_metrics]
        assert "completed" in statuses
        assert "failed" in statuses
