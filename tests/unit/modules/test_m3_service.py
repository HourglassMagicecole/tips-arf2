"""M3Service 단위 테스트.

Task 5: M3Service.analyze_targets 검증 + DI 배선 검증.

Mock: AutoRAGAdapter, StorageAdapter (외부 서비스 -- autospec=True).
Internal: M3Analyzer, M3Service, EvaluationResult -- 실제 객체.
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service


@pytest.fixture
def mock_autorag() -> MagicMock:
    """Mock AutoRAGAdapter (autospec)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def mock_storage() -> MagicMock:
    """Mock StorageAdapter (autospec)."""
    return create_autospec(StorageAdapter, instance=True)


@pytest.fixture
def real_analyzer() -> M3Analyzer:
    """실제 M3Analyzer (내부 모듈 -- 실제 객체 사용)."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def service(
    mock_autorag: MagicMock,
    mock_storage: MagicMock,
    real_analyzer: M3Analyzer,
) -> M3Service:
    """M3Service with DI."""
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=real_analyzer,
    )


@pytest.fixture
def low_retrieval_result() -> EvaluationResult:
    """EvaluationResult with low retrieval metrics."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="Some response",
        metrics=MetricScores(
            context_precision=0.4,
            context_recall=0.3,
            answer_relevancy=0.85,
            faithfulness=0.90,
        ),
        pass_status=False,
        latency_ms=150.0,
    )


class TestAnalyzeTargets:
    """Task 5: M3Service.analyze_targets 검증."""

    def test_delegates_to_analyzer(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """M3Analyzer.identify_optimization_targets에 위임한다."""
        result = service.analyze_targets([low_retrieval_result])
        assert isinstance(result, tuple)
        assert len(result) == 2
        weak_points, suggestions = result
        assert isinstance(weak_points, list)
        assert isinstance(suggestions, list)
        assert len(weak_points) > 0

    def test_returns_correct_types(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """(list[WeakPoint], list[SuggestedTestCase]) 타입 반환."""
        weak_points, suggestions = service.analyze_targets([low_retrieval_result])
        assert all(isinstance(wp, WeakPoint) for wp in weak_points)
        assert all(isinstance(s, SuggestedTestCase) for s in suggestions)

    def test_passes_threshold(
        self,
        service: M3Service,
        low_retrieval_result: EvaluationResult,
    ) -> None:
        """threshold 파라미터를 전달한다."""
        weak_low, _ = service.analyze_targets([low_retrieval_result], threshold=0.3)
        weak_high, _ = service.analyze_targets([low_retrieval_result], threshold=0.9)
        assert len(weak_high) >= len(weak_low)


class TestM3ServiceDI:
    """Task 5: M3Service DI 배선 검증."""

    def test_requires_all_dependencies(
        self,
        mock_autorag: MagicMock,
        mock_storage: MagicMock,
        real_analyzer: M3Analyzer,
    ) -> None:
        """모든 의존성 주입 시 생성 성공."""
        service = M3Service(
            autorag_adapter=mock_autorag,
            storage_adapter=mock_storage,
            analyzer=real_analyzer,
        )
        assert service is not None

    def test_without_dependencies_fails(self) -> None:
        """DI 없이 생성 실패."""
        with pytest.raises(TypeError):
            M3Service()  # type: ignore[call-arg]
