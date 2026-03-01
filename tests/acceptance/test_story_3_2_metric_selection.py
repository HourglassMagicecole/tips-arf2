"""Story 3.2 인수 테스트 — AC-1: 메트릭 선택 인터페이스.

Tests verify:
  - MetricCategory enum (3개 카테고리)
  - AvailableMetric 스키마 (name, display_name, category, source, description)
  - MetricSelectionRequest 스키마 (suite_id, metric_names 유효성)
  - EvaluationResponse 스키마 (전체 필드 검증)
  - AVAILABLE_METRICS 상수 (7개 메트릭, 3개 카테고리)
  - M2Evaluator.get_available_metrics() 메서드 (전체/카테고리별 필터링)
  - M2Evaluator.validate_metric_selection() 메서드 (유효/무효 메트릭 검증)
  - GET /api/v1/m2/metrics 엔드포인트 (전체/카테고리별 조회)

Mock: 없음 (스키마/상수 정의 테스트이므로 외부 의존성 불필요).
Internal: MetricCategory, AvailableMetric, MetricSelectionRequest, EvaluationResponse 실제 객체.
"""

from __future__ import annotations

import inspect
from datetime import datetime
from enum import Enum
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: MetricCategory enum
# ==============================================================================


@pytest.mark.acceptance
class TestAC1MetricCategory:
    """AC-1: MetricCategory enum — 3개 카테고리."""

    def test_importable(self) -> None:
        """[P0] modules/m2/schemas.py에서 MetricCategory import 가능."""
        from modules.m2.schemas import MetricCategory

        assert inspect.isclass(MetricCategory)

    def test_is_str_enum(self) -> None:
        """[P0] MetricCategory는 str, Enum 하위 클래스."""
        from modules.m2.schemas import MetricCategory

        assert issubclass(MetricCategory, str)
        assert issubclass(MetricCategory, Enum)

    def test_has_three_categories(self) -> None:
        """[P0] RETRIEVAL, GENERATION, SECURITY 3개 값 존재."""
        from modules.m2.schemas import MetricCategory

        assert MetricCategory.RETRIEVAL == "retrieval"
        assert MetricCategory.GENERATION == "generation"
        assert MetricCategory.SECURITY == "security"
        assert len(MetricCategory) == 3

    def test_from_string(self) -> None:
        """[P0] 문자열에서 MetricCategory 변환 가능."""
        from modules.m2.schemas import MetricCategory

        assert MetricCategory("retrieval") == MetricCategory.RETRIEVAL
        assert MetricCategory("generation") == MetricCategory.GENERATION
        assert MetricCategory("security") == MetricCategory.SECURITY


# ==============================================================================
# AC-1: AvailableMetric 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AvailableMetric:
    """AC-1: AvailableMetric 스키마."""

    def test_importable(self) -> None:
        """[P0] AvailableMetric import 가능."""
        from modules.m2.schemas import AvailableMetric

        assert issubclass(AvailableMetric, BaseModel)

    def test_required_fields(self) -> None:
        """[P0] name, display_name, category, source, description 필수 필드."""
        from modules.m2.schemas import AvailableMetric, MetricCategory

        metric = AvailableMetric(
            name="test_metric",
            display_name="Test Metric",
            category=MetricCategory.RETRIEVAL,
            source="ragas",
            description="테스트용 메트릭",
        )
        assert metric.name == "test_metric"
        assert metric.display_name == "Test Metric"
        assert metric.category == MetricCategory.RETRIEVAL
        assert metric.source == "ragas"
        assert metric.description == "테스트용 메트릭"

    def test_missing_field_raises(self) -> None:
        """[P0] 필수 필드 누락 시 ValidationError."""
        from modules.m2.schemas import AvailableMetric

        with pytest.raises(ValidationError):
            AvailableMetric(name="incomplete")  # type: ignore[call-arg]


# ==============================================================================
# AC-1: AVAILABLE_METRICS 상수
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AvailableMetrics:
    """AC-1: AVAILABLE_METRICS 상수 — 7개 메트릭, 3개 카테고리."""

    def test_importable(self) -> None:
        """[P0] AVAILABLE_METRICS import 가능."""
        from modules.m2.schemas import AVAILABLE_METRICS

        assert isinstance(AVAILABLE_METRICS, list)

    def test_total_count(self) -> None:
        """[P0] 전체 7개 메트릭 정의."""
        from modules.m2.schemas import AVAILABLE_METRICS

        assert len(AVAILABLE_METRICS) == 7

    def test_retrieval_category_count(self) -> None:
        """[P0] Retrieval 카테고리 4개 메트릭."""
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        retrieval = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.RETRIEVAL]
        assert len(retrieval) == 4

    def test_generation_category_count(self) -> None:
        """[P0] Generation 카테고리 2개 메트릭."""
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        generation = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.GENERATION]
        assert len(generation) == 2

    def test_security_category_count(self) -> None:
        """[P0] Security 카테고리 1개 메트릭."""
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        security = [m for m in AVAILABLE_METRICS if m.category == MetricCategory.SECURITY]
        assert len(security) == 1

    def test_ragas_source_metrics(self) -> None:
        """[P0] source=ragas인 메트릭: context_precision, context_recall, answer_relevancy, faithfulness."""
        from modules.m2.schemas import AVAILABLE_METRICS

        ragas = [m.name for m in AVAILABLE_METRICS if m.source == "ragas"]
        assert "context_precision" in ragas
        assert "context_recall" in ragas
        assert "answer_relevancy" in ragas
        assert "faithfulness" in ragas

    def test_custom_source_metrics(self) -> None:
        """[P0] source=custom인 메트릭: context_f1, ndcg."""
        from modules.m2.schemas import AVAILABLE_METRICS

        custom = [m.name for m in AVAILABLE_METRICS if m.source == "custom"]
        assert "context_f1" in custom
        assert "ndcg" in custom

    def test_all_metrics_are_available_metric_instances(self) -> None:
        """[P0] 모든 항목이 AvailableMetric 인스턴스."""
        from modules.m2.schemas import AVAILABLE_METRICS, AvailableMetric

        for metric in AVAILABLE_METRICS:
            assert isinstance(metric, AvailableMetric)


# ==============================================================================
# AC-1: MetricSelectionRequest / EvaluationResponse 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC1RequestResponseSchemas:
    """AC-1: MetricSelectionRequest, EvaluationResponse 스키마."""

    def test_selection_request_importable(self) -> None:
        """[P0] MetricSelectionRequest import 가능."""
        from modules.m2.schemas import MetricSelectionRequest

        assert issubclass(MetricSelectionRequest, BaseModel)

    def test_selection_request_valid(self) -> None:
        """[P0] suite_id + metric_names 유효 생성."""
        from modules.m2.schemas import MetricSelectionRequest

        req = MetricSelectionRequest(
            suite_id=uuid4(),
            metric_names=["context_precision", "faithfulness"],
        )
        assert len(req.metric_names) == 2

    def test_selection_request_empty_metrics_rejected(self) -> None:
        """[P0] metric_names 빈 리스트 → ValidationError (min_length=1)."""
        from modules.m2.schemas import MetricSelectionRequest

        with pytest.raises(ValidationError):
            MetricSelectionRequest(suite_id=uuid4(), metric_names=[])

    def test_evaluation_response_importable(self) -> None:
        """[P0] EvaluationResponse import 가능."""
        from modules.m2.schemas import EvaluationResponse

        assert issubclass(EvaluationResponse, BaseModel)

    def test_evaluation_response_fields(self) -> None:
        """[P0] EvaluationResponse 전체 필드 검증."""
        from core.schemas.evaluation_result import MetricScores
        from modules.m2.schemas import EvaluationResponse

        resp = EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=uuid4(),
            metric_scores=MetricScores(context_precision=0.85, context_recall=0.9),
            evaluated_metrics=["context_precision", "context_recall"],
            total_cases=10,
            llm_cost_usd=0.05,
            system_time_ms=150.0,
            llm_time_ms=1200.0,
            evaluated_at=datetime.now(),
        )
        assert resp.total_cases == 10
        assert resp.llm_cost_usd == 0.05
        assert resp.system_time_ms == 150.0
        assert resp.llm_time_ms == 1200.0


# ==============================================================================
# AC-1: M2Evaluator.get_available_metrics
# ==============================================================================


@pytest.mark.acceptance
class TestAC1GetAvailableMetrics:
    """AC-1: M2Evaluator.get_available_metrics() 메서드."""

    def test_evaluator_importable(self) -> None:
        """[P0] M2Evaluator import 가능."""
        from modules.m2.evaluator import M2Evaluator

        assert inspect.isclass(M2Evaluator)

    def test_get_available_metrics_all(self) -> None:
        """[P0] category=None → 전체 7개 반환."""
        from modules.m2.evaluator import M2Evaluator

        result = M2Evaluator.get_available_metrics()
        assert len(result) == 7

    def test_get_available_metrics_retrieval(self) -> None:
        """[P0] category=RETRIEVAL → 4개 반환."""
        from modules.m2.evaluator import M2Evaluator
        from modules.m2.schemas import MetricCategory

        result = M2Evaluator.get_available_metrics(category=MetricCategory.RETRIEVAL)
        assert len(result) == 4
        assert all(m.category == MetricCategory.RETRIEVAL for m in result)

    def test_get_available_metrics_generation(self) -> None:
        """[P0] category=GENERATION → 2개 반환."""
        from modules.m2.evaluator import M2Evaluator
        from modules.m2.schemas import MetricCategory

        result = M2Evaluator.get_available_metrics(category=MetricCategory.GENERATION)
        assert len(result) == 2

    def test_get_available_metrics_security(self) -> None:
        """[P0] category=SECURITY → 1개 반환."""
        from modules.m2.evaluator import M2Evaluator
        from modules.m2.schemas import MetricCategory

        result = M2Evaluator.get_available_metrics(category=MetricCategory.SECURITY)
        assert len(result) == 1


# ==============================================================================
# AC-1: M2Evaluator.validate_metric_selection
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ValidateMetricSelection:
    """AC-1: M2Evaluator.validate_metric_selection() 메서드."""

    def test_valid_ragas_metrics(self) -> None:
        """[P0] RAGAS 메트릭 선택 → 정상 반환."""
        from modules.m2.evaluator import M2Evaluator

        result = M2Evaluator.validate_metric_selection(["context_precision", "faithfulness"])
        assert "context_precision" in result
        assert "faithfulness" in result

    def test_unsupported_metric_raises(self) -> None:
        """[P0] 미정의 메트릭 → EvaluationError(UNSUPPORTED_METRIC)."""
        from core.exceptions import EvaluationError
        from modules.m2.evaluator import M2Evaluator

        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["nonexistent_metric"])
        assert "UNSUPPORTED_METRIC" in exc_info.value.error_code

    def test_custom_metric_not_implemented(self) -> None:
        """[P0] source=custom 메트릭(context_f1) → EvaluationError(METRIC_NOT_IMPLEMENTED)."""
        from core.exceptions import EvaluationError
        from modules.m2.evaluator import M2Evaluator

        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["context_f1"])
        assert "METRIC_NOT_IMPLEMENTED" in exc_info.value.error_code

    def test_promptfoo_metric_not_implemented(self) -> None:
        """[P0] source=promptfoo 메트릭(security_redteam) → EvaluationError(METRIC_NOT_IMPLEMENTED)."""
        from core.exceptions import EvaluationError
        from modules.m2.evaluator import M2Evaluator

        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["security_redteam"])
        assert "METRIC_NOT_IMPLEMENTED" in exc_info.value.error_code
