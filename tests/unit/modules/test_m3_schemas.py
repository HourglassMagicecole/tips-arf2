"""M3 Pydantic 스키마 단위 테스트.

Task 5: PipelineConfigRequest, PipelineRegistryResponse, NodeSelection, ModuleSelection 검증.
Task 7 (Story 4.3): OptimizationStartRequest, OptimizationStartResponse, OptimizationRunResponse 검증.

Mock: 없음 (순수 Pydantic 모델)
Internal: 스키마 -- 실제 객체 사용
"""

from __future__ import annotations

from datetime import datetime

import pytest
from pydantic import ValidationError as PydanticValidationError

from modules.m3.pipeline_registry import ModuleInfo
from modules.m3.schemas import (
    ModuleSelection,
    NodeSelection,
    OptimizationRunResponse,
    OptimizationStartRequest,
    OptimizationStartResponse,
    PipelineConfigRequest,
    PipelineRegistryResponse,
)


class TestModuleSelection:
    """Task 5: ModuleSelection 검증."""

    def test_create_with_parameters(self) -> None:
        ms = ModuleSelection(module_type="bm25", parameters={"top_k": 5})
        assert ms.module_type == "bm25"
        assert ms.parameters == {"top_k": 5}

    def test_default_parameters_empty(self) -> None:
        ms = ModuleSelection(module_type="bm25")
        assert ms.parameters == {}


class TestNodeSelection:
    """Task 5: NodeSelection 검증."""

    def test_create_with_modules(self) -> None:
        ns = NodeSelection(
            node_type="retrieval",
            modules=[ModuleSelection(module_type="bm25", parameters={})],
        )
        assert ns.node_type == "retrieval"
        assert len(ns.modules) == 1


class TestPipelineConfigRequest:
    """Task 5: PipelineConfigRequest 검증."""

    def test_valid_request(self) -> None:
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={"top_k": 5})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert len(request.nodes) == 1
        assert request.metrics == ["retrieval_f1"]

    def test_empty_nodes_raises_validation_error(self) -> None:
        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[],
                metrics=["retrieval_f1"],
                project_dir="/tmp/test",
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_empty_metrics_raises_validation_error(self) -> None:
        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[
                    NodeSelection(
                        node_type="retrieval",
                        modules=[ModuleSelection(module_type="bm25", parameters={})],
                    ),
                ],
                metrics=[],
                project_dir="/tmp/test",
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_missing_project_dir_raises_validation_error(self) -> None:
        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[
                    NodeSelection(
                        node_type="retrieval",
                        modules=[ModuleSelection(module_type="bm25", parameters={})],
                    ),
                ],
                metrics=["retrieval_f1"],
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_optional_strategy_fields(self) -> None:
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
            speed_threshold=10.0,
            top_k=20,
        )
        assert request.speed_threshold == 10.0
        assert request.top_k == 20

    def test_default_optional_fields_are_none(self) -> None:
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert request.speed_threshold is None
        assert request.top_k is None


class TestPipelineRegistryResponse:
    """Task 5: PipelineRegistryResponse 검증."""

    def test_valid_response(self) -> None:
        response = PipelineRegistryResponse(
            nodes={
                "retrieval": [
                    ModuleInfo(
                        module_type="bm25",
                        description="BM25 검색",
                        default_parameters={"top_k": 10},
                    ),
                ],
            },
            metrics={
                "retrieval": ["retrieval_f1", "retrieval_recall"],
            },
        )
        assert "retrieval" in response.nodes
        assert "retrieval" in response.metrics
        assert len(response.nodes["retrieval"]) == 1


# ==============================================================================
# Task 7 (Story 4.3): 최적화 관련 스키마 검증
# ==============================================================================


class TestOptimizationStartRequest:
    """Task 7: OptimizationStartRequest 검증."""

    def test_valid_creation(self) -> None:
        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        req = OptimizationStartRequest(
            config=config,
            evaluation_run_id="eval-123",
            experiment_id="exp-456",
        )
        assert req.evaluation_run_id == "eval-123"
        assert req.experiment_id == "exp-456"
        assert req.config is not None

    def test_missing_config_raises(self) -> None:
        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                evaluation_run_id="eval-123",
                experiment_id="exp-456",
            )

    def test_missing_evaluation_run_id_raises(self) -> None:
        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                config=config,
                experiment_id="exp-456",
            )

    def test_missing_experiment_id_raises(self) -> None:
        config = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                config=config,
                evaluation_run_id="eval-123",
            )


class TestOptimizationStartResponse:
    """Task 7: OptimizationStartResponse 검증."""

    def test_valid_creation(self) -> None:
        resp = OptimizationStartResponse(
            task_id="task-abc-123",
            optimization_status="queued",
        )
        assert resp.task_id == "task-abc-123"
        assert resp.optimization_status == "queued"

    def test_default_status_queued(self) -> None:
        resp = OptimizationStartResponse(task_id="task-123")
        assert resp.optimization_status == "queued"


class TestOptimizationRunResponse:
    """Task 7: OptimizationRunResponse 검증."""

    def test_valid_creation(self) -> None:
        resp = OptimizationRunResponse(
            id="run-123",
            experiment_id="exp-456",
            evaluation_run_id="eval-789",
            status="completed",
            total_trials=5,
            best_trial_id=2,
            improvement_rate=15.5,
            best_config={"retrieval": {"module_type": "bm25"}},
            weak_points=[{"area": "retrieval", "metric_name": "recall"}],
            artifact_path="s3://results/opt.json",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            created_at=datetime.now(),
        )
        assert resp.status == "completed"
        assert resp.total_trials == 5

    def test_optional_fields_default_none(self) -> None:
        resp = OptimizationRunResponse(
            id="run-123",
            experiment_id="exp-456",
            evaluation_run_id="eval-789",
            status="pending",
            total_trials=0,
            created_at=datetime.now(),
        )
        assert resp.best_trial_id is None
        assert resp.improvement_rate is None
        assert resp.best_config is None
        assert resp.weak_points is None
        assert resp.artifact_path is None

    def test_from_attributes_config(self) -> None:
        assert OptimizationRunResponse.model_config.get("from_attributes") is True
