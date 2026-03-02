"""Epic 4 (M3 LLM/RAG 최적화 모듈) 내부 모듈 통합 테스트.

Epic 4에서 구현된 M3 모듈의 내부 계층 간 연동을 검증한다.
외부 서비스(AutoRAGAdapter, StorageAdapter, DB)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

테스트 대상 통합 포인트:
1. M3Service → M3Analyzer 연동 (analyze_targets 체인)
2. M3Service → PipelineConfigBuilder → PipelineNodeRegistry 연동 (pipeline config)
3. M3Service → AutoRAGAdapter 연동 (run_optimization, create_pipeline_config)
4. M3ReportService 연동 (generate_report, generate_yaml_bytes)
5. API 계층 통합 (FastAPI TestClient → Service → APIResponse 형식)
6. DI 배선 통합 (dependencies.py → 실제 객체 반환)
7. Transfer /feedback 통합 (엔드포인트 → M3Service.transfer_feedback → StorageAdapter)
8. 에러 전파 검증 (OptimizationError → API 에러 응답)
"""

from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from app.dependencies import get_autorag_adapter, get_m3_service, get_storage_adapter
from core.adapters.autorag_adapter import AutoRAGAdapter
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
from modules.m3.pipeline_config import PipelineConfigBuilder
from modules.m3.report_service import M3ReportService
from modules.m3.schemas import (
    ModuleSelection,
    NodeSelection,
    PipelineConfigRequest,
    TransferFeedbackRequest,
    TransferFeedbackResponse,
)
from modules.m3.service import M3Service

# ==============================================================================
# Helper: fixture factories
# ==============================================================================


def _make_evaluation_result(
    *,
    context_precision: float | None = 0.85,
    context_recall: float | None = 0.90,
    context_f1: float | None = 0.87,
    ndcg: float | None = 0.80,
    answer_relevancy: float | None = 0.40,
    faithfulness: float | None = 0.35,
) -> EvaluationResult:
    """EvaluationResult factory with configurable metric scores."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Test answer",
        metrics=MetricScores(
            context_precision=context_precision,
            context_recall=context_recall,
            context_f1=context_f1,
            ndcg=ndcg,
            answer_relevancy=answer_relevancy,
            faithfulness=faithfulness,
        ),
        pass_status=True,
        latency_ms=150.0,
    )


def _make_pipeline_config_request(
    node_type: str = "retrieval",
    module_type: str = "bm25",
) -> PipelineConfigRequest:
    """PipelineConfigRequest factory with minimal valid config."""
    return PipelineConfigRequest(
        nodes=[
            NodeSelection(
                node_type=node_type,
                modules=[ModuleSelection(module_type=module_type, parameters={"top_k": 10})],
            )
        ],
        metrics=["retrieval_f1"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://bucket/qa.parquet",
        corpus_data_path="s3://bucket/corpus.parquet",
    )


def _make_optimization_result() -> OptimizationResult:
    """OptimizationResult factory for mocked adapter returns."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config={"retrieval": {"module_type": "bm25", "top_k": 10}},
        improvement_rate=7.5,
        trials=[
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25"}},
                metrics={"retrieval_f1": 0.75},
                duration_seconds=120.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb"}},
                metrics={"retrieval_f1": 0.82},
                duration_seconds=150.0,
                status="completed",
            ),
        ],
        weak_points=[],
        total_trials=2,
        best_trial_id=1,
    )


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage() -> StorageAdapter:
    """Mocked StorageAdapter (external dependency)."""
    mock = create_autospec(StorageAdapter, instance=True)
    mock.upload.return_value = "mocked/path.json"
    mock.default_bucket = "test-bucket"
    return mock


@pytest.fixture
def mock_autorag() -> AutoRAGAdapter:
    """Mocked AutoRAGAdapter (external dependency)."""
    mock = create_autospec(AutoRAGAdapter, instance=True)
    mock.create_optimization_yaml.return_value = "optimization/test/config.yaml"
    mock.run_optimization.return_value = _make_optimization_result()
    mock.extract_best_config.return_value = "optimization/best_configs/best_config.yaml"
    return mock


@pytest.fixture
def real_analyzer() -> M3Analyzer:
    """Real M3Analyzer instance (internal module)."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def m3_service(mock_autorag, mock_storage, real_analyzer) -> M3Service:
    """M3Service with mocked external deps and real internal modules."""
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=real_analyzer,
    )


@pytest.fixture
def report_service() -> M3ReportService:
    """Real M3ReportService instance (no external deps)."""
    return M3ReportService()


@pytest.fixture
def m3_client(client, mock_autorag, mock_storage, real_analyzer):
    """TestClient with M3Service DI override.

    Note: Some M3 endpoints call get_m3_service() directly (not via Depends),
    so we also patch the lru_cache-based DI functions.
    dependency_overrides only works for Depends()-injected parameters.
    For direct calls we override the imported function in the endpoint module.
    """
    real_service = M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=real_analyzer,
    )
    # For Depends()-injected endpoints (e.g. /transfer/feedback)
    client.app.dependency_overrides[get_m3_service] = lambda: real_service
    client.app.dependency_overrides[get_storage_adapter] = lambda: mock_storage
    client.app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag

    # For endpoints that call get_m3_service() directly (not via Depends)
    import app.api.v1.m3 as m3_module

    original_get_m3_service = m3_module.get_m3_service
    m3_module.get_m3_service = lambda: real_service

    yield client

    # Restore
    m3_module.get_m3_service = original_get_m3_service
    client.app.dependency_overrides.pop(get_m3_service, None)
    client.app.dependency_overrides.pop(get_storage_adapter, None)
    client.app.dependency_overrides.pop(get_autorag_adapter, None)


# ==============================================================================
# 1. M3Service → M3Analyzer integration (analyze_targets)
# ==============================================================================


class TestServiceAnalyzerIntegration:
    """M3Service.analyze_targets → M3Analyzer.identify_optimization_targets chain."""

    def test_analyze_targets_identifies_weak_metrics(self, m3_service):
        """Service delegates to real Analyzer and returns weak points + suggestions."""
        results = [
            _make_evaluation_result(answer_relevancy=0.40, faithfulness=0.35),
            _make_evaluation_result(answer_relevancy=0.45, faithfulness=0.30),
        ]

        weak_points, suggestions = m3_service.analyze_targets(results)

        # answer_relevancy avg = 0.425, faithfulness avg = 0.325 → both below 0.7
        assert len(weak_points) == 2
        metric_names = {wp.metric_name for wp in weak_points}
        assert "answer_relevancy" in metric_names
        assert "faithfulness" in metric_names

        # Each weak point generates one suggestion
        assert len(suggestions) == 2
        for s in suggestions:
            assert s.focus_area == "generation"

    def test_analyze_targets_custom_threshold(self, m3_service):
        """Custom threshold overrides analyzer default."""
        results = [_make_evaluation_result(context_precision=0.85)]

        # With threshold=0.9, context_precision (0.85) is a weak point
        weak_points, suggestions = m3_service.analyze_targets(results, threshold=0.9)

        assert any(wp.metric_name == "context_precision" for wp in weak_points)

    def test_analyze_targets_empty_results(self, m3_service):
        """Empty results list returns empty weak points and suggestions."""
        weak_points, suggestions = m3_service.analyze_targets([])
        assert weak_points == []
        assert suggestions == []

    def test_analyze_targets_all_above_threshold(self, m3_service):
        """All metrics above threshold returns empty lists."""
        results = [
            _make_evaluation_result(
                context_precision=0.9,
                context_recall=0.9,
                context_f1=0.9,
                ndcg=0.9,
                answer_relevancy=0.9,
                faithfulness=0.9,
            ),
        ]
        weak_points, suggestions = m3_service.analyze_targets(results)
        assert weak_points == []
        assert suggestions == []

    def test_analyzer_priority_assignment_through_service(self, m3_service):
        """Priority is correctly assigned based on score magnitude."""
        results = [
            _make_evaluation_result(
                answer_relevancy=0.2,  # high priority (< 0.3)
                faithfulness=0.4,  # medium priority (0.3-0.5)
                context_precision=0.6,  # low priority (>= 0.5)
            ),
        ]
        weak_points, suggestions = m3_service.analyze_targets(results)

        for s in suggestions:
            if "answer_relevancy" in s.description:
                assert s.priority == "high"
            elif "faithfulness" in s.description:
                assert s.priority == "medium"
            elif "context_precision" in s.description:
                assert s.priority == "low"


# ==============================================================================
# 2. M3Service → PipelineConfigBuilder → Registry integration
# ==============================================================================


class TestServicePipelineConfigIntegration:
    """M3Service pipeline config building with real builder and registry."""

    def test_create_pipeline_config_full_chain(self, m3_service, mock_autorag):
        """Service builds config → calls AutoRAGAdapter.create_optimization_yaml."""
        request = _make_pipeline_config_request()
        s3_path = m3_service.create_pipeline_config(request)

        assert s3_path == "optimization/test/config.yaml"
        mock_autorag.create_optimization_yaml.assert_called_once()

        # Verify the config object passed to adapter
        call_args = mock_autorag.create_optimization_yaml.call_args
        config = call_args[0][0]
        assert len(config.node_lines) == 1
        assert config.node_lines[0].nodes[0].node_type == "retrieval"
        assert config.project_dir == "/tmp/test_project"

    def test_create_pipeline_config_multiple_nodes(self, m3_service, mock_autorag):
        """Multiple nodes in request produce multiple node_lines."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 10})],
                ),
                NodeSelection(
                    node_type="generator",
                    modules=[ModuleSelection(module_type="openai_llm", parameters={"model": "gpt-4"})],
                ),
            ],
            metrics=["retrieval_f1", "bleu"],
            project_dir="/tmp/test_multi",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        m3_service.create_pipeline_config(request)

        call_args = mock_autorag.create_optimization_yaml.call_args
        config = call_args[0][0]
        assert len(config.node_lines) == 2

    def test_create_pipeline_config_with_strategy_options(self, m3_service, mock_autorag):
        """Speed threshold and top_k are passed through to config."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25")],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_strategy",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
            speed_threshold=10.0,
            top_k=5,
        )
        m3_service.create_pipeline_config(request)

        call_args = mock_autorag.create_optimization_yaml.call_args
        config = call_args[0][0]
        node = config.node_lines[0].nodes[0]
        assert node.strategy.speed_threshold == 10.0
        assert node.top_k == 5

    def test_invalid_node_type_raises_optimization_error(self, m3_service):
        """Invalid node type in request raises OptimizationError through builder."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="nonexistent_node",
                    modules=[ModuleSelection(module_type="bm25")],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        with pytest.raises(OptimizationError, match="유효하지 않은 노드 타입"):
            m3_service.create_pipeline_config(request)

    def test_invalid_module_type_raises_optimization_error(self, m3_service):
        """Invalid module type in request raises OptimizationError through builder."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="nonexistent_module")],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        with pytest.raises(OptimizationError, match="유효하지 않은 모듈 타입"):
            m3_service.create_pipeline_config(request)

    def test_invalid_metric_raises_optimization_error(self, m3_service):
        """Invalid metric in request raises OptimizationError through builder."""
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25")],
                ),
            ],
            metrics=["nonexistent_metric"],
            project_dir="/tmp/test",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        with pytest.raises(OptimizationError, match="유효하지 않은 지표"):
            m3_service.create_pipeline_config(request)


# ==============================================================================
# 3. M3Service → AutoRAGAdapter integration (run_optimization)
# ==============================================================================


class TestServiceOptimizationIntegration:
    """M3Service.run_optimization → AutoRAGAdapter chain."""

    def test_run_optimization_full_chain(self, m3_service, mock_autorag):
        """run_optimization calls YAML creation, optimization, and extract_best_config."""
        request = _make_pipeline_config_request()
        result = m3_service.run_optimization(
            config_request=request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        # AutoRAGAdapter methods called in order
        mock_autorag.create_optimization_yaml.assert_called_once()
        mock_autorag.run_optimization.assert_called_once()
        mock_autorag.extract_best_config.assert_called_once()

        # Result comes from adapter
        assert isinstance(result, OptimizationResult)
        assert result.total_trials == 2
        assert result.best_trial_id == 1
        assert result.improvement_rate == 7.5

    def test_run_optimization_no_best_trial_skips_extract(self, m3_service, mock_autorag):
        """When result has empty trials and best_trial_id is sentinel, extract is skipped."""
        # OptimizationResult.best_trial_id is int (non-optional).
        # M3Service skips extract_best_config when `result.trials` is falsy
        # or `result.best_trial_id is None`. Since best_trial_id must be int,
        # we test the `not result.trials` branch by providing empty trials.
        result_no_trials = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={},
            improvement_rate=0.0,
            trials=[],
            total_trials=0,
            best_trial_id=0,
        )
        mock_autorag.run_optimization.return_value = result_no_trials

        request = _make_pipeline_config_request()
        result = m3_service.run_optimization(
            config_request=request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        # trials is empty (falsy), so extract_best_config should not be called
        mock_autorag.extract_best_config.assert_not_called()
        assert result.total_trials == 0

    def test_run_optimization_adapter_error_propagates(self, m3_service, mock_autorag):
        """AutoRAGAdapter error propagates as OptimizationError."""
        mock_autorag.run_optimization.side_effect = OptimizationError(
            message="AutoRAG CLI failed",
            error_code="AUTORAG_OPTIMIZATION_RUN_FAILED",
            details={},
        )

        request = _make_pipeline_config_request()
        with pytest.raises(OptimizationError, match="AutoRAG CLI failed"):
            m3_service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )

    def test_run_optimization_unexpected_error_wrapped(self, m3_service, mock_autorag):
        """Unexpected exception is wrapped in OptimizationError."""
        mock_autorag.create_optimization_yaml.side_effect = RuntimeError("unexpected")

        request = _make_pipeline_config_request()
        with pytest.raises(OptimizationError, match="최적화 실행 실패"):
            m3_service.run_optimization(
                config_request=request,
                evaluation_run_id=str(uuid4()),
                experiment_id=str(uuid4()),
            )


# ==============================================================================
# 4. M3ReportService integration
# ==============================================================================


class TestReportServiceIntegration:
    """M3ReportService generate_report and generate_yaml_bytes integration."""

    def test_generate_report_with_flat_best_config(self, report_service):
        """Flat dict best_config is parsed into NodeConfigDetails."""
        report = report_service.generate_report(
            optimization_run_id=str(uuid4()),
            status="completed",
            total_trials=3,
            best_trial_id=2,
            improvement_rate=8.5,
            best_config={
                "retrieval": {"module_type": "bm25", "top_k": 10},
                "generator": {"module_type": "openai_llm", "model": "gpt-4"},
            },
            weak_points=[{"area": "generation", "metric_name": "faithfulness"}],
            artifact_path="optimizations/abc/result.json",
            started_at="2025-01-01T00:00:00",
            completed_at="2025-01-01T01:00:00",
        )

        assert report.total_trials == 3
        assert report.best_trial_id == 2
        assert report.improvement_rate == 8.5
        assert report.meets_improvement_target is True  # 8.5 >= 5.0
        assert len(report.node_configs) == 2

        node_types = {nc.node_type for nc in report.node_configs}
        assert node_types == {"retrieval", "generator"}

    def test_generate_report_with_node_lines_config(self, report_service):
        """node_lines format best_config is parsed correctly."""
        report = report_service.generate_report(
            optimization_run_id=str(uuid4()),
            status="completed",
            total_trials=2,
            best_trial_id=1,
            improvement_rate=3.0,
            best_config={
                "node_lines": [
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "vectordb", "embedding_model": "openai"}],
                    }
                ]
            },
            weak_points=None,
            artifact_path=None,
            started_at=None,
            completed_at=None,
        )

        assert report.meets_improvement_target is False  # 3.0 < 5.0
        assert len(report.node_configs) == 1
        assert report.node_configs[0].module_type == "vectordb"

    def test_generate_report_not_completed_raises_error(self, report_service):
        """Non-completed status raises OptimizationError."""
        with pytest.raises(OptimizationError, match="최적화가 완료되지 않았습니다"):
            report_service.generate_report(
                optimization_run_id=str(uuid4()),
                status="running",
                total_trials=0,
                best_trial_id=None,
                improvement_rate=None,
                best_config=None,
                weak_points=None,
                artifact_path=None,
                started_at=None,
                completed_at=None,
            )

    def test_generate_yaml_bytes_success(self, report_service):
        """generate_yaml_bytes produces valid YAML bytes."""
        best_config = {"retrieval": {"module_type": "bm25", "top_k": 10}}
        yaml_bytes = report_service.generate_yaml_bytes(best_config)

        assert isinstance(yaml_bytes, bytes)
        content = yaml_bytes.decode("utf-8")
        assert "bm25" in content
        assert "top_k" in content

    def test_generate_yaml_bytes_empty_config_raises_error(self, report_service):
        """Empty best_config raises OptimizationError."""
        with pytest.raises(OptimizationError, match="best_config가 없어"):
            report_service.generate_yaml_bytes(None)

        with pytest.raises(OptimizationError, match="best_config가 없어"):
            report_service.generate_yaml_bytes({})


# ==============================================================================
# 5. Pipeline Registry integration
# ==============================================================================


class TestPipelineRegistryIntegration:
    """PipelineNodeRegistry + MetricRegistry + M3Service.get_pipeline_registry chain."""

    def test_get_pipeline_registry_returns_all_nodes(self, m3_service):
        """get_pipeline_registry includes all 8 node types."""
        registry = m3_service.get_pipeline_registry()

        expected_nodes = {
            "query_expansion",
            "retrieval",
            "passage_augmenter",
            "passage_reranker",
            "passage_filter",
            "passage_compressor",
            "prompt_maker",
            "generator",
        }
        assert set(registry.nodes.keys()) == expected_nodes

    def test_get_pipeline_registry_returns_all_metric_categories(self, m3_service):
        """get_pipeline_registry includes all 3 metric categories."""
        registry = m3_service.get_pipeline_registry()

        assert set(registry.metrics.keys()) == {"retrieval", "token", "generation"}

    def test_registry_node_modules_not_empty(self, m3_service):
        """Each node type has at least one module."""
        registry = m3_service.get_pipeline_registry()

        for node_type, modules in registry.nodes.items():
            assert len(modules) > 0, f"Node {node_type} has no modules"

    def test_builder_validates_through_registry(self):
        """PipelineConfigBuilder validates via PipelineNodeRegistry."""
        builder = PipelineConfigBuilder()

        # Valid node and module
        builder.add_node("retrieval")
        from core.adapters.autorag_adapter import ModuleConfig

        builder.add_module("retrieval", ModuleConfig(module_type="bm25", parameters={}))
        builder.set_metrics(["retrieval_f1"])
        builder.set_project_config(
            project_dir="/tmp/test",
            qa_data_path="s3://qa.parquet",
            corpus_data_path="s3://corpus.parquet",
        )
        config = builder.build()

        assert config.project_dir == "/tmp/test"
        assert len(config.node_lines) == 1


# ==============================================================================
# 6. API endpoint integration (GET /pipeline/registry)
# ==============================================================================


class TestAPIRegistryIntegration:
    """API endpoint → M3Service → PipelineNodeRegistry/MetricRegistry chain."""

    def test_get_pipeline_registry_endpoint(self, m3_client):
        """GET /pipeline/registry returns all nodes and metrics."""
        resp = m3_client.get("/api/v1/m3/pipeline/registry")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "success"
        assert "nodes" in body["data"]
        assert "metrics" in body["data"]
        assert len(body["data"]["nodes"]) == 8
        assert len(body["data"]["metrics"]) == 3

    def test_create_pipeline_config_endpoint(self, m3_client):
        """POST /pipeline/config creates config and returns s3 path."""
        payload = {
            "nodes": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                }
            ],
            "metrics": ["retrieval_f1"],
            "project_dir": "/tmp/test_project",
            "qa_data_path": "s3://bucket/qa.parquet",
            "corpus_data_path": "s3://bucket/corpus.parquet",
        }
        resp = m3_client.post("/api/v1/m3/pipeline/config", json=payload)

        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "success"
        assert "s3_path" in body["data"]


# ==============================================================================
# 7. Transfer /feedback DI integration
# ==============================================================================


class TestTransferFeedbackIntegration:
    """POST /feedback → M3Service.transfer_feedback → StorageAdapter chain."""

    def test_feedback_endpoint_full_chain(self, m3_client, mock_storage):
        """Full chain: endpoint → service → storage upload."""
        opt_run_id = uuid4()
        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [
                {
                    "area": "retrieval",
                    "metric_name": "context_precision",
                    "current_score": 0.45,
                    "target_score": 0.7,
                    "description": "Below threshold",
                },
            ],
            "suggested_testcases": [
                {
                    "test_type": "retrieval_optimization",
                    "focus_area": "retrieval",
                    "description": "Improve precision",
                    "priority": "medium",
                },
            ],
        }
        resp = m3_client.post("/api/v1/transfer/feedback", json=payload)

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "success"
        assert body["data"]["total_weak_points"] == 1
        assert body["data"]["total_suggestions"] == 1
        assert body["data"]["artifact_path"] == f"feedback/{opt_run_id}.json"

        mock_storage.upload.assert_called_once()

    def test_feedback_empty_payload(self, m3_client, mock_storage):
        """Empty weak_points and suggested_testcases are accepted."""
        payload = {
            "optimization_run_id": str(uuid4()),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = m3_client.post("/api/v1/transfer/feedback", json=payload)

        assert resp.status_code == 200
        body = resp.json()
        assert body["data"]["total_weak_points"] == 0
        assert body["data"]["total_suggestions"] == 0

    def test_feedback_storage_error_propagates(self, m3_client, mock_storage):
        """StorageAdapter.upload failure propagates as error response."""
        mock_storage.upload.side_effect = Exception("S3 connection failed")

        payload = {
            "optimization_run_id": str(uuid4()),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = m3_client.post("/api/v1/transfer/feedback", json=payload)

        # OptimizationError is caught by global error handler
        assert resp.status_code in (400, 500)


# ==============================================================================
# 8. Error propagation integration
# ==============================================================================


class TestErrorPropagationIntegration:
    """Error propagation through service → adapter → API layers."""

    def test_adapter_error_wrapped_by_service(self, m3_service, mock_autorag):
        """AutoRAGAdapter error is re-raised as OptimizationError by service."""
        mock_autorag.create_optimization_yaml.side_effect = OptimizationError(
            message="YAML creation failed",
            error_code="AUTORAG_OPTIMIZATION_YAML_FAILED",
            details={"reason": "invalid config"},
        )

        request = _make_pipeline_config_request()
        with pytest.raises(OptimizationError) as exc_info:
            m3_service.create_pipeline_config(request)

        assert exc_info.value.error_code == "AUTORAG_OPTIMIZATION_YAML_FAILED"

    def test_unexpected_error_wrapped_in_optimization_error(self, m3_service, mock_autorag):
        """Non-OptimizationError from adapter gets wrapped."""
        mock_autorag.create_optimization_yaml.side_effect = ValueError("bad value")

        request = _make_pipeline_config_request()
        with pytest.raises(OptimizationError, match="파이프라인 구성 생성 실패"):
            m3_service.create_pipeline_config(request)

    def test_pipeline_config_invalid_request_returns_error_api(self, m3_client):
        """Invalid pipeline config request returns validation error via API."""
        payload = {
            "nodes": [],
            "metrics": ["retrieval_f1"],
            "project_dir": "/tmp/test",
            "qa_data_path": "s3://qa.parquet",
            "corpus_data_path": "s3://corpus.parquet",
        }
        resp = m3_client.post("/api/v1/m3/pipeline/config", json=payload)

        # Pydantic validation error (nodes min_length=1)
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_transfer_feedback_service_error_response(self, m3_service, mock_storage):
        """transfer_feedback wraps storage errors in OptimizationError."""
        mock_storage.upload.side_effect = RuntimeError("Connection refused")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        with pytest.raises(OptimizationError, match="피드백 전달 실패"):
            await m3_service.transfer_feedback(request)


# ==============================================================================
# 9. DI wiring integration
# ==============================================================================


class TestDIWiringIntegration:
    """Verify DI wiring creates correct object graph."""

    def test_m3_service_di_has_real_analyzer(self, m3_service, real_analyzer):
        """M3Service injected with real M3Analyzer instance."""
        assert m3_service._analyzer is real_analyzer

    def test_m3_service_di_has_mocked_adapters(self, m3_service, mock_autorag, mock_storage):
        """M3Service injected with mocked external adapters."""
        assert m3_service._autorag_adapter is mock_autorag
        assert m3_service._storage_adapter is mock_storage

    def test_report_service_no_external_deps(self, report_service):
        """M3ReportService instantiates without any external dependencies."""
        assert isinstance(report_service, M3ReportService)

    def test_pipeline_registry_endpoint_uses_service_di(self, m3_client):
        """GET /pipeline/registry uses DI-overridden M3Service."""
        resp = m3_client.get("/api/v1/m3/pipeline/registry")
        assert resp.status_code == 200


# ==============================================================================
# 10. Service method integration — transfer_feedback data integrity
# ==============================================================================


class TestTransferFeedbackDataIntegrity:
    """Verify data flows correctly through transfer_feedback chain."""

    @pytest.mark.asyncio
    async def test_feedback_data_serialized_to_storage(self, m3_service, mock_storage):
        """transfer_feedback serializes data and calls storage.upload."""
        opt_run_id = uuid4()
        wp = WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.45,
            target_score=0.7,
            description="Below threshold",
        )
        stc = SuggestedTestCase(
            test_type="retrieval_optimization",
            focus_area="retrieval",
            description="Improve precision",
            priority="medium",
        )

        request = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=[wp],
            suggested_testcases=[stc],
        )
        result = await m3_service.transfer_feedback(request)

        assert isinstance(result, TransferFeedbackResponse)
        assert result.total_weak_points == 1
        assert result.total_suggestions == 1
        assert result.artifact_path == f"feedback/{opt_run_id}.json"

        # Verify upload was called with correct bucket and key
        mock_storage.upload.assert_called_once()
        call_args = mock_storage.upload.call_args
        assert call_args[0][0] == "test-bucket"
        assert call_args[0][1] == f"feedback/{opt_run_id}.json"

    @pytest.mark.asyncio
    async def test_feedback_response_has_valid_uuid(self, m3_service, mock_storage):
        """transfer_feedback response contains valid feedback_id UUID."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        result = await m3_service.transfer_feedback(request)

        assert result.feedback_id is not None
        # UUID format check
        str(result.feedback_id)  # Should not raise


# ==============================================================================
# 11. Service → Analyzer → Builder full chain
# ==============================================================================


class TestFullChainIntegration:
    """End-to-end chain: analyze → configure → optimize."""

    def test_analyze_then_optimize(self, m3_service, mock_autorag):
        """Analyze evaluation results, then run optimization."""
        # Step 1: Analyze
        results = [
            _make_evaluation_result(answer_relevancy=0.40, faithfulness=0.35),
        ]
        weak_points, suggestions = m3_service.analyze_targets(results)
        assert len(weak_points) > 0

        # Step 2: Run optimization
        request = _make_pipeline_config_request()
        opt_result = m3_service.run_optimization(
            config_request=request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert isinstance(opt_result, OptimizationResult)
        assert opt_result.total_trials == 2

    def test_registry_to_config_to_create(self, m3_service, mock_autorag):
        """Pipeline registry → build config → create config full chain."""
        # Step 1: Get registry
        registry = m3_service.get_pipeline_registry()
        assert "retrieval" in registry.nodes

        # Step 2: Build and create config using info from registry
        first_module = registry.nodes["retrieval"][0]
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[
                        ModuleSelection(
                            module_type=first_module.module_type,
                            parameters=first_module.default_parameters,
                        )
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test_chain",
            qa_data_path="s3://bucket/qa.parquet",
            corpus_data_path="s3://bucket/corpus.parquet",
        )
        s3_path = m3_service.create_pipeline_config(request)
        assert s3_path == "optimization/test/config.yaml"
