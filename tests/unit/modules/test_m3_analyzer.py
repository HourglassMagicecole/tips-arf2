"""M3Analyzer 단위 테스트.

Task 4: identify_optimization_targets 검증.

Mock: 없음 (M3Analyzer는 내부 모듈 -- 실제 객체 사용).
Internal: EvaluationResult, MetricScores, WeakPoint, SuggestedTestCase, M3Analyzer.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import SuggestedTestCase
from modules.m3.analyzer import M3Analyzer


@pytest.fixture
def analyzer() -> M3Analyzer:
    """M3Analyzer with default threshold (0.7)."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def low_retrieval_result() -> EvaluationResult:
    """EvaluationResult with low retrieval metrics."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Some response",
        metrics=MetricScores(
            context_precision=0.4,
            context_recall=0.3,
            context_f1=0.35,
            ndcg=0.5,
            answer_relevancy=0.85,
            faithfulness=0.90,
        ),
        pass_status=False,
        latency_ms=150.0,
    )


@pytest.fixture
def low_generation_result() -> EvaluationResult:
    """EvaluationResult with low generation metrics."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Some response",
        metrics=MetricScores(
            context_precision=0.85,
            context_recall=0.80,
            answer_relevancy=0.25,
            faithfulness=0.45,
        ),
        pass_status=False,
        latency_ms=200.0,
    )


@pytest.fixture
def all_good_result() -> EvaluationResult:
    """EvaluationResult with all metrics above threshold."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Good response",
        metrics=MetricScores(
            context_precision=0.85,
            context_recall=0.80,
            context_f1=0.82,
            ndcg=0.75,
            answer_relevancy=0.90,
            faithfulness=0.88,
        ),
        pass_status=True,
        latency_ms=100.0,
    )


class TestIdentifyOptimizationTargets:
    """Task 4: identify_optimization_targets 단위 테스트."""

    def test_returns_tuple(
        self, analyzer: M3Analyzer, low_retrieval_result: EvaluationResult
    ) -> None:
        """(list[WeakPoint], list[SuggestedTestCase]) 튜플을 반환한다."""
        result = analyzer.identify_optimization_targets([low_retrieval_result])
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_retrieval_weakpoints_identified(
        self, analyzer: M3Analyzer, low_retrieval_result: EvaluationResult
    ) -> None:
        """Retrieval 메트릭 약점이 식별된다."""
        weak_points, _ = analyzer.identify_optimization_targets([low_retrieval_result])
        retrieval_wps = [wp for wp in weak_points if wp.area == "retrieval"]
        assert len(retrieval_wps) >= 1
        metric_names = {wp.metric_name for wp in retrieval_wps}
        assert "context_precision" in metric_names or "context_recall" in metric_names

    def test_generation_weakpoints_identified(
        self, analyzer: M3Analyzer, low_generation_result: EvaluationResult
    ) -> None:
        """Generation 메트릭 약점이 식별된다."""
        weak_points, _ = analyzer.identify_optimization_targets([low_generation_result])
        gen_wps = [wp for wp in weak_points if wp.area == "generation"]
        assert len(gen_wps) >= 1

    def test_empty_input_returns_empty(self, analyzer: M3Analyzer) -> None:
        """빈 리스트 -> 빈 결과."""
        weak_points, suggestions = analyzer.identify_optimization_targets([])
        assert weak_points == []
        assert suggestions == []

    def test_all_good_returns_empty(
        self, analyzer: M3Analyzer, all_good_result: EvaluationResult
    ) -> None:
        """모든 메트릭 양호 -> 빈 결과."""
        weak_points, suggestions = analyzer.identify_optimization_targets([all_good_result])
        assert weak_points == []
        assert suggestions == []

    def test_custom_threshold_at_call(
        self, analyzer: M3Analyzer, low_retrieval_result: EvaluationResult
    ) -> None:
        """호출 시 threshold 오버라이드."""
        # threshold=0.3이면 context_recall=0.3 경계값이므로 약점이 줄어야
        weak_low, _ = analyzer.identify_optimization_targets(
            [low_retrieval_result], threshold=0.3
        )
        weak_high, _ = analyzer.identify_optimization_targets(
            [low_retrieval_result], threshold=0.9
        )
        assert len(weak_high) >= len(weak_low)


class TestSuggestedTestCasePriority:
    """Task 4: SuggestedTestCase priority 할당 검증."""

    def test_high_priority_for_very_low(
        self, analyzer: M3Analyzer, low_generation_result: EvaluationResult
    ) -> None:
        """0.3 미만 -> high priority."""
        _, suggestions = analyzer.identify_optimization_targets([low_generation_result])
        priorities = {s.priority for s in suggestions}
        assert "high" in priorities

    def test_medium_priority(
        self, analyzer: M3Analyzer, low_generation_result: EvaluationResult
    ) -> None:
        """0.3~0.5 -> medium priority."""
        _, suggestions = analyzer.identify_optimization_targets([low_generation_result])
        priorities = {s.priority for s in suggestions}
        assert "medium" in priorities

    def test_suggested_fields_present(
        self, analyzer: M3Analyzer, low_retrieval_result: EvaluationResult
    ) -> None:
        """SuggestedTestCase가 필수 필드를 갖는다."""
        _, suggestions = analyzer.identify_optimization_targets([low_retrieval_result])
        assert len(suggestions) > 0
        for s in suggestions:
            assert isinstance(s, SuggestedTestCase)
            assert s.test_type
            assert s.focus_area
            assert s.description
            assert s.priority in ("high", "medium", "low")
