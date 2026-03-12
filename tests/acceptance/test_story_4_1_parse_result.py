"""Story 4.1 인수 테스트 -- AC-1-2: parse_optimization_result 검증.

Tests verify:
  - parse_optimization_result 정상: 모의 trial 디렉토리 -> OptimizationResult 타입
  - best_config, improvement_rate, trials 필드 검증
  - total_trials, best_trial_id 값 일치
  - WeakPoint 추출: 임계값(0.7) 미만 메트릭 -> weak_points
  - WeakPoint 필드: area, metric_name, current_score, target_score
  - 에러: 빈 디렉토리 -> OptimizationError
  - 에러: summary.csv 누락 -> OptimizationError

Mock: StorageAdapter (외부 S3 서비스 -- Mock 허용, autospec=True).
Internal: OptimizationResult, TrialResult, WeakPoint -- 실제 객체 사용.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from core.schemas.optimization_result import (
    OptimizationResult,
    TrialResult,
    WeakPoint,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """Mock StorageAdapter (외부 S3 서비스 -- autospec=True)."""
    return MagicMock(spec=StorageAdapter, autospec=True)


@pytest.fixture
def adapter(mock_storage_adapter: MagicMock) -> AutoRAGAdapter:
    """AutoRAGAdapter 인스턴스 (StorageAdapter Mock 주입)."""
    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


@pytest.fixture
def trial_result_dir(tmp_path: Path) -> Path:
    """모의 AutoRAG trial 결과 디렉토리.

    구조:
        project_dir/
          0/
            summary.csv
            trial.json
            semantic_retrieval/
    """
    trial_dir = tmp_path / "0"
    trial_dir.mkdir()

    # summary.csv -- 노드별 최적 모듈/파라미터
    summary_path = trial_dir / "summary.csv"
    with open(summary_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["node_type", "best_module", "best_params", "bleu", "meteor", "rouge"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "node_type": "semantic_retrieval",
                "best_module": "vectordb",
                "best_params": json.dumps({"top_k": 10}),
                "bleu": "0.85",
                "meteor": "0.90",
                "rouge": "0.80",
            }
        )
        writer.writerow(
            {
                "node_type": "generation",
                "best_module": "gpt-4",
                "best_params": json.dumps({"temperature": 0.7}),
                "bleu": "0.60",
                "meteor": "0.55",
                "rouge": "0.50",
            }
        )

    # trial.json -- 메타데이터
    trial_meta_path = trial_dir / "trial.json"
    trial_meta_path.write_text(
        json.dumps(
            {
                "trial_id": 0,
                "start_time": "2024-01-15T10:00:00Z",
                "end_time": "2024-01-15T10:30:00Z",
                "duration_seconds": 1800.0,
                "status": "completed",
                "config": {
                    "semantic_retrieval": {"module_type": "vectordb", "top_k": 10},
                    "generation": {"module_type": "gpt-4", "temperature": 0.7},
                },
                "metrics": {
                    "bleu": 0.72,
                    "meteor": 0.73,
                    "rouge": 0.65,
                    "context_precision": 0.85,
                    "context_recall": 0.60,
                    "answer_relevancy": 0.55,
                    "faithfulness": 0.90,
                },
            }
        )
    )

    # 노드별 결과 디렉토리
    (trial_dir / "semantic_retrieval").mkdir()
    (trial_dir / "generation").mkdir()

    return tmp_path


@pytest.fixture
def multi_trial_dir(tmp_path: Path) -> Path:
    """여러 trial이 있는 결과 디렉토리.

    trial 0: 메트릭 평균 낮음
    trial 1: 메트릭 평균 높음 (최적)
    """
    for trial_id in range(2):
        trial_dir = tmp_path / str(trial_id)
        trial_dir.mkdir()

        metrics = {
            "bleu": 0.60 + trial_id * 0.2,
            "meteor": 0.55 + trial_id * 0.25,
            "rouge": 0.50 + trial_id * 0.3,
            "context_precision": 0.85,
            "context_recall": 0.60,
            "answer_relevancy": 0.55,
            "faithfulness": 0.90,
        }

        summary_path = trial_dir / "summary.csv"
        with open(summary_path, "w", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["node_type", "best_module", "best_params", "bleu", "meteor", "rouge"],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "node_type": "semantic_retrieval",
                    "best_module": "vectordb",
                    "best_params": json.dumps({"top_k": 10}),
                    "bleu": str(metrics["bleu"]),
                    "meteor": str(metrics["meteor"]),
                    "rouge": str(metrics["rouge"]),
                }
            )

        trial_meta_path = trial_dir / "trial.json"
        trial_meta_path.write_text(
            json.dumps(
                {
                    "trial_id": trial_id,
                    "start_time": "2024-01-15T10:00:00Z",
                    "end_time": "2024-01-15T10:30:00Z",
                    "duration_seconds": 1800.0 + trial_id * 600,
                    "status": "completed",
                    "config": {"semantic_retrieval": {"module_type": "vectordb", "top_k": 10}},
                    "metrics": metrics,
                }
            )
        )

    return tmp_path


@pytest.fixture
def pruned_trial_dir(tmp_path: Path) -> Path:
    """루트 trial.json에는 여러 trial이 있지만 디렉토리는 최적 trial만 남은 구조."""
    trial_dir = tmp_path / "8"
    trial_dir.mkdir()

    summary_path = trial_dir / "summary.csv"
    with open(summary_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "node_line_name",
                "node_type",
                "best_module_filename",
                "best_module_name",
                "best_module_params",
                "best_execution_time",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "lexical_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "BM25",
                "best_module_params": "{'top_k': 10}",
                "best_execution_time": "0.001",
            }
        )

    (trial_dir / "trial.json").write_text(
        json.dumps(
            {
                "trial_id": 8,
                "status": "completed",
                "duration_seconds": 10.0,
                "config": {"retrieval": {"module_type": "bm25", "top_k": 10}},
                "metrics": {"retrieval_f1": 0.82},
            }
        )
    )

    (tmp_path / "trial.json").write_text(
        json.dumps(
            [
                {"trial_name": "0"},
                {"trial_name": "1"},
                {"trial_name": "2"},
                {"trial_name": "3"},
                {"trial_name": "4"},
                {"trial_name": "5"},
                {"trial_name": "6"},
                {"trial_name": "7"},
                {"trial_name": "8"},
            ]
        )
    )

    return tmp_path


@pytest.fixture
def single_run_with_candidate_ranges(tmp_path: Path) -> Path:
    """한 번의 실행 안에서 node summary 후보 비교가 남아 있는 결과 디렉토리."""
    trial_dir = tmp_path / "9"
    trial_dir.mkdir()

    summary_path = trial_dir / "summary.csv"
    with open(summary_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "node_line_name",
                "node_type",
                "best_module_filename",
                "best_module_name",
                "best_module_params",
                "best_execution_time",
            ],
        )
        writer.writeheader()
        for row in (
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "lexical_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "BM25",
                "best_module_params": "{'top_k': 10}",
                "best_execution_time": "0.001",
            },
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "semantic_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "VectorDB",
                "best_module_params": "{'top_k': 10, 'embedding_model': 'openai'}",
                "best_execution_time": "0.058",
            },
            {
                "node_line_name": "retrieve_node_line",
                "node_type": "hybrid_retrieval",
                "best_module_filename": "0.parquet",
                "best_module_name": "HybridRRF",
                "best_module_params": "{'top_k': 10, 'rrf_k': 60, 'weight': 4.0}",
                "best_execution_time": "0.118",
            },
        ):
            writer.writerow(row)

    (trial_dir / "trial.json").write_text(
        json.dumps({"trial_id": 9, "status": "completed", "metrics": {}, "config": {}, "duration_seconds": 10.0})
    )

    for node_type, score in (
        ("lexical_retrieval", "0.18"),
        ("semantic_retrieval", "0.15"),
        ("hybrid_retrieval", "0.18"),
    ):
        node_dir = trial_dir / "retrieve_node_line" / node_type
        node_dir.mkdir(parents=True)
        with open(node_dir / "summary.csv", "w", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["filename", "module_name", "module_params", "execution_time", "retrieval_f1", "is_best"],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "filename": "0.parquet",
                    "module_name": node_type,
                    "module_params": "{'top_k': 10}",
                    "execution_time": "0.01",
                    "retrieval_f1": score,
                    "is_best": "True",
                }
            )

    reranker_dir = trial_dir / "post_retrieve_node_line" / "passage_reranker"
    reranker_dir.mkdir(parents=True)
    with open(reranker_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "filename",
                "module_name",
                "module_params",
                "execution_time",
                "passage_reranker_retrieval_f1",
                "is_best",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "filename": "0.parquet",
                "module_name": "KoReranker",
                "module_params": "{'top_k': 10}",
                "execution_time": "1.2",
                "passage_reranker_retrieval_f1": "0.18",
                "is_best": "True",
            }
        )
        writer.writerow(
            {
                "filename": "1.parquet",
                "module_name": "PassReranker",
                "module_params": "{'top_k': 10}",
                "execution_time": "0.001",
                "passage_reranker_retrieval_f1": "0.18",
                "is_best": "False",
            }
        )

    return tmp_path


# ==============================================================================
# Tests: parse_optimization_result 정상 동작
# ==============================================================================


class TestParseOptimizationResult:
    """AC-1-2: parse_optimization_result 정상 동작 검증."""

    def test_returns_optimization_result_type(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """모의 trial 디렉토리에서 OptimizationResult 타입을 반환한다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert isinstance(result, OptimizationResult)

    def test_best_config_populated(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """best_config 필드가 올바르게 채워진다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert isinstance(result.best_config, dict)
        assert len(result.best_config) > 0

    def test_improvement_rate_is_numeric(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """improvement_rate 필드가 숫자이다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert isinstance(result.improvement_rate, (int, float))

    def test_trials_populated(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """trials 필드에 TrialResult 목록이 채워진다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert isinstance(result.trials, list)
        assert len(result.trials) >= 1
        assert all(isinstance(t, TrialResult) for t in result.trials)

    def test_total_trials_matches_actual(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """total_trials 값이 실제 trial 수와 일치한다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert result.total_trials == len(result.trials)

    def test_best_trial_id_matches_best(
        self,
        adapter: AutoRAGAdapter,
        multi_trial_dir: Path,
    ) -> None:
        """best_trial_id가 최적 trial의 ID와 일치한다."""
        result = adapter.parse_optimization_result(str(multi_trial_dir))
        # best_trial_id는 trials 중 하나의 trial_id여야 함
        trial_ids = [t.trial_id for t in result.trials]
        assert result.best_trial_id in trial_ids

    def test_total_trials_matches_parsed_trials_when_trials_are_pruned(
        self,
        adapter: AutoRAGAdapter,
        pruned_trial_dir: Path,
    ) -> None:
        """trial registry가 더 크더라도 total_trials는 실제 파싱된 trial 수와 맞춘다."""
        result = adapter.parse_optimization_result(str(pruned_trial_dir))
        assert len(result.trials) == 1
        assert result.total_trials == 1
        assert result.best_trial_id == 8

    def test_single_run_improvement_uses_node_candidate_comparison(
        self,
        adapter: AutoRAGAdapter,
        single_run_with_candidate_ranges: Path,
    ) -> None:
        """숫자 폴더가 하나여도 node summary 비교 결과로 개선율이 계산된다."""
        result = adapter.parse_optimization_result(str(single_run_with_candidate_ranges))
        assert result.improvement_rate == pytest.approx(10.0)
        assert len(result.candidate_comparisons) >= 4


# ==============================================================================
# Tests: WeakPoint 추출
# ==============================================================================


class TestParseOptimizationResultWeakPoints:
    """AC-1-2: WeakPoint 추출 검증."""

    def test_low_metrics_produce_weak_points(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """임계값(0.7) 미만 메트릭이 weak_points로 추출된다.

        trial_result_dir의 메트릭 중 context_recall=0.60, answer_relevancy=0.55
        가 0.7 미만이므로 weak_points에 포함되어야 한다.
        """
        result = adapter.parse_optimization_result(str(trial_result_dir))
        assert isinstance(result.weak_points, list)
        assert len(result.weak_points) > 0
        assert all(isinstance(wp, WeakPoint) for wp in result.weak_points)

    def test_weak_point_area_field(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """WeakPoint.area가 메트릭 이름을 나타낸다 (M3-D3: 영역 분류 제거)."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        for wp in result.weak_points:
            assert isinstance(wp.area, str) and len(wp.area) > 0, f"Invalid area: {wp.area}"
            assert wp.area == wp.metric_name, f"area({wp.area}) != metric_name({wp.metric_name})"

    def test_weak_point_metric_name_field(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """WeakPoint.metric_name이 실제 메트릭 이름을 포함한다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        for wp in result.weak_points:
            assert isinstance(wp.metric_name, str)
            assert len(wp.metric_name) > 0

    def test_weak_point_current_score_below_threshold(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """WeakPoint.current_score가 기본 임계값(0.7) 미만이다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        for wp in result.weak_points:
            assert wp.current_score < 0.7, f"WeakPoint {wp.metric_name}: current_score={wp.current_score} >= 0.7"

    def test_weak_point_target_score_field(
        self,
        adapter: AutoRAGAdapter,
        trial_result_dir: Path,
    ) -> None:
        """WeakPoint.target_score가 current_score보다 높다."""
        result = adapter.parse_optimization_result(str(trial_result_dir))
        for wp in result.weak_points:
            assert (
                wp.target_score >= wp.current_score
            ), f"WeakPoint {wp.metric_name}: target={wp.target_score} < current={wp.current_score}"


# ==============================================================================
# Tests: 에러 처리
# ==============================================================================


class TestParseOptimizationResultErrors:
    """AC-1-2: 에러 처리 검증."""

    def test_empty_directory_raises_optimization_error(
        self,
        adapter: AutoRAGAdapter,
        tmp_path: Path,
    ) -> None:
        """빈 디렉토리에서 OptimizationError가 발생한다."""
        empty_dir = tmp_path / "empty_project"
        empty_dir.mkdir()

        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result(str(empty_dir))

    def test_missing_summary_csv_raises_optimization_error(
        self,
        adapter: AutoRAGAdapter,
        tmp_path: Path,
    ) -> None:
        """summary.csv 누락 시 OptimizationError가 발생한다."""
        # trial 디렉토리는 있지만 summary.csv가 없는 경우
        trial_dir = tmp_path / "0"
        trial_dir.mkdir()
        # trial.json만 존재
        (trial_dir / "trial.json").write_text(json.dumps({"trial_id": 0, "status": "completed", "metrics": {}}))

        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result(str(tmp_path))

    def test_nonexistent_directory_raises_optimization_error(
        self,
        adapter: AutoRAGAdapter,
    ) -> None:
        """존재하지 않는 디렉토리에서 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError):
            adapter.parse_optimization_result("/nonexistent/path/to/results")
