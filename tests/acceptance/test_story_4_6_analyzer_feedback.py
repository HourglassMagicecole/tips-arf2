"""Story 4.6 인수 테스트 -- AC-1: M3Analyzer 약점 분석 기존 구현 확인.

M3Analyzer.identify_optimization_targets()가 WeakPoint, SuggestedTestCase를
정확히 반환하는지 확인한다. M3Analyzer는 Story 4.4에서 이미 구현되어 있으므로
일부 테스트는 PASS 상태일 수 있다.

Tests verify:
  - 임계값 미만 메트릭 → WeakPoint 추출
  - WeakPoint 필드: area, metric_name, current_score, target_score, description
  - SuggestedTestCase 필드: test_type, focus_area, description, priority
  - 모든 메트릭 임계값 이상 → 빈 리스트 반환
  - 빈 결과 입력 → 빈 리스트 반환
  - 우선순위 로직: score < 0.3 → high, 0.3~0.5 → medium, 0.5+ → low

Mock: 없음 (M3Analyzer, WeakPoint, SuggestedTestCase 모두 내부 객체)
Internal: M3Analyzer, EvaluationResult, MetricScores, WeakPoint, SuggestedTestCase
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def analyzer() -> M3Analyzer:
    """기본 임계값(0.7)의 M3Analyzer 인스턴스."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def low_score_results() -> list[EvaluationResult]:
    """임계값 미만 메트릭을 포함하는 EvaluationResult 리스트.

    context_precision=0.45, context_recall=0.35 → 임계값(0.7) 미만
    answer_relevancy=0.80, faithfulness=0.85 → 임계값 이상
    """
    return [
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="Low score response",
            metrics=MetricScores(
                context_precision=0.45,
                context_recall=0.35,
                answer_relevancy=0.80,
                faithfulness=0.85,
            ),
            pass_status=False,
            failure_reason="Low retrieval metrics",
            latency_ms=100.0,
        ),
    ]


@pytest.fixture
def high_score_results() -> list[EvaluationResult]:
    """모든 메트릭이 임계값 이상인 EvaluationResult 리스트."""
    return [
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="High score response",
            metrics=MetricScores(
                context_precision=0.85,
                context_recall=0.80,
                answer_relevancy=0.90,
                faithfulness=0.88,
            ),
            pass_status=True,
            latency_ms=100.0,
        ),
    ]


@pytest.fixture
def very_low_score_results() -> list[EvaluationResult]:
    """매우 낮은 점수(high 우선순위)의 EvaluationResult.

    context_precision=0.15 → score < 0.3 → priority=high
    """
    return [
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="Very low score",
            metrics=MetricScores(
                context_precision=0.15,
                context_recall=0.25,
                answer_relevancy=0.20,
                faithfulness=0.10,
            ),
            pass_status=False,
            failure_reason="All metrics below threshold",
            latency_ms=200.0,
        ),
    ]


@pytest.fixture
def medium_score_results() -> list[EvaluationResult]:
    """중간 점수(medium 우선순위)의 EvaluationResult.

    context_precision=0.40 → 0.3 <= score < 0.5 → priority=medium
    """
    return [
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="Medium score response",
            metrics=MetricScores(
                context_precision=0.40,
                answer_relevancy=0.80,
                faithfulness=0.85,
            ),
            pass_status=False,
            failure_reason="Some metrics below threshold",
            latency_ms=150.0,
        ),
    ]


# ==============================================================================
# AC-1: WeakPoint 추출 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1WeakPointExtraction:
    """AC-1: M3Analyzer가 임계값 미만 메트릭에서 WeakPoint를 추출하는지 확인."""

    def test_below_threshold_metrics_produce_weak_points(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given 임계값 미만 메트릭(context_precision=0.45, context_recall=0.35)
        When identify_optimization_targets 호출하면
        Then WeakPoint가 2개 이상 추출된다.
        """
        weak_points, _ = analyzer.identify_optimization_targets(low_score_results)
        assert len(weak_points) >= 2
        metric_names = {wp.metric_name for wp in weak_points}
        assert "context_precision" in metric_names
        assert "context_recall" in metric_names

    def test_weak_point_has_required_fields(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given 약점이 존재할 때
        When WeakPoint를 확인하면
        Then area, metric_name, current_score, target_score, description 필드가 있다.
        """
        weak_points, _ = analyzer.identify_optimization_targets(low_score_results)
        assert len(weak_points) > 0

        wp = weak_points[0]
        assert isinstance(wp, WeakPoint)
        assert hasattr(wp, "area")
        assert hasattr(wp, "metric_name")
        assert hasattr(wp, "current_score")
        assert hasattr(wp, "target_score")
        assert hasattr(wp, "description")

    def test_weak_point_area_classification(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given retrieval 메트릭이 약점일 때
        When WeakPoint의 area를 확인하면
        Then area가 "retrieval"이다.
        """
        weak_points, _ = analyzer.identify_optimization_targets(low_score_results)
        retrieval_wps = [wp for wp in weak_points if wp.metric_name == "context_precision"]
        assert len(retrieval_wps) > 0
        assert retrieval_wps[0].area == "retrieval"

    def test_weak_point_score_values(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given context_precision=0.45 약점
        When WeakPoint를 확인하면
        Then current_score=0.45, target_score=0.7 (임계값).
        """
        weak_points, _ = analyzer.identify_optimization_targets(low_score_results)
        precision_wp = next(wp for wp in weak_points if wp.metric_name == "context_precision")
        assert precision_wp.current_score == pytest.approx(0.45, abs=0.01)
        assert precision_wp.target_score == pytest.approx(0.7, abs=0.01)

    def test_weak_point_description_not_empty(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given 약점이 존재할 때
        When WeakPoint의 description을 확인하면
        Then 빈 문자열이 아니다.
        """
        weak_points, _ = analyzer.identify_optimization_targets(low_score_results)
        for wp in weak_points:
            assert wp.description
            assert len(wp.description) > 0


# ==============================================================================
# AC-1: SuggestedTestCase 생성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SuggestedTestCaseGeneration:
    """AC-1: M3Analyzer가 WeakPoint에 기반한 SuggestedTestCase를 생성하는지 확인."""

    def test_suggestions_generated_from_weak_points(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given 약점이 존재할 때
        When identify_optimization_targets 호출하면
        Then SuggestedTestCase가 약점 수만큼 생성된다.
        """
        weak_points, suggestions = analyzer.identify_optimization_targets(low_score_results)
        assert len(suggestions) == len(weak_points)
        assert len(suggestions) > 0

    def test_suggested_testcase_has_required_fields(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given SuggestedTestCase가 생성될 때
        When 필드를 확인하면
        Then test_type, focus_area, description, priority 필드가 있다.
        """
        _, suggestions = analyzer.identify_optimization_targets(low_score_results)
        assert len(suggestions) > 0

        stc = suggestions[0]
        assert isinstance(stc, SuggestedTestCase)
        assert hasattr(stc, "test_type")
        assert hasattr(stc, "focus_area")
        assert hasattr(stc, "description")
        assert hasattr(stc, "priority")

    def test_suggested_testcase_focus_area_matches_weak_point(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given retrieval 약점 존재 시
        When SuggestedTestCase를 확인하면
        Then focus_area가 "retrieval"인 제안이 포함된다.
        """
        _, suggestions = analyzer.identify_optimization_targets(low_score_results)
        retrieval_suggestions = [s for s in suggestions if s.focus_area == "retrieval"]
        assert len(retrieval_suggestions) > 0

    def test_suggested_testcase_test_type_format(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given SuggestedTestCase 생성 시
        When test_type을 확인하면
        Then '{area}_optimization' 형식이다.
        """
        _, suggestions = analyzer.identify_optimization_targets(low_score_results)
        for stc in suggestions:
            assert stc.test_type.endswith("_optimization")

    def test_suggested_testcase_description_not_empty(
        self, analyzer: M3Analyzer, low_score_results: list[EvaluationResult]
    ):
        """Given SuggestedTestCase 생성 시
        When description을 확인하면
        Then 빈 문자열이 아니다.
        """
        _, suggestions = analyzer.identify_optimization_targets(low_score_results)
        for stc in suggestions:
            assert stc.description
            assert len(stc.description) > 0


# ==============================================================================
# AC-1: 임계값 이상 → 빈 리스트 반환
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AllAboveThreshold:
    """AC-1: 모든 메트릭이 임계값 이상이면 빈 리스트를 반환한다."""

    def test_all_above_threshold_returns_empty_weak_points(
        self, analyzer: M3Analyzer, high_score_results: list[EvaluationResult]
    ):
        """Given 모든 메트릭이 임계값 이상
        When identify_optimization_targets 호출하면
        Then WeakPoint 빈 리스트 반환.
        """
        weak_points, _ = analyzer.identify_optimization_targets(high_score_results)
        assert weak_points == []

    def test_all_above_threshold_returns_empty_suggestions(
        self, analyzer: M3Analyzer, high_score_results: list[EvaluationResult]
    ):
        """Given 모든 메트릭이 임계값 이상
        When identify_optimization_targets 호출하면
        Then SuggestedTestCase 빈 리스트 반환.
        """
        _, suggestions = analyzer.identify_optimization_targets(high_score_results)
        assert suggestions == []

    def test_empty_results_returns_empty_lists(self, analyzer: M3Analyzer):
        """Given 빈 EvaluationResult 리스트
        When identify_optimization_targets 호출하면
        Then ([], []) 반환.
        """
        weak_points, suggestions = analyzer.identify_optimization_targets([])
        assert weak_points == []
        assert suggestions == []


# ==============================================================================
# AC-1: 우선순위 로직 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PriorityAssignment:
    """AC-1: 점수에 따른 SuggestedTestCase 우선순위 결정 검증."""

    def test_very_low_score_gets_high_priority(
        self, analyzer: M3Analyzer, very_low_score_results: list[EvaluationResult]
    ):
        """Given score < 0.3인 메트릭
        When SuggestedTestCase를 확인하면
        Then priority가 "high"이다.
        """
        _, suggestions = analyzer.identify_optimization_targets(very_low_score_results)
        # score < 0.3인 메트릭이 있으므로 high 우선순위 제안이 있어야 한다
        high_priority = [s for s in suggestions if s.priority == "high"]
        assert len(high_priority) > 0

    def test_medium_score_gets_medium_priority(
        self, analyzer: M3Analyzer, medium_score_results: list[EvaluationResult]
    ):
        """Given 0.3 <= score < 0.5인 메트릭
        When SuggestedTestCase를 확인하면
        Then priority가 "medium"이다.
        """
        _, suggestions = analyzer.identify_optimization_targets(medium_score_results)
        # context_precision=0.40 → 0.3 <= 0.40 < 0.5 → medium
        precision_suggestions = [
            s for s in suggestions if "context_precision" in s.description
        ]
        if precision_suggestions:
            assert precision_suggestions[0].priority == "medium"

    def test_low_score_above_05_gets_low_priority(
        self, analyzer: M3Analyzer
    ):
        """Given 0.5 <= score < 0.7인 메트릭
        When SuggestedTestCase를 확인하면
        Then priority가 "low"이다.
        """
        results = [
            EvaluationResult(
                testcase_id=uuid4(),
                actual_output="Moderate response",
                metrics=MetricScores(
                    context_precision=0.55,
                    answer_relevancy=0.80,
                    faithfulness=0.85,
                ),
                pass_status=False,
                failure_reason="Slightly below threshold",
                latency_ms=120.0,
            ),
        ]
        _, suggestions = analyzer.identify_optimization_targets(results)
        precision_suggestions = [
            s for s in suggestions if "context_precision" in s.description
        ]
        if precision_suggestions:
            assert precision_suggestions[0].priority == "low"

    def test_priority_values_are_valid(
        self, analyzer: M3Analyzer, very_low_score_results: list[EvaluationResult]
    ):
        """Given SuggestedTestCase가 생성될 때
        When priority를 확인하면
        Then "high", "medium", "low" 중 하나이다.
        """
        _, suggestions = analyzer.identify_optimization_targets(very_low_score_results)
        valid_priorities = {"high", "medium", "low"}
        for stc in suggestions:
            assert stc.priority in valid_priorities
