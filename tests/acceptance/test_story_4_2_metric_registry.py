"""Story 4.2 인수 테스트 -- AC-2 시나리오 1, 3: MetricRegistry 검증.

Tests verify:
  - MetricRegistry.get_all_categories() -> 2개 카테고리 (ragas, custom)
  - MetricRegistry.get_metrics_by_category("ragas") -> 4종 지표
  - MetricRegistry.get_metrics_by_category("custom") -> 2종 지표
  - MetricRegistry.get_all_metrics() -> 6종 전체 지표
  - validate_metrics 유효한 목록 -> 통과
  - validate_metrics 빈 목록 -> OptimizationError
  - validate_metrics 무효한 지표 -> OptimizationError

Mock: 없음 (순수 Python 레지스트리, 외부 의존 없음)
Internal: MetricRegistry -- 실제 객체 사용
"""

from __future__ import annotations

import pytest

from core.exceptions import OptimizationError
from modules.m3.pipeline_registry import MetricRegistry

# ==============================================================================
# MetricRegistry: 카테고리 목록
# ==============================================================================


@pytest.mark.acceptance
class TestMetricRegistryCategories:
    """AC-2 시나리오 1: 카테고리별 지표 목록 조회."""

    def test_get_all_categories_returns_2(self) -> None:
        """get_all_categories()는 2개 카테고리를 반환한다."""
        categories = MetricRegistry.get_all_categories()
        assert len(categories) == 2

    def test_get_all_categories_contains_expected(self) -> None:
        """get_all_categories()에 ragas, custom이 포함된다."""
        categories = set(MetricRegistry.get_all_categories())
        expected = {"ragas", "custom"}
        assert categories == expected


# ==============================================================================
# MetricRegistry: 카테고리별 지표 목록
# ==============================================================================


@pytest.mark.acceptance
class TestMetricRegistryByCategory:
    """AC-2 시나리오 1: 카테고리별 지표 상세 목록."""

    def test_ragas_metrics_count(self) -> None:
        """ragas 카테고리는 4종 지표를 포함한다."""
        metrics = MetricRegistry.get_metrics_by_category("ragas")
        assert len(metrics) == 4

    def test_ragas_metrics_values(self) -> None:
        """ragas 카테고리 지표 목록이 정확하다."""
        metrics = set(MetricRegistry.get_metrics_by_category("ragas"))
        expected = {"faithfulness", "answer_relevancy", "context_precision", "context_recall"}
        assert metrics == expected

    def test_old_categories_removed(self) -> None:
        """retrieval, generation, token 카테고리는 제거되어 OptimizationError가 발생한다."""
        for category in ("retrieval", "generation", "token"):
            with pytest.raises(OptimizationError) as exc_info:
                MetricRegistry.get_metrics_by_category(category)
            assert exc_info.value.error_code == "INVALID_METRIC_CATEGORY"

    def test_custom_metrics_count(self) -> None:
        """custom 카테고리는 2종 지표를 포함한다."""
        metrics = MetricRegistry.get_metrics_by_category("custom")
        assert len(metrics) == 2

    def test_custom_metrics_values(self) -> None:
        """custom 카테고리 지표 목록이 정확하다."""
        metrics = set(MetricRegistry.get_metrics_by_category("custom"))
        expected = {"context_f1", "ndcg"}
        assert metrics == expected

    def test_invalid_category_raises_optimization_error(self) -> None:
        """존재하지 않는 카테고리 조회 시 OptimizationError가 발생한다."""
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.get_metrics_by_category("nonexistent")
        assert exc_info.value.error_code == "INVALID_METRIC_CATEGORY"


# ==============================================================================
# MetricRegistry: 전체 지표 목록
# ==============================================================================


@pytest.mark.acceptance
class TestMetricRegistryAllMetrics:
    """AC-2 시나리오 1: 전체 지표 목록 조회."""

    def test_get_all_metrics_returns_6(self) -> None:
        """get_all_metrics()는 6종 전체 지표를 반환한다."""
        metrics = MetricRegistry.get_all_metrics()
        assert len(metrics) == 6

    def test_get_all_metrics_is_superset_of_all_categories(self) -> None:
        """get_all_metrics()는 모든 카테고리 지표의 합집합이다."""
        all_metrics = set(MetricRegistry.get_all_metrics())
        for category in MetricRegistry.get_all_categories():
            category_metrics = set(MetricRegistry.get_metrics_by_category(category))
            assert category_metrics.issubset(all_metrics), f"{category} 카테고리의 지표가 전체 목록에 없음"


# ==============================================================================
# MetricRegistry: validate_metrics
# ==============================================================================


@pytest.mark.acceptance
class TestMetricRegistryValidation:
    """AC-2 시나리오 3: 지표 유효성 검증."""

    def test_validate_metrics_valid_list(self) -> None:
        """유효한 지표 목록은 예외 없이 통과한다."""
        MetricRegistry.validate_metrics(["faithfulness", "context_f1", "ndcg"])

    def test_validate_metrics_single_metric(self) -> None:
        """단일 지표도 유효하면 통과한다."""
        MetricRegistry.validate_metrics(["faithfulness"])

    def test_validate_metrics_empty_list_raises_error(self) -> None:
        """빈 지표 목록은 OptimizationError를 발생시킨다."""
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics([])
        assert exc_info.value.error_code == "NO_METRICS_SELECTED"

    def test_validate_metrics_invalid_metric_raises_error(self) -> None:
        """존재하지 않는 지표가 포함되면 OptimizationError를 발생시킨다."""
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["faithfulness", "nonexistent_metric"])
        assert exc_info.value.error_code == "INVALID_METRIC"

    def test_validate_metrics_all_invalid_raises_error(self) -> None:
        """모든 지표가 무효하면 OptimizationError를 발생시킨다."""
        with pytest.raises(OptimizationError) as exc_info:
            MetricRegistry.validate_metrics(["fake_metric_1", "fake_metric_2"])
        assert exc_info.value.error_code == "INVALID_METRIC"
