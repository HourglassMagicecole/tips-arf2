"""M3Service 단위 테스트.

Task 5: M3Service.analyze_targets 검증 + DI 배선 검증.
Task 2 (Story 4.3): M3Service.run_optimization 검증.

Mock: AutoRAGAdapter, StorageAdapter (외부 서비스 -- autospec=True).
Internal: M3Analyzer, M3Service, EvaluationResult -- 실제 객체.
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter, OptimizationYAMLConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import (
    OptimizationResult,
    SuggestedTestCase,
    TrialResult,
    WeakPoint,
)
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.service import M3Service


@pytest.fixture
def mock_autorag() -> MagicMock:
    """Mock AutoRAGAdapter (autospec)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def mock_storage() -> MagicMock:
    """Mock StorageAdapter (autospec)."""
    return create_autospec(StorageAdapter, instance=True)


@pytest.fixture
def real_analyzer() -> M3Analyzer:
    """실제 M3Analyzer (내부 모듈 -- 실제 객체 사용)."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def service(
    mock_autorag: MagicMock,
    mock_storage: MagicMock,
    real_analyzer: M3Analyzer,
) -> M3Service:
    """M3Service with DI."""
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=real_analyzer,
    )


@pytest.fixture
def low_retrieval_result() -> EvaluationResult:
    """EvaluationResult with low retrieval metrics."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Some response",
        metrics=MetricScores(
            context_precision=0.4,
            context_recall=0.3,
            answer_relevancy=0.85,
            faithfulness=0.90,
        ),
        pass_status=False,
        latency_ms=150.0,
    )


class TestAnalyzeTargets:
    """Task 5: M3Service.analyze_targets 검증."""

    def test_delegates_to_analyzer(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """M3Analyzer.identify_optimization_targets에 위임한다."""
        result = service.analyze_targets([low_retrieval_result])
        assert isinstance(result, tuple)
        assert len(result) == 2
        weak_points, suggestions = result
        assert isinstance(weak_points, list)
        assert isinstance(suggestions, list)
        assert len(weak_points) > 0

    def test_returns_correct_types(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """(list[WeakPoint], list[SuggestedTestCase]) 타입 반환."""
        weak_points, suggestions = service.analyze_targets([low_retrieval_result])
        assert all(isinstance(wp, WeakPoint) for wp in weak_points)
        assert all(isinstance(s, SuggestedTestCase) for s in suggestions)

    def test_passes_threshold(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """threshold 파라미터를 전달한다."""
        weak_low, _ = service.analyze_targets([low_retrieval_result], threshold=0.3)
        weak_high, _ = service.analyze_targets([low_retrieval_result], threshold=0.9)
        assert len(weak_high) >= len(weak_low)


class TestM3ServiceDI:
    """Task 5: M3Service DI 배선 검증."""

    def test_requires_all_dependencies(
        self,
        mock_autorag: MagicMock,
        mock_storage: MagicMock,
        real_analyzer: M3Analyzer,
    ) -> None:
        """모든 의존성 주입 시 생성 성공."""
        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )
        assert service is not None

    def test_without_dependencies_fails(self) -> None:
        """DI 없이 생성 실패."""
        with pytest.raises(TypeError):
            M3Service()  # type: ignore[call-arg]

    def test_no_session_factory_parameter(self) -> None:
        """M3Service.__init__에 session_factory 파라미터가 없다."""
        import inspect

        sig = inspect.signature(M3Service.__init__)
        assert "session_factory" not in sig.parameters

    def test_no_session_factory_attribute(
        self,
        mock_autorag: MagicMock,
        mock_storage: MagicMock,
        real_analyzer: M3Analyzer,
    ) -> None:
        """M3Service 인스턴스에 _session_factory 속성이 없다."""
        svc = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )
        assert not hasattr(svc, "_session_factory")


# ==============================================================================
# Task 2 (Story 4.3): M3Service.run_optimization 검증
# ==============================================================================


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
                metrics={"retrieval_f1": 0.85, "faithfulness": 0.9},
                duration_seconds=120.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb", "top_k": 5}},
                metrics={"retrieval_f1": 0.75, "faithfulness": 0.8},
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
def sample_config_request() -> PipelineConfigRequest:
    """테스트용 PipelineConfigRequest."""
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


class TestRunOptimization:
    """Task 2: M3Service.run_optimization 검증."""

    def test_returns_optimization_result(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """OptimizationResult를 반환한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = sample_optimization_result
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = service.run_optimization(
            config_request=sample_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        assert isinstance(result, OptimizationResult)

    def test_calls_create_optimization_yaml(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """AutoRAGAdapter.create_optimization_yaml()을 호출한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = sample_optimization_result
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        service.run_optimization(
            config_request=sample_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag.create_optimization_yaml.assert_called_once()

    def test_calls_run_optimization_on_adapter(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """AutoRAGAdapter.run_optimization()을 호출한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = sample_optimization_result
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        service.run_optimization(
            config_request=sample_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag.run_optimization.assert_called_once()

    def test_calls_extract_best_config(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """AutoRAGAdapter.extract_best_config()을 호출한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = sample_optimization_result
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        service.run_optimization(
            config_request=sample_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )
        mock_autorag.extract_best_config.assert_called_once()

    def test_yaml_config_has_metrics(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_optimization_result: OptimizationResult,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """YAML config의 strategy.metrics에 지표가 반영된다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = sample_optimization_result
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        service.run_optimization(
            config_request=sample_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        call_args = mock_autorag.create_optimization_yaml.call_args
        yaml_config = call_args[0][0] if call_args[0] else call_args[1].get("config")
        assert isinstance(yaml_config, OptimizationYAMLConfig)
        for nl in yaml_config.node_lines:
            for node in nl.nodes:
                assert len(node.strategy.metrics) > 0

    def test_adapter_failure_raises_optimization_error(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """AutoRAGAdapter 실패 시 OptimizationError가 발생한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.side_effect = OptimizationError(
            message="CLI fail",
            error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
        )

        with pytest.raises(OptimizationError):
            service.run_optimization(
                config_request=sample_config_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

    def test_build_failure_raises_optimization_error(
        self,
        mock_autorag: MagicMock,
        mock_storage: MagicMock,
        real_analyzer: M3Analyzer,
    ) -> None:
        """PipelineConfigBuilder 빌드 실패 시 OptimizationError가 발생한다."""
        svc = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )
        bad_request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="nonexistent_node",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(OptimizationError):
            svc.run_optimization(
                config_request=bad_request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

    def test_is_sync_method(self) -> None:
        """run_optimization()은 동기 메서드이다."""
        import asyncio

        assert not asyncio.iscoroutinefunction(M3Service.run_optimization)
