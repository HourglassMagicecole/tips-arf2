"""M2 평가 스키마 + DI 배선 단위 테스트.

Story 3.2 Task 5: MetricCategory, AvailableMetric, MetricSelectionRequest,
EvaluationResponse, AVAILABLE_METRICS 상수, M2Evaluator DI 검증.
"""

from __future__ import annotations

import inspect
from datetime import datetime
from enum import Enum
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

from core.schemas.evaluation_result import MetricScores
from modules.m2.schemas import (
    AVAILABLE_METRICS,
    AvailableMetric,
    EvaluationResponse,
    MetricCategory,
    MetricSelectionRequest,
)

# ==============================================================================
# MetricCategory
# ==============================================================================


class TestMetricCategory:
    """MetricCategory enum 테스트."""

    def test_metric_category_values(self) -> None:
        """RETRIEVAL, GENERATION, SECURITY 3개 값."""
        assert MetricCategory.RETRIEVAL == "retrieval"
        assert MetricCategory.GENERATION == "generation"
        assert MetricCategory.SECURITY == "security"
        assert len(MetricCategory) == 3

    def test_metric_category_is_str_enum(self) -> None:
        """str, Enum 하위 클래스."""
        assert issubclass(MetricCategory, str)
        assert issubclass(MetricCategory, Enum)

    def test_metric_category_from_string(self) -> None:
        """문자열에서 변환."""
        assert MetricCategory("retrieval") == MetricCategory.RETRIEVAL
        assert MetricCategory("generation") == MetricCategory.GENERATION
        assert MetricCategory("security") == MetricCategory.SECURITY


# ==============================================================================
# AvailableMetric
# ==============================================================================


class TestAvailableMetric:
    """AvailableMetric 스키마 테스트."""

    def test_available_metric_valid(self) -> None:
        """모든 필드 정상 생성."""
        metric = AvailableMetric(
            name="test_metric",
            display_name="Test Metric",
            category=MetricCategory.RETRIEVAL,
            source="ragas",
            description="테스트용",
        )
        assert metric.name == "test_metric"
        assert metric.display_name == "Test Metric"
        assert metric.category == MetricCategory.RETRIEVAL
        assert metric.source == "ragas"
        assert metric.description == "테스트용"

    def test_available_metric_is_basemodel(self) -> None:
        """BaseModel 하위 클래스."""
        assert issubclass(AvailableMetric, BaseModel)

    def test_available_metric_required_fields(self) -> None:
        """필수 필드 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            AvailableMetric(name="incomplete")  # type: ignore[call-arg]


# ==============================================================================
# MetricSelectionRequest
# ==============================================================================


class TestMetricSelectionRequest:
    """MetricSelectionRequest 스키마 테스트."""

    def test_metric_selection_valid(self) -> None:
        """suite_id + metric_names 정상."""
        req = MetricSelectionRequest(
            suite_id=uuid4(),
            metric_names=["context_precision", "faithfulness"],
        )
        assert len(req.metric_names) == 2

    def test_metric_selection_empty_metrics(self) -> None:
        """metric_names=[] -> ValidationError (min_length=1)."""
        with pytest.raises(ValidationError):
            MetricSelectionRequest(suite_id=uuid4(), metric_names=[])

    def test_metric_selection_is_basemodel(self) -> None:
        """BaseModel 하위 클래스."""
        assert issubclass(MetricSelectionRequest, BaseModel)


# ==============================================================================
# EvaluationResponse
# ==============================================================================


class TestEvaluationResponse:
    """EvaluationResponse 스키마 테스트."""

    def test_evaluation_response_valid(self) -> None:
        """모든 필드 정상 생성."""
        resp = EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=uuid4(),
            metric_scores=MetricScores(context_precision=0.85),
            evaluated_metrics=["context_precision"],
            total_cases=10,
            llm_cost_usd=0.05,
            system_time_ms=150.0,
            agent_time_ms=320.0,
            llm_time_ms=1200.0,
            evaluated_at=datetime.now(),
        )
        assert resp.total_cases == 10
        assert resp.llm_cost_usd == 0.05
        assert resp.agent_time_ms == 320.0

    def test_evaluation_response_optional_cost(self) -> None:
        """llm_cost_usd=None 허용."""
        resp = EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=uuid4(),
            metric_scores=MetricScores(),
            evaluated_metrics=[],
            total_cases=0,
            llm_cost_usd=None,
            system_time_ms=0.0,
            agent_time_ms=0.0,
            llm_time_ms=0.0,
            evaluated_at=datetime.now(),
        )
        assert resp.llm_cost_usd is None

    def test_evaluation_response_is_basemodel(self) -> None:
        """BaseModel 하위 클래스."""
        assert issubclass(EvaluationResponse, BaseModel)


# ==============================================================================
# AVAILABLE_METRICS 상수
# ==============================================================================


class TestAvailableMetrics:
    """AVAILABLE_METRICS 상수 테스트."""

    def test_available_metrics_count(self) -> None:
        """7개 메트릭 정의."""
        assert len(AVAILABLE_METRICS) == 8

    def test_available_metrics_categories(self) -> None:
        """retrieval 4개, generation 3개, security 1개."""
        retrieval = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.RETRIEVAL]
        generation = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.GENERATION]
        security = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.SECURITY]
        assert len(retrieval) == 4
        assert len(generation) == 3
        assert len(security) == 1

    def test_available_metrics_ragas_source(self) -> None:
        """RAGAS source 메트릭 4개."""
        ragas = [m.name for m in AVAILABLE_METRICS if m.source == "ragas"]
        assert "context_precision" in ragas
        assert "context_recall" in ragas
        assert "answer_relevancy" in ragas
        assert "faithfulness" in ragas
        assert "semantic_similarity" in ragas
        assert len(ragas) == 5

    def test_available_metrics_custom_source(self) -> None:
        """custom source 메트릭 2개."""
        custom = [m.name for m in AVAILABLE_METRICS if m.source == "custom"]
        assert "context_f1" in custom
        assert "ndcg" in custom

    def test_available_metrics_unique_names(self) -> None:
        """이름 중복 없음."""
        names = [m.name for m in AVAILABLE_METRICS]
        assert len(names) == len(set(names))

    def test_available_metrics_all_instances(self) -> None:
        """모든 항목이 AvailableMetric 인스턴스."""
        for metric in AVAILABLE_METRICS:
            assert isinstance(metric, AvailableMetric)


# ==============================================================================
# DI 배선 테스트
# ==============================================================================


class TestM2EvaluatorDI:
    """M2Evaluator DI 배선 테스트."""

    def test_m2evaluator_importable(self) -> None:
        """M2Evaluator import 가능."""
        from modules.m2.evaluator import M2Evaluator

        assert inspect.isclass(M2Evaluator)

    def test_m2evaluator_has_required_methods(self) -> None:
        """run_evaluation, get_available_metrics, validate_metric_selection 존재."""
        from modules.m2.evaluator import M2Evaluator

        assert hasattr(M2Evaluator, "run_evaluation")
        assert hasattr(M2Evaluator, "get_available_metrics")
        assert hasattr(M2Evaluator, "validate_metric_selection")
        assert callable(M2Evaluator.run_evaluation)
        assert callable(M2Evaluator.get_available_metrics)
        assert callable(M2Evaluator.validate_metric_selection)

    def test_m2evaluator_constructor_params(self) -> None:
        """생성자: session, storage_adapter, ragas_adapter, cost_tracker."""
        from modules.m2.evaluator import M2Evaluator

        sig = inspect.signature(M2Evaluator.__init__)
        params = list(sig.parameters.keys())
        assert "session" in params
        assert "storage_adapter" in params
        assert "ragas_adapter" in params
        assert "cost_tracker" in params

    def test_m2evaluator_dependencies_stored(self) -> None:
        """주입된 의존성이 내부 속성에 저장."""
        from unittest.mock import AsyncMock, create_autospec

        from sqlalchemy.ext.asyncio import AsyncSession

        from core.adapters.ragas_adapter import RAGASAdapter
        from core.adapters.storage_adapter import StorageAdapter
        from core.middleware.cost_tracker import LLMCostTracker
        from modules.m2.evaluator import M2Evaluator

        session = AsyncMock(spec=AsyncSession)
        storage = create_autospec(StorageAdapter, instance=True)
        ragas = create_autospec(RAGASAdapter, instance=True)
        cost_tracker = create_autospec(LLMCostTracker, instance=True)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        assert evaluator._session is session
        assert evaluator._storage_adapter is storage
        assert evaluator._ragas_adapter is ragas
        assert evaluator._cost_tracker is cost_tracker
