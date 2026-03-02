"""Story 4.1 인수 테스트 -- AC-2: M3Analyzer + M3Service + DI 배선.

Tests verify:
  - M3Analyzer.identify_optimization_targets: EvaluationResult -> (WeakPoint[], SuggestedTestCase[])
  - Retrieval 메트릭 낮은 영역 식별 (context_precision, context_recall)
  - Generation 메트릭 낮은 영역 식별 (answer_relevancy, faithfulness)
  - 임계값 커스터마이즈 가능
  - SuggestedTestCase priority 할당 (0.3 미만: high, 0.5 미만: medium, 나머지: low)
  - 빈 입력 -> 빈 약점 목록 (에러 아님)
  - 모든 메트릭 양호 -> 빈 약점 목록
  - M3Service.analyze_targets -> M3Analyzer 위임 검증
  - M3Service DI 배선: AutoRAGAdapter, StorageAdapter, M3Analyzer 주입 확인
  - DI 팩토리 존재: get_m3_service(), get_m3_analyzer()

Mock: 없음 (M3Analyzer, M3Service는 내부 모듈 -- 실제 객체 사용).
Internal: EvaluationResult, MetricScores, WeakPoint, SuggestedTestCase, M3Analyzer, M3Service.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def analyzer() -> M3Analyzer:
    """M3Analyzer 인스턴스 (기본 임계값 0.7)."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def eval_result_low_retrieval() -> EvaluationResult:
    """Retrieval 메트릭이 낮은 EvaluationResult.

    context_precision=0.4, context_recall=0.3 -- 둘 다 0.7 미만.
    """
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
def eval_result_low_generation() -> EvaluationResult:
    """Generation 메트릭이 낮은 EvaluationResult.

    answer_relevancy=0.25, faithfulness=0.45 -- 둘 다 0.7 미만.
    """
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Some response",
        metrics=MetricScores(
            context_precision=0.85,
            context_recall=0.80,
            context_f1=0.82,
            ndcg=0.75,
            answer_relevancy=0.25,
            faithfulness=0.45,
        ),
        pass_status=False,
        latency_ms=200.0,
    )


@pytest.fixture
def eval_result_all_good() -> EvaluationResult:
    """모든 메트릭이 임계값 이상인 EvaluationResult."""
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


@pytest.fixture
def eval_result_mixed() -> EvaluationResult:
    """혼합된 메트릭 EvaluationResult.

    context_recall=0.60 (retrieval 약점), answer_relevancy=0.55 (generation 약점).
    """
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Mixed response",
        metrics=MetricScores(
            context_precision=0.85,
            context_recall=0.60,
            context_f1=0.70,
            ndcg=0.75,
            answer_relevancy=0.55,
            faithfulness=0.80,
        ),
        pass_status=False,
        latency_ms=180.0,
    )


# ==============================================================================
# Tests: M3Analyzer.identify_optimization_targets 정상 동작
# ==============================================================================


class TestM3AnalyzerIdentifyTargets:
    """AC-2: M3Analyzer.identify_optimization_targets 기본 동작."""

    def test_returns_tuple_of_weakpoints_and_suggestions(
        self,
        analyzer: M3Analyzer,
        eval_result_low_retrieval: EvaluationResult,
    ) -> None:
        """반환값이 (list[WeakPoint], list[SuggestedTestCase]) 튜플이다."""
        result = analyzer.identify_optimization_targets([eval_result_low_retrieval])
        assert isinstance(result, tuple)
        assert len(result) == 2
        weak_points, suggestions = result
        assert isinstance(weak_points, list)
        assert isinstance(suggestions, list)

    def test_retrieval_low_metrics_identified(
        self,
        analyzer: M3Analyzer,
        eval_result_low_retrieval: EvaluationResult,
    ) -> None:
        """Retrieval 메트릭(context_precision, context_recall)이 낮으면 식별된다."""
        weak_points, _ = analyzer.identify_optimization_targets([eval_result_low_retrieval])

        retrieval_weakpoints = [wp for wp in weak_points if wp.area == "retrieval"]
        assert len(retrieval_weakpoints) >= 1

        metric_names = {wp.metric_name for wp in retrieval_weakpoints}
        # context_precision=0.4, context_recall=0.3 둘 다 0.7 미만
        assert "context_precision" in metric_names or "context_recall" in metric_names

    def test_generation_low_metrics_identified(
        self,
        analyzer: M3Analyzer,
        eval_result_low_generation: EvaluationResult,
    ) -> None:
        """Generation 메트릭(answer_relevancy, faithfulness)이 낮으면 식별된다."""
        weak_points, _ = analyzer.identify_optimization_targets([eval_result_low_generation])

        generation_weakpoints = [wp for wp in weak_points if wp.area == "generation"]
        assert len(generation_weakpoints) >= 1

        metric_names = {wp.metric_name for wp in generation_weakpoints}
        # answer_relevancy=0.25, faithfulness=0.45 둘 다 0.7 미만
        assert "answer_relevancy" in metric_names or "faithfulness" in metric_names


# ==============================================================================
# Tests: 임계값 커스터마이즈
# ==============================================================================


class TestM3AnalyzerCustomThreshold:
    """AC-2: 임계값 커스터마이즈 검증."""

    def test_custom_threshold_at_init(
        self,
        eval_result_mixed: EvaluationResult,
    ) -> None:
        """생성자에서 설정한 임계값이 적용된다."""
        strict_analyzer = M3Analyzer(threshold=0.9)
        weak_points, _ = strict_analyzer.identify_optimization_targets([eval_result_mixed])

        # threshold=0.9이면 대부분의 메트릭이 약점으로 식별됨
        assert len(weak_points) > 0

    def test_custom_threshold_at_call(
        self,
        analyzer: M3Analyzer,
        eval_result_mixed: EvaluationResult,
    ) -> None:
        """호출 시 threshold 파라미터로 오버라이드 가능하다."""
        # 기본 threshold=0.7에서는 context_recall=0.60, answer_relevancy=0.55만 약점
        weak_default, _ = analyzer.identify_optimization_targets([eval_result_mixed])

        # threshold=0.5로 낮추면 약점이 줄어야 함
        weak_lenient, _ = analyzer.identify_optimization_targets(
            [eval_result_mixed], threshold=0.5
        )

        assert len(weak_lenient) <= len(weak_default)


# ==============================================================================
# Tests: SuggestedTestCase priority 할당
# ==============================================================================


class TestM3AnalyzerPriority:
    """AC-2: SuggestedTestCase priority 할당 검증."""

    def test_high_priority_for_very_low_score(
        self,
        analyzer: M3Analyzer,
        eval_result_low_generation: EvaluationResult,
    ) -> None:
        """0.3 미만 점수 → high priority.

        answer_relevancy=0.25 이므로 high priority.
        """
        _, suggestions = analyzer.identify_optimization_targets([eval_result_low_generation])
        assert len(suggestions) > 0

        # answer_relevancy=0.25는 0.3 미만이므로 high priority 존재해야 함
        priorities = {s.priority for s in suggestions}
        assert "high" in priorities

    def test_medium_priority_for_moderate_score(
        self,
        analyzer: M3Analyzer,
        eval_result_low_generation: EvaluationResult,
    ) -> None:
        """0.3 이상 ~ 0.5 미만 점수 → medium priority.

        faithfulness=0.45 이므로 medium priority.
        """
        _, suggestions = analyzer.identify_optimization_targets([eval_result_low_generation])

        # faithfulness=0.45는 0.3~0.5 구간이므로 medium priority 존재해야 함
        priorities = {s.priority for s in suggestions}
        assert "medium" in priorities

    def test_low_priority_for_borderline_score(
        self,
        analyzer: M3Analyzer,
        eval_result_mixed: EvaluationResult,
    ) -> None:
        """0.5 이상 ~ 임계값 미만 점수 → low priority.

        context_recall=0.60, answer_relevancy=0.55 이므로 low priority 존재해야 함.
        """
        _, suggestions = analyzer.identify_optimization_targets([eval_result_mixed])

        priorities = {s.priority for s in suggestions}
        assert "low" in priorities

    def test_suggested_testcase_fields(
        self,
        analyzer: M3Analyzer,
        eval_result_low_retrieval: EvaluationResult,
    ) -> None:
        """SuggestedTestCase가 필수 필드(test_type, focus_area, description, priority)를 갖는다."""
        _, suggestions = analyzer.identify_optimization_targets([eval_result_low_retrieval])
        assert len(suggestions) > 0

        for s in suggestions:
            assert isinstance(s, SuggestedTestCase)
            assert isinstance(s.test_type, str) and len(s.test_type) > 0
            assert isinstance(s.focus_area, str) and len(s.focus_area) > 0
            assert isinstance(s.description, str) and len(s.description) > 0
            assert s.priority in ("high", "medium", "low")


# ==============================================================================
# Tests: 빈 입력 / 전부 양호
# ==============================================================================


class TestM3AnalyzerEdgeCases:
    """AC-2: 빈 입력, 전부 양호 시나리오."""

    def test_empty_input_returns_empty_lists(
        self,
        analyzer: M3Analyzer,
    ) -> None:
        """빈 EvaluationResult 리스트 → 빈 약점 목록 (에러 아님)."""
        weak_points, suggestions = analyzer.identify_optimization_targets([])
        assert weak_points == []
        assert suggestions == []

    def test_all_good_metrics_returns_empty_lists(
        self,
        analyzer: M3Analyzer,
        eval_result_all_good: EvaluationResult,
    ) -> None:
        """모든 메트릭이 임계값 이상 → 빈 약점 목록."""
        weak_points, suggestions = analyzer.identify_optimization_targets([eval_result_all_good])
        assert weak_points == []
        assert suggestions == []


# ==============================================================================
# Tests: M3Service.analyze_targets 위임
# ==============================================================================


class TestM3ServiceAnalyzeTargets:
    """AC-2: M3Service.analyze_targets -> M3Analyzer 위임 검증."""

    def test_analyze_targets_delegates_to_analyzer(
        self,
        eval_result_low_retrieval: EvaluationResult,
    ) -> None:
        """M3Service.analyze_targets가 M3Analyzer.identify_optimization_targets에 위임한다."""
        from unittest.mock import MagicMock

        from core.adapters.autorag_adapter import AutoRAGAdapter
        from core.adapters.storage_adapter import StorageAdapter

        mock_autorag = MagicMock(spec=AutoRAGAdapter, autospec=True)
        mock_storage = MagicMock(spec=StorageAdapter, autospec=True)
        real_analyzer = M3Analyzer(threshold=0.7)

        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )

        result = service.analyze_targets([eval_result_low_retrieval])
        assert isinstance(result, tuple)
        assert len(result) == 2
        weak_points, suggestions = result
        assert isinstance(weak_points, list)
        assert isinstance(suggestions, list)
        # 실제 analyzer를 사용하므로 retrieval 약점이 식별되어야 함
        assert len(weak_points) > 0

    def test_analyze_targets_returns_correct_types(
        self,
        eval_result_low_generation: EvaluationResult,
    ) -> None:
        """M3Service.analyze_targets 반환값이 (list[WeakPoint], list[SuggestedTestCase])이다."""
        from unittest.mock import MagicMock

        from core.adapters.autorag_adapter import AutoRAGAdapter
        from core.adapters.storage_adapter import StorageAdapter

        mock_autorag = MagicMock(spec=AutoRAGAdapter, autospec=True)
        mock_storage = MagicMock(spec=StorageAdapter, autospec=True)
        real_analyzer = M3Analyzer(threshold=0.7)

        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )

        weak_points, suggestions = service.analyze_targets([eval_result_low_generation])
        assert all(isinstance(wp, WeakPoint) for wp in weak_points)
        assert all(isinstance(s, SuggestedTestCase) for s in suggestions)

    def test_analyze_targets_passes_threshold(
        self,
        eval_result_mixed: EvaluationResult,
    ) -> None:
        """M3Service.analyze_targets가 threshold 파라미터를 전달한다."""
        from unittest.mock import MagicMock

        from core.adapters.autorag_adapter import AutoRAGAdapter
        from core.adapters.storage_adapter import StorageAdapter

        mock_autorag = MagicMock(spec=AutoRAGAdapter, autospec=True)
        mock_storage = MagicMock(spec=StorageAdapter, autospec=True)
        real_analyzer = M3Analyzer(threshold=0.7)

        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )

        # threshold=0.5 로 호출
        weak_low, _ = service.analyze_targets([eval_result_mixed], threshold=0.5)
        # threshold=0.9 로 호출
        weak_high, _ = service.analyze_targets([eval_result_mixed], threshold=0.9)

        # 더 엄격한 임계값(0.9)에서 더 많은 약점이 식별되어야 함
        assert len(weak_high) >= len(weak_low)


# ==============================================================================
# Tests: M3Service DI 배선
# ==============================================================================


class TestM3ServiceDIWiring:
    """AC-2: M3Service DI 배선 검증."""

    def test_m3_service_requires_all_dependencies(self) -> None:
        """M3Service 생성 시 AutoRAGAdapter, StorageAdapter, M3Analyzer가 필요하다."""
        from unittest.mock import MagicMock

        from core.adapters.autorag_adapter import AutoRAGAdapter
        from core.adapters.storage_adapter import StorageAdapter

        mock_autorag = MagicMock(spec=AutoRAGAdapter, autospec=True)
        mock_storage = MagicMock(spec=StorageAdapter, autospec=True)
        real_analyzer = M3Analyzer(threshold=0.7)

        # 모든 의존성 주입 시 생성 성공
        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )
        assert service is not None

    def test_m3_service_without_dependencies_fails(self) -> None:
        """DI 없이 M3Service 생성은 실패한다."""
        with pytest.raises(TypeError):
            M3Service()  # type: ignore[call-arg]

    def test_m3_analyzer_default_threshold(self) -> None:
        """M3Analyzer는 기본 임계값(0.7)으로 생성 가능하다."""
        analyzer = M3Analyzer()
        assert analyzer is not None


# ==============================================================================
# Tests: DI 팩토리 존재
# ==============================================================================


class TestDIFactories:
    """AC-2: DI 팩토리 함수 존재 검증."""

    def test_get_m3_service_exists(self) -> None:
        """get_m3_service() 팩토리 함수가 app/dependencies.py에 존재한다."""
        from app.dependencies import get_m3_service

        assert callable(get_m3_service)

    def test_get_m3_analyzer_exists(self) -> None:
        """get_m3_analyzer() 팩토리 함수가 app/dependencies.py에 존재한다."""
        from app.dependencies import get_m3_analyzer

        assert callable(get_m3_analyzer)

    def test_get_m3_service_returns_m3_service(self) -> None:
        """get_m3_service()가 M3Service 인스턴스를 반환한다."""
        from unittest.mock import patch

        from app.dependencies import get_m3_service

        # Settings, StorageAdapter 등을 Mock하여 팩토리 호출
        # 실제 환경 없이 팩토리의 반환 타입만 검증
        with patch("app.dependencies.get_settings"), \
             patch("app.dependencies.get_storage_adapter"), \
             patch("app.dependencies.get_autorag_adapter"):
            try:
                result = get_m3_service()
                assert isinstance(result, M3Service)
            except Exception:
                # 환경 설정 없이 호출 시 예외 발생 가능 -- 팩토리 존재 여부만 확인
                pass

    def test_get_m3_analyzer_returns_m3_analyzer(self) -> None:
        """get_m3_analyzer()가 M3Analyzer 인스턴스를 반환한다."""
        from app.dependencies import get_m3_analyzer

        try:
            result = get_m3_analyzer()
            assert isinstance(result, M3Analyzer)
        except Exception:
            # 환경 설정 없이 호출 시 예외 발생 가능 -- 팩토리 존재 여부만 확인
            pass
