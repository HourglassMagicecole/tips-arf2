"""M3-R5 Regression 테스트 -- RAGAS 기반 최적화 핵심 계약 검증.

목표:
    M3-D1~D5에서 완료된 RAGAS 기반 리디자인의 핵심 계약 6건을 영구 보장한다.
    이 파일의 테스트가 깨지면 리디자인 핵심 원칙이 위반된 것이다.

계약:
    1. 여러 모듈 선택 → 모듈 수만큼 Trial 생성 (AutoRAG pruning 무력화)
    2. 모든 Trial이 RAGAS 메트릭으로 평가됨
    3. 사용자 선택 기준 메트릭(objective_metrics)으로 best Trial 선정
    4. baseline 비교가 M2와 동일한 RAGAS 메트릭으로 수행
    5. 최종 평가에 AutoRAG 내부 메트릭(retrieval_f1, bleu)이 사용되지 않음
    6. 파라미터 입력이 탐색 후보만 지원 (고정값 없음)

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter
    - 내부 로직은 실제 M3Service 사용
"""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.optimization_result import OptimizationResult, TrialResult
from modules.m3.analyzer import M3Analyzer
from modules.m3.pipeline_registry import MetricRegistry
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.service import M3Service

# ---------------------------------------------------------------------------
# AutoRAG 내부 메트릭 집합 (이 메트릭들이 최종 평가에 사용되면 계약 위반)
# ---------------------------------------------------------------------------

AUTORAG_INTERNAL_METRICS = {
    "retrieval_f1",
    "retrieval_precision",
    "retrieval_recall",
    "bleu",
    "meteor",
    "rouge",
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_single_trial_result(
    *,
    module_config: dict,
    metrics: dict[str, float],
) -> OptimizationResult:
    """단일 조합 AutoRAG 실행 결과를 생성하는 헬퍼."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config=module_config,
        improvement_rate=0.0,
        trials=[
            TrialResult(
                trial_id=0,
                config=module_config,
                metrics=metrics,
                duration_seconds=10.0,
                status="completed",
            )
        ],
        weak_points=[],
        total_trials=1,
        best_trial_id=0,
    )


@pytest.fixture
def real_m3_service() -> M3Service:
    """외부 의존성만 Mock한 실제 M3Service."""
    mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.default_bucket = "tips-arf2"
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


@pytest.fixture
def mock_autorag(real_m3_service: M3Service) -> MagicMock:
    """서비스에 주입된 Mock AutoRAGAdapter."""
    return real_m3_service._autorag_adapter  # type: ignore[return-value]


@pytest.fixture
def multi_module_request() -> PipelineConfigRequest:
    """retrieval 후보 3개를 포함한 다중 모듈 요청."""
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


# ---------------------------------------------------------------------------
# Regression 계약 테스트
# ---------------------------------------------------------------------------


@pytest.mark.acceptance
class TestR5RagasOptimizationContract:
    """M3-R5: RAGAS 기반 최적화 핵심 계약 6건 검증."""

    def test_multiple_modules_produce_multiple_trials(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        multi_module_request: PipelineConfigRequest,
    ) -> None:
        """계약 1: 여러 모듈 선택 시 모듈 수만큼 Trial 생성."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            module_config={"retrieval": {"module_type": "bm25", "top_k": 10}},
            metrics={"faithfulness": 0.70, "context_precision": 0.65},
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=multi_module_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        # 조합 수만큼 AutoRAG가 개별 호출되어야 한다
        assert mock_autorag.run_optimization.call_count >= 2
        assert len(result.trials) == mock_autorag.run_optimization.call_count
        assert result.total_trials == len(result.trials)

    def test_all_trials_evaluated_with_ragas(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        multi_module_request: PipelineConfigRequest,
    ) -> None:
        """계약 2: 모든 Trial metrics에 RAGAS 키가 포함된다."""
        ragas_metrics = {"faithfulness": 0.80, "context_precision": 0.75}
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _make_single_trial_result(
            module_config={"retrieval": {"module_type": "bm25"}},
            metrics=ragas_metrics,
        )
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=multi_module_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        for trial in result.trials:
            assert "faithfulness" in trial.metrics
            assert "context_precision" in trial.metrics

    def test_best_trial_selected_by_objective_metric(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
    ) -> None:
        """계약 3: objective_metric으로 best Trial이 선정된다."""
        request = PipelineConfigRequest(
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
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        # bm25: 낮은 점수, vectordb: 높은 점수
        result_bm25 = _make_single_trial_result(
            module_config={"retrieval": {"module_type": "bm25"}},
            metrics={"faithfulness": 0.50, "context_precision": 0.50},
        )
        result_vectordb = _make_single_trial_result(
            module_config={"retrieval": {"module_type": "vectordb"}},
            metrics={"faithfulness": 0.90, "context_precision": 0.85},
        )
        mock_autorag.run_optimization.side_effect = [result_bm25, result_vectordb]
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        # vectordb가 best여야 한다 (trial_id=1)
        assert result.best_trial_id == 1
        assert result.best_config["retrieval"]["module_type"] == "vectordb"

    def test_baseline_comparison_uses_same_ragas_metrics_as_m2(
        self,
    ) -> None:
        """계약 4: baseline 비교가 M2와 동일한 RAGAS 메트릭으로 수행된다."""
        summary = M3Service.calculate_improvement_summary(
            best_trial_metrics={"faithfulness": 0.9, "context_precision": 0.85},
            selected_metrics=["faithfulness", "context_precision"],
            baseline_metrics={"faithfulness": 0.7, "context_precision": 0.65},
        )

        assert summary["improvement_basis"] == "m2_baseline"
        # 비교에 사용된 메트릭이 RAGAS 메트릭이다
        for name in summary["improvement_metric_names"]:
            assert name not in AUTORAG_INTERNAL_METRICS, f"baseline 비교에 AutoRAG 내부 메트릭 '{name}'이 사용됨"
        assert "faithfulness" in summary["improvement_metric_names"]
        assert "context_precision" in summary["improvement_metric_names"]

    def test_no_autorag_internal_metrics_in_evaluation(self) -> None:
        """계약 5: 최종 평가에 AutoRAG 내부 메트릭이 사용되지 않는다.

        MetricRegistry에 등록된 메트릭 중 AutoRAG 내부 메트릭이 없어야 한다.
        """
        all_metrics = MetricRegistry.get_all_metrics()
        for metric in all_metrics:
            assert metric not in AUTORAG_INTERNAL_METRICS, f"MetricRegistry에 AutoRAG 내부 메트릭 '{metric}'이 등록됨"

        # _resolve_baseline_metric_value 소스에도 AutoRAG 내부 메트릭 참조 없어야 한다
        source = inspect.getsource(M3Service._resolve_baseline_metric_value)
        for internal_metric in AUTORAG_INTERNAL_METRICS:
            assert (
                f'"{internal_metric}"' not in source
            ), f"_resolve_baseline_metric_value에 AutoRAG 내부 메트릭 '{internal_metric}' 참조가 있다"

    def test_parameter_search_candidates_only(self) -> None:
        """계약 6: 파라미터 입력이 탐색 후보만 지원 (fixed_value 없음).

        ModuleSelection에 fixed_value 필드가 없어야 한다.
        """
        fields = ModuleSelection.model_fields
        assert "fixed_value" not in fields, (
            "ModuleSelection에 fixed_value 필드가 존재한다. " "파라미터는 탐색 후보(parameters dict)로만 지원해야 한다."
        )
        # parameters 필드는 존재해야 한다
        assert "parameters" in fields, "ModuleSelection에 parameters 필드가 없다"
