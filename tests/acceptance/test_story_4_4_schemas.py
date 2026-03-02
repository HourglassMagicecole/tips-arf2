"""Story 4.4 인수 테스트 -- 스키마 검증: NodeConfigDetail, OptimizationReportResponse.

RED 상태: 구현 전 실패해야 함.
NodeConfigDetail, OptimizationReportResponse 스키마가 아직 없으므로 import 시 실패한다.

Tests verify:
  - NodeConfigDetail 필드: node_type(str), module_type(str), parameters(dict)
  - NodeConfigDetail 필수 필드 누락 시 ValidationError
  - OptimizationReportResponse 전체 필드 존재 및 타입 검증
  - improvement_target_pct 기본값 5.0
  - node_configs 기본값 빈 리스트
  - Optional 필드 기본값 None

AC 커버: AC-1, AC-2, AC-3
Mock: 없음 (순수 스키마 검증)
"""

from __future__ import annotations

import pytest

# ==============================================================================
# AC-1: NodeConfigDetail 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestNodeConfigDetailSchema:
    """AC-1: NodeConfigDetail 스키마 필드 검증."""

    def test_node_config_detail_importable(self) -> None:
        """NodeConfigDetail이 modules.m3.schemas에서 import 가능하다."""
        from modules.m3.schemas import NodeConfigDetail

        assert NodeConfigDetail is not None

    def test_valid_creation(self) -> None:
        """유효한 데이터로 NodeConfigDetail을 생성할 수 있다."""
        from modules.m3.schemas import NodeConfigDetail

        detail = NodeConfigDetail(
            node_type="retrieval",
            module_type="bm25",
            parameters={"top_k": 10},
        )
        assert detail.node_type == "retrieval"
        assert detail.module_type == "bm25"
        assert detail.parameters == {"top_k": 10}

    def test_parameters_default_empty_dict(self) -> None:
        """parameters 필드의 기본값은 빈 dict이다."""
        from modules.m3.schemas import NodeConfigDetail

        detail = NodeConfigDetail(
            node_type="query_expansion",
            module_type="query_decompose",
        )
        assert detail.parameters == {}

    def test_missing_node_type_raises_validation_error(self) -> None:
        """node_type 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import NodeConfigDetail

        with pytest.raises(PydanticValidationError):
            NodeConfigDetail(module_type="bm25")

    def test_missing_module_type_raises_validation_error(self) -> None:
        """module_type 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import NodeConfigDetail

        with pytest.raises(PydanticValidationError):
            NodeConfigDetail(node_type="retrieval")


# ==============================================================================
# AC-1, AC-2, AC-3: OptimizationReportResponse 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationReportResponseSchema:
    """AC-1, AC-2, AC-3: OptimizationReportResponse 스키마 필드 검증."""

    def test_optimization_report_response_importable(self) -> None:
        """OptimizationReportResponse가 modules.m3.schemas에서 import 가능하다."""
        from modules.m3.schemas import OptimizationReportResponse

        assert OptimizationReportResponse is not None

    def test_valid_full_creation(self) -> None:
        """모든 필드를 지정하여 OptimizationReportResponse를 생성할 수 있다."""
        from modules.m3.schemas import NodeConfigDetail, OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-abc-123",
            status="completed",
            total_trials=10,
            best_trial_id=3,
            improvement_rate=12.5,
            meets_improvement_target=True,
            improvement_target_pct=5.0,
            node_configs=[
                NodeConfigDetail(
                    node_type="retrieval",
                    module_type="bm25",
                    parameters={"top_k": 10},
                ),
            ],
            weak_points=[{"area": "retrieval", "metric_name": "recall"}],
            artifact_path="s3://results/opt.json",
            started_at="2026-03-01T10:00:00",
            completed_at="2026-03-01T11:00:00",
        )
        assert report.optimization_run_id == "run-abc-123"
        assert report.status == "completed"
        assert report.total_trials == 10
        assert report.best_trial_id == 3
        assert report.improvement_rate == 12.5
        assert report.meets_improvement_target is True

    def test_improvement_target_pct_default_5(self) -> None:
        """improvement_target_pct 기본값이 5.0이다."""
        from modules.m3.schemas import OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-123",
            total_trials=5,
            meets_improvement_target=False,
        )
        assert report.improvement_target_pct == 5.0

    def test_status_default_completed(self) -> None:
        """status 기본값이 'completed'이다."""
        from modules.m3.schemas import OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-123",
            total_trials=5,
            meets_improvement_target=True,
        )
        assert report.status == "completed"

    def test_node_configs_default_empty_list(self) -> None:
        """node_configs 기본값이 빈 리스트이다."""
        from modules.m3.schemas import OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-123",
            total_trials=5,
            meets_improvement_target=False,
        )
        assert report.node_configs == []

    def test_optional_fields_default_none(self) -> None:
        """선택적 필드는 기본값이 None이다."""
        from modules.m3.schemas import OptimizationReportResponse

        report = OptimizationReportResponse(
            optimization_run_id="run-123",
            total_trials=5,
            meets_improvement_target=False,
        )
        assert report.best_trial_id is None
        assert report.improvement_rate is None
        assert report.weak_points is None
        assert report.artifact_path is None
        assert report.started_at is None
        assert report.completed_at is None

    def test_optimization_run_id_required(self) -> None:
        """optimization_run_id 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationReportResponse

        with pytest.raises(PydanticValidationError):
            OptimizationReportResponse(
                total_trials=5,
                meets_improvement_target=False,
            )

    def test_total_trials_required(self) -> None:
        """total_trials 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationReportResponse

        with pytest.raises(PydanticValidationError):
            OptimizationReportResponse(
                optimization_run_id="run-123",
                meets_improvement_target=False,
            )

    def test_meets_improvement_target_required(self) -> None:
        """meets_improvement_target 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationReportResponse

        with pytest.raises(PydanticValidationError):
            OptimizationReportResponse(
                optimization_run_id="run-123",
                total_trials=5,
            )

    def test_node_configs_with_multiple_nodes(self) -> None:
        """node_configs에 여러 노드를 포함할 수 있다."""
        from modules.m3.schemas import NodeConfigDetail, OptimizationReportResponse

        nodes = [
            NodeConfigDetail(
                node_type="query_expansion",
                module_type="query_decompose",
                parameters={"llm": "openai", "temperature": 0.2},
            ),
            NodeConfigDetail(
                node_type="retrieval",
                module_type="bm25",
                parameters={"top_k": 10},
            ),
            NodeConfigDetail(
                node_type="generation",
                module_type="openai_llm",
                parameters={"model": "gpt-4", "temperature": 0.0},
            ),
        ]
        report = OptimizationReportResponse(
            optimization_run_id="run-multi",
            total_trials=20,
            best_trial_id=7,
            improvement_rate=8.2,
            meets_improvement_target=True,
            node_configs=nodes,
        )
        assert len(report.node_configs) == 3
        assert report.node_configs[0].node_type == "query_expansion"
        assert report.node_configs[1].node_type == "retrieval"
        assert report.node_configs[2].node_type == "generation"
