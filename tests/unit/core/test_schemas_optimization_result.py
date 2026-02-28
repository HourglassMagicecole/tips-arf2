"""Unit tests for core.schemas.optimization_result module.

Tests for TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult.
No Mocks — all tests use real Pydantic model instances.
"""

from datetime import datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError


class TestTrialResult:
    """TrialResult model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.optimization_result import TrialResult

        tr = TrialResult(
            trial_id=1,
            config={"retriever": {"module": "bm25"}, "top_k": 10},
            metrics={"context_precision": 0.85},
            duration_seconds=120.5,
            status="completed",
        )
        assert tr.trial_id == 1
        assert tr.config["retriever"]["module"] == "bm25"
        assert tr.metrics["context_precision"] == 0.85
        assert tr.duration_seconds == 120.5
        assert tr.status == "completed"

    def test_failed_status(self) -> None:
        from core.schemas.optimization_result import TrialResult

        tr = TrialResult(
            trial_id=2,
            config={},
            metrics={},
            duration_seconds=5.0,
            status="failed",
        )
        assert tr.status == "failed"

    def test_timeout_status(self) -> None:
        from core.schemas.optimization_result import TrialResult

        tr = TrialResult(
            trial_id=3,
            config={},
            metrics={},
            duration_seconds=300.0,
            status="timeout",
        )
        assert tr.status == "timeout"

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.optimization_result import TrialResult

        with pytest.raises(ValidationError):
            TrialResult()  # type: ignore[call-arg]


class TestWeakPoint:
    """WeakPoint model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.optimization_result import WeakPoint

        wp = WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.65,
            target_score=0.85,
            description="Retrieval precision is below target",
        )
        assert wp.area == "retrieval"
        assert wp.metric_name == "context_precision"
        assert wp.current_score == 0.65
        assert wp.target_score == 0.85

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.optimization_result import WeakPoint

        with pytest.raises(ValidationError):
            WeakPoint()  # type: ignore[call-arg]


class TestSuggestedTestCase:
    """SuggestedTestCase model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.optimization_result import SuggestedTestCase

        stc = SuggestedTestCase(
            test_type="security",
            focus_area="prompt_injection",
            description="Test adversarial prompts",
            priority="high",
        )
        assert stc.test_type == "security"
        assert stc.focus_area == "prompt_injection"
        assert stc.priority == "high"

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.optimization_result import SuggestedTestCase

        with pytest.raises(ValidationError):
            SuggestedTestCase()  # type: ignore[call-arg]


class TestOptimizationResult:
    """OptimizationResult model tests."""

    def test_valid_creation_with_defaults(self) -> None:
        from core.schemas.optimization_result import OptimizationResult

        eval_id = uuid4()
        opt = OptimizationResult(
            evaluation_id=eval_id,
            best_config={"retriever": "bm25", "top_k": 5},
            improvement_rate=12.5,
            total_trials=20,
            best_trial_id=15,
        )
        assert isinstance(opt.optimization_id, UUID)
        assert opt.evaluation_id == eval_id
        assert opt.best_config["retriever"] == "bm25"
        assert opt.improvement_rate == 12.5
        assert opt.trials == []
        assert opt.weak_points == []
        assert opt.suggested_testcases == []
        assert opt.total_trials == 20
        assert opt.best_trial_id == 15
        assert isinstance(opt.optimized_at, datetime)

    def test_with_trials_and_weak_points(self) -> None:
        from core.schemas.optimization_result import (
            OptimizationResult,
            SuggestedTestCase,
            TrialResult,
            WeakPoint,
        )

        trial = TrialResult(
            trial_id=1,
            config={"top_k": 10},
            metrics={"precision": 0.9},
            duration_seconds=60.0,
            status="completed",
        )
        weak = WeakPoint(
            area="generation",
            metric_name="faithfulness",
            current_score=0.6,
            target_score=0.8,
            description="Low faithfulness",
        )
        suggested = SuggestedTestCase(
            test_type="testing",
            focus_area="generation",
            description="Add faithfulness tests",
            priority="medium",
        )
        opt = OptimizationResult(
            evaluation_id=uuid4(),
            best_config={"top_k": 10},
            improvement_rate=8.0,
            trials=[trial],
            weak_points=[weak],
            suggested_testcases=[suggested],
            total_trials=1,
            best_trial_id=1,
        )
        assert len(opt.trials) == 1
        assert len(opt.weak_points) == 1
        assert len(opt.suggested_testcases) == 1

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.optimization_result import OptimizationResult

        with pytest.raises(ValidationError):
            OptimizationResult()  # type: ignore[call-arg]
