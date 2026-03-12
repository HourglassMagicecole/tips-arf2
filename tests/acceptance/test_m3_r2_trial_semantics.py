"""M3-R2 인수 테스트 -- 탐색 엔진 의미 재정렬.

목표:
    - 다중 후보 선택이 서비스 레이어의 wrapper 조합 실행이 아니라
      하나의 AutoRAG 탐색 실행으로 해석되어야 함을 고정
    - total_trials / trials 길이가 실제 탐색 trial 기준으로 집계되어야 함을 고정

Mock 규칙:
    - 외부 서비스만 Mock: AutoRAGAdapter, StorageAdapter
    - 내부 로직은 실제 M3Service 사용
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.optimization_result import OptimizationResult, TrialResult
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.service import M3Service


def _single_autorag_search_result() -> OptimizationResult:
    """하나의 AutoRAG 탐색 실행이 3개 trial을 평가한 결과 fixture."""
    return OptimizationResult(
        evaluation_id=uuid4(),
        best_config={"retrieval": {"module_type": "hybrid_rrf", "top_k": 10, "rrf_k": 60}},
        improvement_rate=0.0,
        trials=[
            TrialResult(
                trial_id=0,
                config={"retrieval": {"module_type": "bm25", "top_k": 10}},
                metrics={"retrieval_f1": 0.61},
                duration_seconds=9.0,
                status="completed",
            ),
            TrialResult(
                trial_id=1,
                config={"retrieval": {"module_type": "vectordb", "top_k": 10}},
                metrics={"retrieval_f1": 0.58},
                duration_seconds=8.5,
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
                metrics={"retrieval_f1": 0.74},
                duration_seconds=10.5,
                status="completed",
            ),
        ],
        weak_points=[],
        total_trials=3,
        best_trial_id=2,
    )


@pytest.fixture
def real_m3_service() -> M3Service:
    """외부 의존성만 Mock한 실제 M3Service."""
    mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
    mock_storage = create_autospec(StorageAdapter, instance=True)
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
def multi_candidate_request() -> PipelineConfigRequest:
    """retrieval 후보 3개를 한 번의 탐색 공간으로 다뤄야 하는 요청."""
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
        metrics=["retrieval_f1"],
        project_dir="/tmp/test_project",
        qa_data_path="s3://tips-arf2/qa.parquet",
        corpus_data_path="s3://tips-arf2/corpus.parquet",
    )


@pytest.mark.acceptance
class TestM3R2TrialSemantics:
    """M3-R2 AC-2~AC-4: 탐색/Trial 의미 정렬."""

    def test_uses_single_autorag_search_for_multi_candidate_request(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        multi_candidate_request: PipelineConfigRequest,
    ) -> None:
        """다중 후보는 서비스 바깥 Cartesian product가 아니라 단일 AutoRAG 탐색으로 전달되어야 한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _single_autorag_search_result()
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        real_m3_service.run_optimization(
            config_request=multi_candidate_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        mock_autorag.create_optimization_yaml.assert_called_once()
        mock_autorag.run_optimization.assert_called_once()

    def test_reports_actual_trial_count_from_single_autorag_search(
        self,
        real_m3_service: M3Service,
        mock_autorag: MagicMock,
        multi_candidate_request: PipelineConfigRequest,
    ) -> None:
        """결과 집계는 wrapper 실행 수가 아니라 실제 AutoRAG 탐색 trial 수를 따라야 한다."""
        mock_autorag.create_optimization_yaml.return_value = "opt/config.yaml"
        mock_autorag.run_optimization.return_value = _single_autorag_search_result()
        mock_autorag.extract_best_config.return_value = "opt/best.yaml"

        result = real_m3_service.run_optimization(
            config_request=multi_candidate_request,
            evaluation_run_id=str(uuid4()),
            experiment_id=str(uuid4()),
        )

        assert result.total_trials == 3
        assert len(result.trials) == 3
        assert result.best_trial_id == 2
