"""M3-D2 인수 테스트 -- 조합별 AutoRAG 실행 + RAGAS 평가 파이프라인.

Story: M3-D2
목표:
    - run_optimization()이 _build_combination_requests()로 조합별 개별 AutoRAG를 실행하는지 검증
    - 개별 조합 실패 시 나머지 조합이 계속 실행되는지 검증 (graceful degradation)
    - 모든 Trial이 RAGAS 메트릭으로 필수 평가되는지 검증
    - objective_metric 지정 시 해당 메트릭 최고 Trial이 best인지 검증
    - objective_metric 미지정 시 전체 RAGAS 메트릭 평균으로 best 선정 검증
    - Celery task 시그니처가 objective_metric: str | None인지 검증
    - OptimizationStartRequest에서 objective_metrics 하위호환 필드가 제거되었는지 검증

RED 상태: 구현 전이므로 모든 테스트가 FAIL 해야 함.

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter (autospec=True)
    - 내부 모듈(M3Service, PipelineConfigBuilder, MetricRegistry)은 실제 객체 사용
"""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.optimization_result import OptimizationResult, TrialResult
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture()
def mock_autorag() -> MagicMock:
    """Mock AutoRAGAdapter (외부 CLI 래퍼 -- autospec=True, AI-P2)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture()
def mock_storage() -> MagicMock:
    """Mock StorageAdapter (외부 S3 서비스 -- autospec=True, AI-P2)."""
    mock = create_autospec(StorageAdapter, instance=True)
    mock.default_bucket = "tips-arf2"
    return mock


@pytest.fixture()
def real_m3_service(mock_autorag: MagicMock, mock_storage: MagicMock) -> M3Service:
    """외부 의존성만 Mock한 실제 M3Service."""
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


@pytest.fixture()
def two_module_retrieval_request() -> PipelineConfigRequest:
    """retrieval 노드에 bm25, vectordb 2개 모듈이 선택된 요청."""
    return PipelineConfigRequest(
        nodes=[
            NodeSelection(
                node_type="retrieval",
                modules=[
                    ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                    ModuleSelection(module_type="vectordb", parameters={"top_k": 10}),
                ],
            ),
        ],
        metrics=["faithfulness", "context_precision"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://tips-arf2/qa.parquet",
        corpus_data_path="s3://tips-arf2/corpus.parquet",
    )


@pytest.fixture()
def three_module_retrieval_request() -> PipelineConfigRequest:
    """retrieval 노드에 bm25, vectordb, hybrid_rrf 3개 모듈이 선택된 요청."""
    return PipelineConfigRequest(
        nodes=[
            NodeSelection(
                node_type="retrieval",
                modules=[
                    ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                    ModuleSelection(module_type="vectordb", parameters={"top_k": 10}),
                    ModuleSelection(module_type="hybrid_rrf", parameters={"top_k": 10, "rrf_k": 60}),
                ],
            ),
        ],
        metrics=["faithfulness", "context_precision"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://tips-arf2/qa.parquet",
        corpus_data_path="s3://tips-arf2/corpus.parquet",
    )


def _make_single_trial_result(trial_id: int, metrics: dict[str, float]) -> OptimizationResult:
    """단일 Trial을 가진 OptimizationResult를 생성한다."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config={"retrieval": {"module_type": "bm25", "top_k": 10}},
        improvement_rate=0.0,
        trials=[
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25", "top_k": 10}},
                metrics=metrics,
                duration_seconds=10.0,
                status="completed",
            ),
        ],
        weak_points=[],
        total_trials=1,
        best_trial_id=0,
    )


# ==============================================================================
# AC-1: 여러 모듈 선택 시 모듈 조합 수만큼 Trial 생성
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PerCombinationTrialCreation:
    """AC-1: retrieval 노드에 2개 모듈 선택 시 Trial 2개 생성, AutoRAG 2회 호출."""

    def test_two_modules_create_two_trials(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """retrieval에 bm25, vectordb 선택 시 Trial 2개가 생성된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            trial_id=0, metrics={"faithfulness": 0.8}
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=two_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert len(result.trials) == 2, f"Trial 수는 2개여야 하지만 {len(result.trials)}개 생성됨"

    def test_two_modules_call_autorag_twice(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """retrieval에 2개 모듈 선택 시 AutoRAG adapter.run_optimization()이 2회 호출된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            trial_id=0, metrics={"faithfulness": 0.8}
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        real_m3_service.run_optimization(
            config_request=two_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert mock_autorag.run_optimization.call_count == 2, (
            f"AutoRAG run_optimization()이 2회 호출되어야 하지만 "
            f"{mock_autorag.run_optimization.call_count}회 호출됨"
        )

    def test_three_modules_create_three_trials(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        three_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """retrieval에 3개 모듈 선택 시 Trial 3개가 생성된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            trial_id=0, metrics={"faithfulness": 0.8}
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=three_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert len(result.trials) == 3, f"Trial 수는 3개여야 하지만 {len(result.trials)}개 생성됨"


# ==============================================================================
# AC-2: 각 Trial이 개별 조합의 노드/모듈 정보를 정확히 반영
# ==============================================================================


@pytest.mark.acceptance
class TestAC2CombinationRequestsReflectedInTrials:
    """AC-2: 각 Trial의 config가 해당 조합의 노드/모듈 정보를 반영하고, trial_id가 0부터 순차 할당."""

    def test_trial_ids_sequential_from_zero(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """trial_id가 0, 1로 순차 할당된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            trial_id=0, metrics={"faithfulness": 0.8}
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=two_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        trial_ids = [trial.trial_id for trial in result.trials]
        assert trial_ids == [0, 1], f"trial_id가 [0, 1]이어야 하지만 {trial_ids}임"

    def test_each_trial_has_different_config(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """각 Trial의 config가 서로 다른 모듈 조합을 반영한다."""
        # 조합별로 다른 결과 반환
        result_bm25 = _make_single_trial_result(trial_id=0, metrics={"faithfulness": 0.8})
        result_bm25.trials[0].config = {"retrieval": {"module_type": "bm25", "top_k": 10}}

        result_vectordb = _make_single_trial_result(trial_id=0, metrics={"faithfulness": 0.7})
        result_vectordb.trials[0].config = {"retrieval": {"module_type": "vectordb", "top_k": 10}}

        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.side_effect = [result_bm25, result_vectordb]
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=two_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        configs = [trial.config for trial in result.trials]
        assert len(configs) == 2
        # 각 config가 서로 달라야 함
        assert configs[0] != configs[1], f"두 Trial의 config가 동일함: {configs[0]}"

    def test_create_optimization_yaml_called_per_combination(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """_build_combination_requests 기반으로 조합마다 create_optimization_yaml이 호출된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            trial_id=0, metrics={"faithfulness": 0.8}
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        real_m3_service.run_optimization(
            config_request=two_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert mock_autorag.create_optimization_yaml.call_count == 2, (
            f"create_optimization_yaml이 2회 호출되어야 하지만 "
            f"{mock_autorag.create_optimization_yaml.call_count}회 호출됨"
        )


# ==============================================================================
# AC-3: 개별 조합 실행 실패 시 나머지 조합 계속 실행 (graceful degradation)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3GracefulDegradation:
    """AC-3: 3개 조합 중 2번째 실패 시 1, 3번째 Trial은 정상 생성."""

    def test_partial_failure_continues_remaining(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        three_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """3개 조합 중 2번째가 실패해도 1, 3번째 Trial은 생성된다."""
        result_ok_1 = _make_single_trial_result(trial_id=0, metrics={"faithfulness": 0.8})
        result_ok_2 = _make_single_trial_result(trial_id=0, metrics={"faithfulness": 0.9})

        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.side_effect = [
            result_ok_1,
            OptimizationError(
                message="CLI 실행 실패",
                error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
            ),
            result_ok_2,
        ]
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=three_module_retrieval_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert len(result.trials) == 2, f"성공한 Trial 2개여야 하지만 {len(result.trials)}개 생성됨"

    def test_all_combinations_fail_raises_error(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        two_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """모든 조합이 실패하면 ALL_COMBINATIONS_FAILED 에러가 발생한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.side_effect = OptimizationError(
            message="CLI 실행 실패",
            error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
        )

        with pytest.raises(OptimizationError) as exc_info:
            real_m3_service.run_optimization(
                config_request=two_module_retrieval_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        assert (
            exc_info.value.error_code == "ALL_COMBINATIONS_FAILED"
        ), f"에러 코드가 ALL_COMBINATIONS_FAILED여야 하지만 {exc_info.value.error_code}임"

    def test_failed_combination_logged_as_warning(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        three_module_retrieval_request: PipelineConfigRequest,
    ) -> None:
        """실패한 조합은 warning 로그에 기록된다."""
        result_ok = _make_single_trial_result(trial_id=0, metrics={"faithfulness": 0.8})

        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.side_effect = [
            result_ok,
            OptimizationError(
                message="CLI 실행 실패",
                error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
            ),
            result_ok,
        ]
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        # structlog의 warning 호출을 직접 감시
        original_logger = real_m3_service._logger
        warning_calls: list[tuple] = []
        original_warning = original_logger.warning

        def capture_warning(*args: object, **kwargs: object) -> None:
            warning_calls.append((args, kwargs))
            return original_warning(*args, **kwargs)

        real_m3_service._logger.warning = capture_warning  # type: ignore[assignment]

        try:
            real_m3_service.run_optimization(
                config_request=three_module_retrieval_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )
        finally:
            real_m3_service._logger.warning = original_warning  # type: ignore[assignment]

        # warning 호출 중 combination_execution_failed 이벤트가 있어야 함
        assert any(
            args and args[0] == "combination_execution_failed" for args, kwargs in warning_calls
        ), f"실패한 조합에 대한 warning 로그가 없음. calls={warning_calls}"


# ==============================================================================
# AC-4: 모든 Trial이 RAGAS 메트릭으로 평가 (objective_metric 유무 무관)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4RagasEvaluationAlwaysRequired:
    """AC-4: Celery task에서 objective_metric이 None이든 문자열이든 RAGAS 평가가 항상 호출."""

    def test_reevaluate_called_when_objective_metric_is_none(self) -> None:
        """objective_metric=None일 때도 _reevaluate_trials_with_m2()가 호출된다.

        현재 코드에서는 objective_metrics가 빈 리스트이면 재평가를 건너뛰므로 FAIL한다.
        """
        from core.tasks.m3_tasks import _reevaluate_trials_with_m2

        # _reevaluate_trials_with_m2는 빈 리스트를 받으면 result를 그대로 반환하면 안 됨
        # (현재 코드에서는 라인 80-81의 가드로 인해 그대로 반환함)
        dummy_result = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={},
            improvement_rate=0.0,
            trials=[
                TrialResult(
                    trial_id=0,
                    config={"retrieval": {"module_type": "bm25"}},
                    metrics={"retrieval_f1": 0.5},
                    duration_seconds=10.0,
                    status="completed",
                    project_dir="/tmp/trial_0",
                    local_trial_id=0,
                ),
            ],
            weak_points=[],
            total_trials=1,
            best_trial_id=0,
        )

        # 빈 리스트(objective_metric=None에 대응)로 호출 시 가드에 걸리지 않아야 함
        # 현재는 `if not objective_metrics: return result` 가드가 있어 FAIL
        import asyncio

        # 빈 리스트 전달 시 result를 그대로 반환하면 테스트 실패
        # (구현 변경 후에는 config_json["metrics"]에서 가져온 RAGAS 메트릭으로 평가)
        result = asyncio.run(
            _reevaluate_trials_with_m2(
                deps={"session_factory": None},  # 실제 실행 안 함
                result=dummy_result,
                objective_metrics=[],
            )
        )
        # 현재 코드: 빈 리스트 → 그대로 반환 (가드 통과)
        # 변경 후: 빈 리스트여도 평가 수행하므로 에러 또는 다른 결과
        # 이 테스트는 "빈 리스트로 가드가 작동하지 않는다"를 검증
        # 현재 가드가 있으므로 result == dummy_result → FAIL 조건 설정
        assert result is not dummy_result, (
            "_reevaluate_trials_with_m2()가 빈 objective_metrics에서 " "result를 그대로 반환함 — 가드가 제거되어야 함"
        )

    def test_celery_task_always_calls_reevaluate(self) -> None:
        """Celery _async_execute_optimization에서 objective_metric 무관하게 재평가가 호출된다.

        현재 코드에서는 `if objective_metric_names:` 조건부이므로 FAIL.
        """
        from core.tasks import m3_tasks

        source = inspect.getsource(m3_tasks._async_execute_optimization)
        # 변경 후에는 재평가가 항상 호출되어야 함
        # 현재: `if objective_metric_names:` 조건부 → 이 패턴이 없어야 함
        assert "if objective_metric_names:" not in source, (
            "_async_execute_optimization에 'if objective_metric_names:' "
            "조건부가 여전히 존재 — 재평가가 항상 호출되어야 함"
        )


# ==============================================================================
# AC-5: objective_metric 지정 시 해당 메트릭 최고 점수 Trial이 best
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ObjectiveMetricBestSelection:
    """AC-5: objective_metric='faithfulness' 시 해당 메트릭 최고 Trial이 best."""

    def test_best_trial_by_objective_metric(self) -> None:
        """Trial A(faithfulness=0.8)보다 Trial B(faithfulness=0.9)가 best로 선정된다.

        Celery task의 _select_best_trial()에서 objective_metric 기준으로 선정.
        """
        from core.tasks.m3_tasks import _select_best_trial

        trials = [
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25"}},
                metrics={"faithfulness": 0.8, "context_precision": 0.9},
                duration_seconds=10.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb"}},
                metrics={"faithfulness": 0.9, "context_precision": 0.6},
                duration_seconds=10.0,
                status="completed",
            ),
        ]

        # objective_metric="faithfulness" → Trial B(id=1)가 best
        best = _select_best_trial(trials, ["faithfulness"])
        assert best is not None
        assert best.trial_id == 1, f"faithfulness 최고 Trial은 id=1이어야 하지만 {best.trial_id}이 선정됨"


# ==============================================================================
# AC-6: objective_metric 미지정 시 전체 RAGAS 메트릭 평균으로 best 선정
# ==============================================================================


@pytest.mark.acceptance
class TestAC6AverageMetricBestSelection:
    """AC-6: objective_metric=None 시 전체 RAGAS 메트릭 평균으로 best 선정."""

    def test_best_trial_by_average_all_metrics(self) -> None:
        """Trial A 평균(0.7), Trial B 평균(0.8) → Trial B가 best."""
        from core.tasks.m3_tasks import _select_best_trial

        trials = [
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25"}},
                metrics={"faithfulness": 0.8, "context_precision": 0.6},
                duration_seconds=10.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb"}},
                metrics={"faithfulness": 0.7, "context_precision": 0.9},
                duration_seconds=10.0,
                status="completed",
            ),
        ]

        # objective_metric=None → 전체 메트릭(faithfulness, context_precision) 평균으로 선정
        # Trial A: (0.8+0.6)/2 = 0.7
        # Trial B: (0.7+0.9)/2 = 0.8 → best
        best = _select_best_trial(trials, ["faithfulness", "context_precision"])
        assert best is not None
        assert best.trial_id == 1, f"전체 메트릭 평균 최고 Trial은 id=1이어야 하지만 {best.trial_id}이 선정됨"


# ==============================================================================
# AC-7: Celery task 시그니처가 objective_metric: str | None
# ==============================================================================


@pytest.mark.acceptance
class TestAC7CeleryTaskSignature:
    """AC-7: run_optimization task 시그니처에 objective_metric (단일) 파라미터 존재."""

    def test_task_has_objective_metric_singular_param(self) -> None:
        """Celery task run_optimization에 objective_metric: str | None 파라미터가 존재한다."""
        from core.tasks.m3_tasks import run_optimization

        # Celery task의 원래 함수 시그니처 확인
        sig = inspect.signature(run_optimization.run)
        param_names = list(sig.parameters.keys())
        assert "objective_metric" in param_names, (
            f"task 시그니처에 objective_metric 파라미터가 없음. " f"현재 파라미터: {param_names}"
        )

    def test_task_no_objective_metrics_plural_param(self) -> None:
        """Celery task run_optimization에 objective_metrics (복수형) 파라미터가 없다."""
        from core.tasks.m3_tasks import run_optimization

        sig = inspect.signature(run_optimization.run)
        param_names = list(sig.parameters.keys())
        assert "objective_metrics" not in param_names, (
            f"task 시그니처에 구 objective_metrics (복수형) 파라미터가 여전히 존재. " f"현재 파라미터: {param_names}"
        )

    def test_async_execute_has_objective_metric_singular(self) -> None:
        """_async_execute_optimization에도 objective_metric (단일) 파라미터가 존재한다."""
        from core.tasks.m3_tasks import _async_execute_optimization

        sig = inspect.signature(_async_execute_optimization)
        param_names = list(sig.parameters.keys())
        assert "objective_metric" in param_names, (
            f"_async_execute_optimization 시그니처에 objective_metric 파라미터가 없음. " f"현재 파라미터: {param_names}"
        )

    def test_async_execute_no_objective_metrics_plural(self) -> None:
        """_async_execute_optimization에 objective_metrics (복수형) 파라미터가 없다."""
        from core.tasks.m3_tasks import _async_execute_optimization

        sig = inspect.signature(_async_execute_optimization)
        param_names = list(sig.parameters.keys())
        assert "objective_metrics" not in param_names, (
            f"_async_execute_optimization에 구 objective_metrics (복수형)가 여전히 존재. "
            f"현재 파라미터: {param_names}"
        )


# ==============================================================================
# AC-8: OptimizationStartRequest에서 objective_metrics 완전 제거
# ==============================================================================


@pytest.mark.acceptance
class TestAC8SchemaObjectiveMetricsRemoved:
    """AC-8: OptimizationStartRequest에서 objective_metrics 하위호환 필드 완전 제거."""

    def test_no_objective_metrics_field(self) -> None:
        """OptimizationStartRequest.model_fields에 objective_metrics가 없다."""
        from modules.m3.schemas import OptimizationStartRequest

        assert (
            "objective_metrics" not in OptimizationStartRequest.model_fields
        ), "OptimizationStartRequest에 objective_metrics 필드가 여전히 존재 — 완전 제거되어야 함"

    def test_objective_metric_singular_exists(self) -> None:
        """OptimizationStartRequest에 objective_metric (단수형, str | None) 필드만 존재한다."""
        from modules.m3.schemas import OptimizationStartRequest

        assert (
            "objective_metric" in OptimizationStartRequest.model_fields
        ), "OptimizationStartRequest에 objective_metric 필드가 없음"

    def test_objective_metrics_key_ignored_on_creation(self) -> None:
        """objective_metrics 키로 인스턴스 생성 시 해당 필드가 무시된다.

        Pydantic v2에서 model_config에 extra='forbid'가 아니면 무시됨.
        필드가 없으므로 해당 값이 모델에 저장되지 않아야 함.
        """
        from modules.m3.schemas import OptimizationStartRequest

        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
            ],
            metrics=["faithfulness"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )

        # objective_metrics 키를 전달해도 모델에 저장되면 안 됨
        request = OptimizationStartRequest(
            config=config,
            experiment_id="exp-123",
            objective_metrics=["faithfulness"],  # type: ignore[call-arg]
        )
        assert (
            not hasattr(request, "objective_metrics") or "objective_metrics" not in request.model_fields
        ), "objective_metrics가 모델에 저장됨 — 필드가 완전 제거되어야 함"


# ==============================================================================
# H-2 방어: _reevaluate_trials_with_m2() 빈 메트릭 방어 로직
# ==============================================================================


@pytest.mark.acceptance
class TestH2EmptyMetricsDefense:
    """H-2: _reevaluate_trials_with_m2()가 빈 메트릭 리스트도 방어적으로 처리."""

    def test_reevaluate_does_not_early_return_on_empty_list(self) -> None:
        """빈 objective_metrics 리스트에서 조기 반환하지 않는다.

        현재 코드: `if not objective_metrics: return result` → FAIL.
        변경 후: 빈 리스트여도 평가를 수행하거나 적절한 에러를 반환.
        """
        from core.tasks.m3_tasks import _reevaluate_trials_with_m2

        source = inspect.getsource(_reevaluate_trials_with_m2)
        # 빈 리스트 가드가 없어야 함
        assert "if not objective_metrics:" not in source, (
            "_reevaluate_trials_with_m2에 'if not objective_metrics:' "
            "가드가 여전히 존재 — 빈 리스트에서도 평가를 수행해야 함"
        )
