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
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest, TransferFeedbackRequest
from modules.m3.service import M3Service


def _make_combo_result(
    *,
    module_config: dict,
    metrics: dict[str, float],
    total_trials: int = 1,
    best_trial_id: int = 0,
) -> OptimizationResult:
    """AutoRAG 탐색 결과 OptimizationResult 생성 헬퍼."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config=module_config,
        improvement_rate=0.0,
        trials=[
            TrialResult(
                trial_id=best_trial_id,
                config=module_config,
                metrics=metrics,
                duration_seconds=12.5,
                status="completed",
            )
        ],
        weak_points=[],
        total_trials=total_trials,
        best_trial_id=best_trial_id,
    )


def _make_multi_trial_result(
    *,
    trials: list[TrialResult],
    best_trial_id: int,
    best_config: dict,
    total_trials: int | None = None,
) -> OptimizationResult:
    """복수 Trial을 포함한 AutoRAG 탐색 결과 헬퍼."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config=best_config,
        improvement_rate=0.0,
        trials=trials,
        weak_points=[],
        total_trials=total_trials if total_trials is not None else len(trials),
        best_trial_id=best_trial_id,
    )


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
                ],
            ),
        ],
        metrics=["retrieval_f1", "bleu"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://tips-arf2/qa.parquet",
        corpus_data_path="s3://tips-arf2/corpus.parquet",
    )


@pytest.fixture
def sample_global_config_request() -> PipelineConfigRequest:
    """다중 후보 탐색 요청용 PipelineConfigRequest."""
    return PipelineConfigRequest(
        nodes=[
            NodeSelection(
                node_type="retrieval",
                modules=[
                    ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                    ModuleSelection(module_type="vectordb", parameters={"top_k": 5}),
                    ModuleSelection(module_type="hybrid_rrf", parameters={"top_k": 10, "rrf_k": 60}),
                ],
            ),
            NodeSelection(
                node_type="passage_reranker",
                modules=[
                    ModuleSelection(module_type="pass_reranker", parameters={}),
                    ModuleSelection(module_type="koreranker", parameters={}),
                ],
            ),
            NodeSelection(
                node_type="generator",
                modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
            ),
            NodeSelection(
                node_type="prompt_maker",
                modules=[ModuleSelection(module_type="fstring", parameters={})],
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

    def test_uses_single_autorag_run_for_multi_candidate_request(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """다중 후보는 단일 AutoRAG 탐색 실행으로 전달한다."""
        config_request = PipelineConfigRequest(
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
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={
                "retrieval": {
                    "module_type": "bm25 + vectordb + hybrid_rrf",
                    "top_k": 10,
                    "rrf_k": 60,
                }
            },
            improvement_rate=0.0,
            trials=[
                TrialResult(
                    trial_id=0,
                    config={"retrieval": {"module_type": "bm25", "top_k": 10}},
                    metrics={"retrieval_f1": 0.55},
                    duration_seconds=9.0,
                    status="completed",
                ),
                TrialResult(
                    trial_id=1,
                    config={"retrieval": {"module_type": "vectordb", "top_k": 10}},
                    metrics={"retrieval_f1": 0.52},
                    duration_seconds=8.0,
                    status="completed",
                ),
                TrialResult(
                    trial_id=2,
                    config={
                        "retrieval": {
                            "module_type": "bm25 + vectordb + hybrid_rrf",
                            "top_k": 10,
                            "rrf_k": 60,
                        }
                    },
                    metrics={"retrieval_f1": 0.71},
                    duration_seconds=10.0,
                    status="completed",
                ),
            ],
            weak_points=[],
            total_trials=3,
            best_trial_id=2,
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = service.run_optimization(
            config_request=config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        mock_autorag.create_optimization_yaml.assert_called_once()
        mock_autorag.run_optimization.assert_called_once()
        assert len(result.trials) == 3
        assert result.total_trials == 3
        assert result.best_trial_id == 2
        assert all(trial.project_dir == "/tmp/test_project" for trial in result.trials)
        assert [trial.local_trial_id for trial in result.trials] == [0, 1, 2]

    def test_preserves_single_run_result_when_post_retrieve_nodes_exist(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_global_config_request: PipelineConfigRequest,
    ) -> None:
        """후처리 노드가 있어도 기본 실행 단위는 단일 AutoRAG run으로 유지한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_combo_result(
            module_config={
                "node_lines": [
                    {
                        "node_line_name": "retrieve_node_line",
                        "nodes": [
                            {
                                "node_type": "retrieval",
                                "modules": [
                                    {"module_type": "bm25", "top_k": 10},
                                    {"module_type": "vectordb", "top_k": 5},
                                    {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60},
                                ],
                            }
                        ],
                    },
                    {
                        "node_line_name": "post_retrieve_node_line",
                        "nodes": [
                            {
                                "node_type": "passage_reranker",
                                "modules": [{"module_type": "koreranker"}],
                            },
                            {
                                "node_type": "generator",
                                "modules": [{"module_type": "openai_llm", "llm": "gpt-4o-mini"}],
                            },
                        ],
                    },
                ]
            },
            metrics={"retrieval_f1": 0.70, "bleu": 0.50},
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = service.run_optimization(
            config_request=sample_global_config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert mock_autorag.run_optimization.call_count == 1
        assert len(result.trials) == 1
        assert result.total_trials == 1
        assert result.best_trial_id == 0
        assert result.best_config["node_lines"][1]["nodes"][0]["modules"][0]["module_type"] == "koreranker"

    def test_selects_best_trial_using_baseline_comparable_metrics_only(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """참고용 메트릭이 높아도 기준 비교용 메트릭이 더 좋은 Trial을 선택한다."""
        request = sample_config_request.model_copy(update={"metrics": ["retrieval_f1", "bleu"]})
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_multi_trial_result(
            trials=[
                TrialResult(
                    trial_id=0,
                    config={"retrieval": {"module_type": "bm25"}},
                    metrics={"retrieval_f1": 0.82, "bleu": 0.10},
                    duration_seconds=10.0,
                    status="completed",
                ),
                TrialResult(
                    trial_id=1,
                    config={"retrieval": {"module_type": "vectordb"}},
                    metrics={"retrieval_f1": 0.78, "bleu": 0.95},
                    duration_seconds=11.0,
                    status="completed",
                ),
            ],
            best_trial_id=1,
            best_config={"retrieval": {"module_type": "vectordb"}},
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        request = request.model_copy(
            update={
                "nodes": [
                    NodeSelection(
                        node_type="retrieval",
                        modules=[
                            ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                            ModuleSelection(module_type="vectordb", parameters={"top_k": 10}),
                        ],
                    )
                ]
            }
        )

        result = service.run_optimization(
            config_request=request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert result.best_trial_id == 0
        assert result.best_config["retrieval"]["module_type"] == "bm25"
        assert result.total_trials == 2

    def test_aligns_total_trials_to_displayed_trials_when_adapter_reports_pruned_count(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        sample_config_request: PipelineConfigRequest,
    ) -> None:
        """adapter가 pruning 전 trial 수를 주더라도 서비스 결과는 표시 가능한 trial 수로 맞춘다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_multi_trial_result(
            trials=[
                TrialResult(
                    trial_id=8,
                    config={"retrieval": {"module_type": "hybrid_rrf"}},
                    metrics={"retrieval_f1": 0.84},
                    duration_seconds=12.0,
                    status="completed",
                )
            ],
            best_trial_id=8,
            best_config={"retrieval": {"module_type": "hybrid_rrf"}},
            total_trials=9,
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = service.run_optimization(
            config_request=sample_config_request.model_copy(update={"metrics": ["retrieval_f1"]}),
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert len(result.trials) == 1
        assert result.total_trials == 1
        assert result.best_trial_id == 8

    def test_get_pipeline_registry_marks_api_key_modules_unavailable_without_env(
        self,
        service: M3Service,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """환경변수가 없으면 외부 API 키 모듈은 unavailable로 표시된다."""
        monkeypatch.delenv("COHERE_API_KEY", raising=False)
        monkeypatch.delenv("CO_API_KEY", raising=False)

        registry = service.get_pipeline_registry()
        reranker_infos = {module.module_type: module for module in registry.nodes["passage_reranker"]}

        assert reranker_infos["cohere_reranker"].is_available is False
        assert reranker_infos["cohere_reranker"].missing_env_vars == ["COHERE_API_KEY"]
        assert "CO_API_KEY" in reranker_infos["cohere_reranker"].required_env_vars

    def test_run_optimization_skips_modules_missing_required_env(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """환경변수가 없는 외부 API 모듈은 실행 조합에서 제외된다."""
        monkeypatch.delenv("COHERE_API_KEY", raising=False)
        monkeypatch.delenv("CO_API_KEY", raising=False)

        config_request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={"top_k": 10}),
                        ModuleSelection(module_type="vectordb", parameters={"top_k": 10, "embedding_model": "openai"}),
                        ModuleSelection(module_type="hybrid_rrf", parameters={"top_k": 10, "rrf_k": 60}),
                    ],
                ),
                NodeSelection(
                    node_type="passage_reranker",
                    modules=[
                        ModuleSelection(module_type="pass_reranker", parameters={}),
                        ModuleSelection(module_type="cohere_reranker", parameters={}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_combo_result(
            module_config={
                "node_lines": [
                    {
                        "node_line_name": "retrieve_node_line",
                        "nodes": [
                            {
                                "node_type": "retrieval",
                                "modules": [
                                    {"module_type": "bm25", "top_k": 10},
                                    {"module_type": "vectordb", "top_k": 10, "embedding_model": "openai"},
                                    {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60},
                                ],
                            }
                        ],
                    },
                    {
                        "node_line_name": "post_retrieve_node_line",
                        "nodes": [
                            {
                                "node_type": "passage_reranker",
                                "modules": [{"module_type": "pass_reranker"}],
                            }
                        ],
                    },
                ]
            },
            metrics={"retrieval_f1": 0.62},
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = service.run_optimization(
            config_request=config_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert mock_autorag.run_optimization.call_count == 1
        assert result.total_trials == 1
        assert result.best_config["node_lines"][1]["nodes"][0]["modules"][0]["module_type"] == "pass_reranker"

    def test_generation_nodes_without_internal_generation_metrics_raise_error(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """생성 노드를 켜고 내부 탐색용 generation/token 메트릭이 없으면 즉시 실패한다."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(
                    node_type="prompt_maker",
                    modules=[ModuleSelection(module_type="fstring", parameters={})],
                ),
                NodeSelection(
                    node_type="generator",
                    modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        with pytest.raises(OptimizationError) as exc_info:
            service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        assert exc_info.value.error_code == "GENERATION_METRIC_REQUIRED"
        mock_autorag.run_optimization.assert_not_called()

    def test_generator_without_prompt_maker_raises_contract_error(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """generator를 선택했는데 prompt_maker가 없으면 실행 전에 차단한다."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(
                    node_type="generator",
                    modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
                ),
            ],
            metrics=["bleu"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        with pytest.raises(OptimizationError) as exc_info:
            service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        assert exc_info.value.error_code == "MISSING_UPSTREAM_NODE"
        assert "prompt_maker" in exc_info.value.message
        mock_autorag.run_optimization.assert_not_called()

    def test_empty_prompt_maker_modules_do_not_satisfy_generator_contract(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """prompt_maker 노드가 비어 있으면 generator 선행 조건을 만족한 것으로 취급하면 안 된다."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(node_type="prompt_maker", modules=[]),
                NodeSelection(
                    node_type="generator",
                    modules=[ModuleSelection(module_type="openai_llm", parameters={"llm": "gpt-4o-mini"})],
                ),
            ],
            metrics=["bleu"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        with pytest.raises(OptimizationError) as exc_info:
            service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        violation_codes = [violation["error_code"] for violation in exc_info.value.details.get("violations", [])]
        assert exc_info.value.error_code == "EMPTY_NODE_SELECTION"
        assert "prompt_maker" in exc_info.value.message
        assert "EMPTY_NODE_SELECTION" in violation_codes
        assert "MISSING_UPSTREAM_NODE" in violation_codes
        mock_autorag.run_optimization.assert_not_called()

    def test_hybrid_without_bm25_and_vectordb_raises_contract_error(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """hybrid_rrf 단독 선택은 실행 전에 차단한다."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="hybrid_rrf", parameters={"rrf_k": 60})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        with pytest.raises(OptimizationError) as exc_info:
            service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        assert exc_info.value.error_code == "INVALID_PIPELINE_COMBINATION"
        assert "bm25" in exc_info.value.message
        assert "vectordb" in exc_info.value.message
        mock_autorag.run_optimization.assert_not_called()

    def test_post_retrieve_nodes_without_hybrid_retrieval_raise_contract_error(
        self,
        service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """reranker/filter/augmenter/compressor는 hybrid retrieval 없이 실행되지 않는다."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(
                    node_type="passage_reranker",
                    modules=[ModuleSelection(module_type="koreranker", parameters={"top_k": 10})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_project",
            qa_data_path="s3://tips-arf2/qa.parquet",
            corpus_data_path="s3://tips-arf2/corpus.parquet",
        )

        with pytest.raises(OptimizationError) as exc_info:
            service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

        assert exc_info.value.error_code == "UNSUPPORTED_AUTORAG_COMBINATION"
        assert "passage_reranker" in exc_info.value.message
        mock_autorag.run_optimization.assert_not_called()


class TestCalculateImprovementSummary:
    """개선율 계산 기준 검증."""

    def test_prefers_m2_baseline_when_comparable_metrics_exist(
        self,
        service: M3Service,
    ) -> None:
        """M2 aggregate_metrics와 매핑 가능한 메트릭이 있으면 baseline 기준을 사용한다."""
        summary = service.calculate_improvement_summary(
            best_trial_metrics={"retrieval_f1": 0.84, "bleu": 0.41},
            selected_metrics=["retrieval_f1", "bleu"],
            baseline_metrics={"context_f1": 0.70, "faithfulness": 0.65},
            all_trials=[
                TrialResult(
                    trial_id=0,
                    config={},
                    metrics={"retrieval_f1": 0.60},
                    duration_seconds=1.0,
                    status="completed",
                ),
                TrialResult(
                    trial_id=1,
                    config={},
                    metrics={"retrieval_f1": 0.84},
                    duration_seconds=1.0,
                    status="completed",
                ),
            ],
            fallback_improvement_rate=40.0,
        )

        assert summary["improvement_basis"] == "m2_baseline"
        assert summary["improvement_metric_names"] == ["retrieval_f1"]
        assert summary["baseline_score"] == pytest.approx(0.70)
        assert summary["optimized_score"] == pytest.approx(0.84)
        assert summary["improvement_rate"] == pytest.approx(20.0)

    def test_returns_unavailable_when_baseline_metrics_cannot_be_mapped(
        self,
        service: M3Service,
    ) -> None:
        """M2와 직접 비교 가능한 메트릭이 없으면 개선율을 계산하지 않는다."""
        summary = service.calculate_improvement_summary(
            best_trial_metrics={"bleu": 0.41, "meteor": 0.44},
            selected_metrics=["bleu", "meteor"],
            baseline_metrics={"context_f1": 0.70, "faithfulness": 0.65},
            all_trials=None,
            fallback_improvement_rate=None,
        )

        assert summary["improvement_basis"] == "unavailable"
        assert summary["improvement_rate"] is None
        assert summary["improvement_metric_names"] == []

    def test_derives_context_f1_from_precision_and_recall_when_missing(
        self,
        service: M3Service,
    ) -> None:
        """context_f1가 없어도 context_precision/context_recall로 baseline을 복원한다."""
        summary = service.calculate_improvement_summary(
            best_trial_metrics={"retrieval_f1": 0.84},
            selected_metrics=["retrieval_f1"],
            baseline_metrics={"context_precision": 0.9, "context_recall": 0.9, "context_f1": None},
            all_trials=None,
            fallback_improvement_rate=None,
        )

        assert summary["improvement_basis"] == "m2_baseline"
        assert summary["baseline_score"] == pytest.approx(0.9)
        assert summary["optimized_score"] == pytest.approx(0.84)
        assert summary["improvement_rate"] == pytest.approx(-6.666666666666667)


class TestBuildTransferFeedbackRequest:
    """M3-R4: OptimizationResult -> TransferFeedbackRequest 재구성 검증."""

    def test_rebuilds_request_without_losing_feedback_fields(
        self,
        service: M3Service,
    ) -> None:
        weak_points = [
            WeakPoint(
                area="generation",
                metric_name="faithfulness",
                current_score=0.4,
                target_score=0.7,
                description="faithfulness 점수 미달",
            )
        ]
        suggested_testcases = [
            SuggestedTestCase(
                test_type="generation_optimization",
                focus_area="generation",
                description="faithfulness 개선용 테스트",
                priority="high",
            )
        ]
        result = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={"generator": {"module_type": "openaillm"}},
            trials=[],
            weak_points=weak_points,
            suggested_testcases=suggested_testcases,
            total_trials=1,
            best_trial_id=0,
        )
        optimization_run_id = uuid4()

        request = service.build_transfer_feedback_request(
            optimization_run_id=optimization_run_id,
            result=result,
        )

        assert isinstance(request, TransferFeedbackRequest)
        assert request.optimization_run_id == optimization_run_id
        assert request.weak_points == weak_points
        assert request.suggested_testcases == suggested_testcases
