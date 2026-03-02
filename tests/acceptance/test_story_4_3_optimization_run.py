"""Story 4.3 인수 테스트 -- AC-1: 최적화 실행 (run_optimization, Grid Search, Greedy).

RED 상태: 구현 전 실패해야 함.
M3Service.run_optimization() 메서드가 아직 없으므로 실패한다.

Tests verify:
  - M3Service.run_optimization() 메서드 존재
  - PipelineConfigRequest → OptimizationResult 반환 정상 플로우
  - PipelineConfigBuilder.build() 호출 검증
  - AutoRAGAdapter.create_optimization_yaml() 호출 검증
  - AutoRAGAdapter.run_optimization() CLI 실행 검증
  - AutoRAGAdapter.extract_best_config() 호출 검증
  - OptimizationResult에 trials, best_trial, metrics 포함 검증
  - Grid Search 전략: strategy.metrics 반영 검증
  - Greedy 전략 (노드별 최적 선택) 검증
  - 에러 핸들링: AutoRAGAdapter 실패 → OptimizationError 변환
  - DB 접근 없음 검증 (run_optimization은 순수 로직)
  - 시간 측정 분리 검증

Mock: AutoRAGAdapter, StorageAdapter (외부 서비스 -- autospec=True, AI-P2)
Internal: M3Service, PipelineConfigBuilder, 스키마 -- 실제 객체
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter, OptimizationYAMLConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.optimization_result import (
    OptimizationResult,
    TrialResult,
    WeakPoint,
)
from modules.m3.analyzer import M3Analyzer

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_autorag_adapter() -> MagicMock:
    """Mock AutoRAGAdapter (외부 CLI 래퍼 -- create_autospec)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """Mock StorageAdapter (외부 S3 서비스 -- create_autospec)."""
    return create_autospec(StorageAdapter, instance=True)


@pytest.fixture
def mock_analyzer() -> MagicMock:
    """Mock M3Analyzer."""
    return create_autospec(M3Analyzer, instance=True)


@pytest.fixture
def sample_optimization_result() -> OptimizationResult:
    """테스트용 OptimizationResult."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config={"retrieval": {"module_type": "bm25", "top_k": 10}},
        improvement_rate=15.5,
        trials=[
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25", "top_k": 10}},
                metrics={"retrieval_f1": 0.85, "bleu": 0.9},
                duration_seconds=120.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb", "top_k": 5}},
                metrics={"retrieval_f1": 0.75, "bleu": 0.8},
                duration_seconds=90.0,
                status="completed",
            ),
        ],
        weak_points=[
            WeakPoint(
                area="retrieval",
                metric_name="context_recall",
                current_score=0.6,
                target_score=0.7,
                description="retrieval context_recall 점수 미달",
            ),
        ],
        total_trials=2,
        best_trial_id=0,
    )


@pytest.fixture
def sample_pipeline_config_request():
    """테스트용 PipelineConfigRequest."""
    from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

    return PipelineConfigRequest(
        nodes=[
            NodeSelection(
                node_type="retrieval",
                modules=[
                    ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                    ModuleSelection(module_type="vectordb", parameters={"top_k": 5}),
                ],
            ),
        ],
        metrics=["retrieval_f1", "bleu"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://tips-arf2/qa.parquet",
        corpus_data_path="s3://tips-arf2/corpus.parquet",
    )


# ==============================================================================
# AC-1: M3Service.run_optimization 메서드 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ServiceRunOptimizationExists:
    """AC-1: M3Service.run_optimization() 메서드 존재 검증."""

    def test_run_optimization_method_exists(self) -> None:
        """M3Service에 run_optimization 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "run_optimization")
        assert callable(M3Service.run_optimization)

    def test_run_optimization_is_sync(self) -> None:
        """run_optimization()은 동기(def) 메서드이다 (async가 아님)."""
        import asyncio

        from modules.m3.service import M3Service

        assert not asyncio.iscoroutinefunction(M3Service.run_optimization)


# ==============================================================================
# AC-1: run_optimization 정상 플로우
# ==============================================================================


@pytest.mark.acceptance
class TestM3ServiceRunOptimizationFlow:
    """AC-1: run_optimization() 정상 실행 플로우 검증."""

    def test_run_optimization_returns_optimization_result(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """run_optimization()은 OptimizationResult를 반환한다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        assert isinstance(result, OptimizationResult)

    def test_run_optimization_calls_create_optimization_yaml(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """run_optimization()은 AutoRAGAdapter.create_optimization_yaml()을 호출한다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag_adapter.create_optimization_yaml.assert_called_once()

    def test_run_optimization_calls_run_optimization_on_adapter(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """run_optimization()은 AutoRAGAdapter.run_optimization()을 호출한다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag_adapter.run_optimization.assert_called_once()

    def test_run_optimization_calls_extract_best_config(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """run_optimization()은 AutoRAGAdapter.extract_best_config()을 호출한다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag_adapter.extract_best_config.assert_called_once()

    def test_run_optimization_result_has_trials(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """반환된 OptimizationResult에 trials가 포함된다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        assert len(result.trials) > 0
        assert result.total_trials == 2
        assert result.best_trial_id == 0

    def test_run_optimization_result_has_best_config(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """반환된 OptimizationResult에 best_config가 포함된다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        assert isinstance(result.best_config, dict)
        assert len(result.best_config) > 0


# ==============================================================================
# AC-1: Grid Search + Greedy 전략 검증
# ==============================================================================


@pytest.mark.acceptance
class TestGridSearchGreedyStrategy:
    """AC-1: Grid Search 및 Greedy 전략 검증."""

    def test_grid_search_metrics_reflected_in_yaml(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """PipelineConfigRequest의 metrics가 YAML 설정에 반영된다 (strategy.metrics)."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        # create_optimization_yaml에 전달된 config의 strategy.metrics에 지표가 포함되어야 함
        call_args = mock_autorag_adapter.create_optimization_yaml.call_args
        yaml_config = call_args[0][0] if call_args[0] else call_args[1].get("config")
        assert isinstance(yaml_config, OptimizationYAMLConfig)
        # 노드 라인의 노드 전략에 지표가 반영되었는지 확인
        for node_line in yaml_config.node_lines:
            for node in node_line.nodes:
                assert len(node.strategy.metrics) > 0

    def test_greedy_strategy_sequential_trials(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_pipeline_config_request,
    ) -> None:
        """AutoRAG의 Greedy 전략은 노드별 최적 선택 후 다음 노드로 진행한다.

        각 Trial의 config에 노드별 모듈 선택이 포함되어야 한다.
        """
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.return_value = sample_optimization_result
        mock_autorag_adapter.extract_best_config.return_value = (
            "optimization/best_configs/best.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.run_optimization(
            config_request=sample_pipeline_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        # 각 Trial에 config(노드별 모듈 선택)와 metrics(지표 점수)가 포함
        for trial in result.trials:
            assert isinstance(trial.config, dict)
            assert isinstance(trial.metrics, dict)
            assert len(trial.metrics) > 0


# ==============================================================================
# AC-1: 에러 핸들링
# ==============================================================================


@pytest.mark.acceptance
class TestRunOptimizationErrorHandling:
    """AC-1: 에러 핸들링 검증."""

    def test_adapter_run_optimization_failure_raises_optimization_error(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
        sample_pipeline_config_request,
    ) -> None:
        """AutoRAGAdapter.run_optimization() 실패 시 OptimizationError가 발생한다."""
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )
        mock_autorag_adapter.run_optimization.side_effect = OptimizationError(
            message="CLI 실행 실패",
            error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        with pytest.raises(OptimizationError):
            service.run_optimization(
                config_request=sample_pipeline_config_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

    def test_pipeline_config_build_failure_raises_optimization_error(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """PipelineConfigBuilder 빌드 실패 시 OptimizationError가 발생한다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        # 존재하지 않는 노드 타입으로 빌드 실패 유발
        bad_request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="nonexistent_node",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(OptimizationError):
            service.run_optimization(
                config_request=bad_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )


# ==============================================================================
# AC-1: DB 접근 없음 검증
# ==============================================================================


@pytest.mark.acceptance
class TestRunOptimizationNoDB:
    """AC-1: run_optimization()은 DB 접근을 하지 않는다."""

    def test_run_optimization_no_session_factory_parameter(self) -> None:
        """M3Service.__init__에 session_factory 파라미터가 없다."""
        import inspect

        from modules.m3.service import M3Service

        init_sig = inspect.signature(M3Service.__init__)
        param_names = list(init_sig.parameters.keys())
        assert "session_factory" not in param_names

    def test_m3_service_has_no_session_factory_attribute(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """M3Service 인스턴스에 _session_factory 속성이 없다."""
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        assert not hasattr(service, "_session_factory")
