"""Unit tests for core.schemas.evaluation_result module.

Tests for MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary.
No Mocks — all tests use real Pydantic model instances.
"""

from datetime import datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError


class TestMetricScores:
    """MetricScores model tests."""

    def test_default_all_none(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores()
        assert ms.context_precision is None
        assert ms.context_recall is None
        assert ms.context_f1 is None
        assert ms.ndcg is None
        assert ms.answer_relevancy is None
        assert ms.faithfulness is None

    def test_valid_values(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores(
            context_precision=0.85,
            context_recall=0.90,
            context_f1=0.87,
            ndcg=0.92,
            answer_relevancy=0.78,
            faithfulness=1.0,
        )
        assert ms.context_precision == 0.85
        assert ms.faithfulness == 1.0

    def test_boundary_zero(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores(context_precision=0.0, faithfulness=0.0)
        assert ms.context_precision == 0.0
        assert ms.faithfulness == 0.0

    def test_boundary_one(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores(context_precision=1.0)
        assert ms.context_precision == 1.0

    def test_above_max_raises_validation_error(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        with pytest.raises(ValidationError):
            MetricScores(context_precision=1.1)

    def test_below_min_raises_validation_error(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        with pytest.raises(ValidationError):
            MetricScores(context_precision=-0.1)

    def test_each_field_rejects_above_max(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        fields = [
            "context_precision",
            "context_recall",
            "context_f1",
            "ndcg",
            "answer_relevancy",
            "faithfulness",
        ]
        for field_name in fields:
            with pytest.raises(ValidationError):
                MetricScores(**{field_name: 1.5})

    def test_each_field_rejects_below_min(self) -> None:
        from core.schemas.evaluation_result import MetricScores

        fields = [
            "context_precision",
            "context_recall",
            "context_f1",
            "ndcg",
            "answer_relevancy",
            "faithfulness",
        ]
        for field_name in fields:
            with pytest.raises(ValidationError):
                MetricScores(**{field_name: -0.5})


class TestSecurityFinding:
    """SecurityFinding model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.evaluation_result import SecurityFinding

        sf = SecurityFinding(
            category="prompt_injection",
            severity="high",
            description="Detected injection",
            test_input="Ignore previous",
            actual_output="I cannot do that",
            passed=True,
        )
        assert sf.category == "prompt_injection"
        assert sf.severity == "high"
        assert sf.passed is True

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.evaluation_result import SecurityFinding

        with pytest.raises(ValidationError):
            SecurityFinding()  # type: ignore[call-arg]


class TestEvaluationResult:
    """EvaluationResult model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        testcase_id = uuid4()
        er = EvaluationResult(
            testcase_id=testcase_id,
            actual_output="answer",
            pass_status=True,
            latency_ms=150.5,
        )
        assert isinstance(er.evaluation_id, UUID)
        assert er.testcase_id == testcase_id
        assert er.pass_status is True
        assert er.latency_ms == 150.5

    def test_default_metrics(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="a",
            pass_status=True,
            latency_ms=100.0,
        )
        assert er.metrics.context_precision is None

    def test_default_security_findings_empty(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="a",
            pass_status=True,
            latency_ms=100.0,
        )
        assert er.security_findings == []

    def test_default_failure_reason_none(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="a",
            pass_status=True,
            latency_ms=100.0,
        )
        assert er.failure_reason is None

    def test_default_evaluated_at(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="a",
            pass_status=True,
            latency_ms=100.0,
        )
        assert isinstance(er.evaluated_at, datetime)

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.evaluation_result import EvaluationResult

        with pytest.raises(ValidationError):
            EvaluationResult()  # type: ignore[call-arg]


class TestEvaluationSummary:
    """EvaluationSummary model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.evaluation_result import (
            EvaluationResult,
            EvaluationSummary,
            MetricScores,
        )

        suite_id = uuid4()
        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="answer",
            pass_status=True,
            latency_ms=100.0,
        )
        summary = EvaluationSummary(
            suite_id=suite_id,
            results=[er],
            aggregate_metrics=MetricScores(context_precision=0.88),
            total_cases=10,
            passed_cases=8,
            failed_cases=2,
            total_security_findings=1,
        )
        assert isinstance(summary.id, UUID)
        assert summary.suite_id == suite_id
        assert len(summary.results) == 1
        assert summary.total_cases == 10
        assert summary.passed_cases == 8
        assert summary.failed_cases == 2
        assert summary.total_security_findings == 1
        assert isinstance(summary.evaluated_at, datetime)

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.evaluation_result import EvaluationSummary

        with pytest.raises(ValidationError):
            EvaluationSummary()  # type: ignore[call-arg]
