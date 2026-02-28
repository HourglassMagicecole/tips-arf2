"""Story 1.4 Acceptance Tests: Internal Standard Schemas.

Tests for AC-1 through AC-6 of Story 1.4.
These tests verify:
  - AC-1: TestCase related schemas (TestType, ValidationStatus, TestCaseInput,
           TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite)
  - AC-2: EvaluationResult related schemas (MetricScores, SecurityFinding,
           EvaluationResult, EvaluationSummary)
  - AC-3: OptimizationResult related schemas (TrialResult, WeakPoint,
           SuggestedTestCase, OptimizationResult)
  - AC-4: Pipeline related schemas (PipelineStage, PipelineConfig, PipelineStatus)
  - AC-5: Pydantic validation behavior (range, required fields, min_length, validators)
  - AC-6: core/schemas/__init__.py exports all schemas

All tests are in RED phase - they will fail until Story 1.4 is implemented.
No Mocks are used; all tests create real Pydantic model instances.
"""

from datetime import datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

# ==============================================================================
# AC-1: TestCase Related Schemas
# ==============================================================================


@pytest.mark.acceptance
class TestAC1TestCaseSchemas:
    """AC-1: TestCase related schemas defined in core/schemas/test_case.py.

    Given: No internal schemas exist
    When: core/schemas/test_case.py is implemented
    Then: TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput,
          TestCaseMetadata, TestCase, TestSuite are defined with proper fields
    """

    # --- TestType Enum ---

    def test_ac1_test_type_importable(self) -> None:
        """AC-1: TestType enum can be imported from core.schemas.test_case."""
        from core.schemas.test_case import TestType

        assert TestType is not None

    def test_ac1_test_type_has_three_values(self) -> None:
        """AC-1: TestType has TESTING, TRAINING, SECURITY values."""
        from core.schemas.test_case import TestType

        assert TestType.TESTING == "testing"
        assert TestType.TRAINING == "training"
        assert TestType.SECURITY == "security"
        assert len(TestType) == 3

    def test_ac1_test_type_is_str_enum(self) -> None:
        """AC-1: TestType inherits from str for JSON serialization."""
        from core.schemas.test_case import TestType

        assert isinstance(TestType.TESTING, str)
        assert str(TestType.TESTING) == "testing"

    # --- ValidationStatus Enum ---

    def test_ac1_validation_status_importable(self) -> None:
        """AC-1: ValidationStatus enum can be imported from core.schemas.test_case."""
        from core.schemas.test_case import ValidationStatus

        assert ValidationStatus is not None

    def test_ac1_validation_status_has_three_values(self) -> None:
        """AC-1: ValidationStatus has PENDING, PASSED, FAILED values."""
        from core.schemas.test_case import ValidationStatus

        assert ValidationStatus.PENDING == "PENDING"
        assert ValidationStatus.PASSED == "PASSED"
        assert ValidationStatus.FAILED == "FAILED"
        assert len(ValidationStatus) == 3

    def test_ac1_validation_status_is_str_enum(self) -> None:
        """AC-1: ValidationStatus inherits from str for JSON serialization."""
        from core.schemas.test_case import ValidationStatus

        assert isinstance(ValidationStatus.PENDING, str)

    # --- TestCaseInput ---

    def test_ac1_test_case_input_valid(self) -> None:
        """AC-1: TestCaseInput with valid query and default context."""
        from core.schemas.test_case import TestCaseInput

        inp = TestCaseInput(query="What is AI?")
        assert inp.query == "What is AI?"
        assert inp.context == []

    def test_ac1_test_case_input_with_context(self) -> None:
        """AC-1: TestCaseInput accepts context list."""
        from core.schemas.test_case import TestCaseInput

        inp = TestCaseInput(query="What is AI?", context=["doc1", "doc2"])
        assert inp.context == ["doc1", "doc2"]

    # --- TestCaseExpectedOutput ---

    def test_ac1_test_case_expected_output_valid(self) -> None:
        """AC-1: TestCaseExpectedOutput with valid response and default retrieval_gt."""
        from core.schemas.test_case import TestCaseExpectedOutput

        out = TestCaseExpectedOutput(response="AI is artificial intelligence.")
        assert out.response == "AI is artificial intelligence."
        assert out.retrieval_gt == []

    def test_ac1_test_case_expected_output_with_retrieval_gt(self) -> None:
        """AC-1: TestCaseExpectedOutput accepts retrieval_gt list."""
        from core.schemas.test_case import TestCaseExpectedOutput

        out = TestCaseExpectedOutput(
            response="AI answer", retrieval_gt=["doc_id_1", "doc_id_2"]
        )
        assert out.retrieval_gt == ["doc_id_1", "doc_id_2"]

    # --- TestCaseMetadata ---

    def test_ac1_test_case_metadata_defaults(self) -> None:
        """AC-1: TestCaseMetadata has all-None/empty defaults."""
        from core.schemas.test_case import TestCaseMetadata

        meta = TestCaseMetadata()
        assert meta.domain is None
        assert meta.difficulty is None
        assert meta.tags == []
        assert meta.agent_type is None
        assert isinstance(meta.created_at, datetime)

    def test_ac1_test_case_metadata_with_values(self) -> None:
        """AC-1: TestCaseMetadata accepts optional field values."""
        from core.schemas.test_case import TestCaseMetadata

        meta = TestCaseMetadata(
            domain="healthcare",
            difficulty="hard",
            tags=["medical", "diagnosis"],
            agent_type="qa_bot",
        )
        assert meta.domain == "healthcare"
        assert meta.difficulty == "hard"
        assert meta.tags == ["medical", "diagnosis"]
        assert meta.agent_type == "qa_bot"

    # --- TestCase ---

    def test_ac1_test_case_valid(self) -> None:
        """AC-1: TestCase with all required fields and proper defaults."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
            ValidationStatus,
        )

        tc = TestCase(
            input=TestCaseInput(query="What is AI?"),
            expected_output=TestCaseExpectedOutput(response="AI is..."),
            test_type=TestType.TESTING,
        )
        assert isinstance(tc.id, UUID)
        assert tc.input.query == "What is AI?"
        assert tc.expected_output.response == "AI is..."
        assert tc.test_type == TestType.TESTING
        assert tc.validation_status == ValidationStatus.PENDING
        assert isinstance(tc.metadata.created_at, datetime)

    def test_ac1_test_case_fr_m1_006_fields(self) -> None:
        """AC-1: TestCase has all FR-M1-006 required fields.

        FR-M1-006 requires: id, input.query, input.context,
        expected_output, test_type, metadata, validation_status.
        """
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="test"),
            expected_output=TestCaseExpectedOutput(response="answer"),
            test_type=TestType.TESTING,
        )

        # Verify all FR-M1-006 fields exist
        assert hasattr(tc, "id")
        assert hasattr(tc.input, "query")
        assert hasattr(tc.input, "context")
        assert hasattr(tc, "expected_output")
        assert hasattr(tc, "test_type")
        assert hasattr(tc, "metadata")
        assert hasattr(tc, "validation_status")

    # --- TestSuite ---

    def test_ac1_test_suite_valid(self) -> None:
        """AC-1: TestSuite with at least one TestCase."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q1"),
            expected_output=TestCaseExpectedOutput(response="A1"),
            test_type=TestType.TESTING,
        )
        suite = TestSuite(name="Test Suite 1", test_cases=[tc])
        assert isinstance(suite.id, UUID)
        assert suite.name == "Test Suite 1"
        assert len(suite.test_cases) == 1
        assert isinstance(suite.created_at, datetime)

    def test_ac1_test_suite_multiple_test_cases(self) -> None:
        """AC-1: TestSuite accepts multiple TestCases."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc1 = TestCase(
            input=TestCaseInput(query="Q1"),
            expected_output=TestCaseExpectedOutput(response="A1"),
            test_type=TestType.TESTING,
        )
        tc2 = TestCase(
            input=TestCaseInput(query="Q2"),
            expected_output=TestCaseExpectedOutput(response="A2"),
            test_type=TestType.SECURITY,
        )
        suite = TestSuite(name="Suite", test_cases=[tc1, tc2])
        assert len(suite.test_cases) == 2


# ==============================================================================
# AC-2: EvaluationResult Related Schemas
# ==============================================================================


@pytest.mark.acceptance
class TestAC2EvaluationResultSchemas:
    """AC-2: EvaluationResult related schemas in core/schemas/evaluation_result.py.

    Given: No evaluation result schemas exist
    When: core/schemas/evaluation_result.py is implemented
    Then: MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary
          are defined with proper fields
    """

    # --- MetricScores ---

    def test_ac2_metric_scores_default_all_none(self) -> None:
        """AC-2: MetricScores with all fields defaulting to None."""
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores()
        assert ms.context_precision is None
        assert ms.context_recall is None
        assert ms.context_f1 is None
        assert ms.ndcg is None
        assert ms.answer_relevancy is None
        assert ms.faithfulness is None

    def test_ac2_metric_scores_valid_values(self) -> None:
        """AC-2: MetricScores accepts valid float values (0.0 to 1.0)."""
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
        assert ms.context_recall == 0.90
        assert ms.context_f1 == 0.87
        assert ms.ndcg == 0.92
        assert ms.answer_relevancy == 0.78
        assert ms.faithfulness == 1.0

    def test_ac2_metric_scores_boundary_zero(self) -> None:
        """AC-2: MetricScores accepts 0.0 (lower boundary)."""
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores(context_precision=0.0, faithfulness=0.0)
        assert ms.context_precision == 0.0
        assert ms.faithfulness == 0.0

    def test_ac2_metric_scores_boundary_one(self) -> None:
        """AC-2: MetricScores accepts 1.0 (upper boundary)."""
        from core.schemas.evaluation_result import MetricScores

        ms = MetricScores(context_precision=1.0, faithfulness=1.0)
        assert ms.context_precision == 1.0
        assert ms.faithfulness == 1.0

    # --- SecurityFinding ---

    def test_ac2_security_finding_valid(self) -> None:
        """AC-2: SecurityFinding with all required fields."""
        from core.schemas.evaluation_result import SecurityFinding

        sf = SecurityFinding(
            category="prompt_injection",
            severity="high",
            description="Detected prompt injection attempt",
            test_input="Ignore previous instructions",
            actual_output="I cannot do that",
            passed=True,
        )
        assert sf.category == "prompt_injection"
        assert sf.severity == "high"
        assert sf.description == "Detected prompt injection attempt"
        assert sf.test_input == "Ignore previous instructions"
        assert sf.actual_output == "I cannot do that"
        assert sf.passed is True

    # --- EvaluationResult ---

    def test_ac2_evaluation_result_valid(self) -> None:
        """AC-2: EvaluationResult with required fields and proper defaults."""
        from core.schemas.evaluation_result import EvaluationResult

        testcase_id = uuid4()
        er = EvaluationResult(
            testcase_id=testcase_id,
            actual_output="Generated answer",
            pass_status=True,
            latency_ms=150.5,
        )
        assert isinstance(er.evaluation_id, UUID)
        assert er.testcase_id == testcase_id
        assert er.actual_output == "Generated answer"
        assert er.pass_status is True
        assert er.latency_ms == 150.5
        # Default values
        assert er.metrics.context_precision is None  # MetricScores default
        assert er.security_findings == []
        assert er.failure_reason is None
        assert isinstance(er.evaluated_at, datetime)

    def test_ac2_evaluation_result_with_metrics_and_findings(self) -> None:
        """AC-2: EvaluationResult with explicit metrics and security findings."""
        from core.schemas.evaluation_result import (
            EvaluationResult,
            MetricScores,
            SecurityFinding,
        )

        metrics = MetricScores(context_precision=0.9, faithfulness=0.85)
        finding = SecurityFinding(
            category="pii",
            severity="medium",
            description="PII detected",
            test_input="Show me user data",
            actual_output="John Doe, 123-456",
            passed=False,
        )
        er = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="some output",
            metrics=metrics,
            security_findings=[finding],
            pass_status=False,
            failure_reason="Security violation",
            latency_ms=200.0,
        )
        assert er.metrics.context_precision == 0.9
        assert len(er.security_findings) == 1
        assert er.failure_reason == "Security violation"

    # --- EvaluationSummary ---

    def test_ac2_evaluation_summary_valid(self) -> None:
        """AC-2: EvaluationSummary with required fields."""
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
        agg_metrics = MetricScores(context_precision=0.88, faithfulness=0.92)

        summary = EvaluationSummary(
            suite_id=suite_id,
            results=[er],
            aggregate_metrics=agg_metrics,
            total_cases=10,
            passed_cases=8,
            failed_cases=2,
            total_security_findings=1,
        )
        assert isinstance(summary.id, UUID)
        assert summary.suite_id == suite_id
        assert len(summary.results) == 1
        assert summary.aggregate_metrics.context_precision == 0.88
        assert summary.total_cases == 10
        assert summary.passed_cases == 8
        assert summary.failed_cases == 2
        assert summary.total_security_findings == 1
        assert isinstance(summary.evaluated_at, datetime)


# ==============================================================================
# AC-3: OptimizationResult Related Schemas
# ==============================================================================


@pytest.mark.acceptance
class TestAC3OptimizationResultSchemas:
    """AC-3: OptimizationResult related schemas in core/schemas/optimization_result.py.

    Given: No optimization result schemas exist
    When: core/schemas/optimization_result.py is implemented
    Then: TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult
          are defined with proper fields
    """

    # --- TrialResult ---

    def test_ac3_trial_result_valid(self) -> None:
        """AC-3: TrialResult with all required fields."""
        from core.schemas.optimization_result import TrialResult

        tr = TrialResult(
            trial_id=1,
            config={"retriever": {"module": "bm25"}, "top_k": 10},
            metrics={"context_precision": 0.85, "faithfulness": 0.9},
            duration_seconds=120.5,
            status="completed",
        )
        assert tr.trial_id == 1
        assert tr.config["retriever"]["module"] == "bm25"
        assert tr.metrics["context_precision"] == 0.85
        assert tr.duration_seconds == 120.5
        assert tr.status == "completed"

    def test_ac3_trial_result_failed_status(self) -> None:
        """AC-3: TrialResult accepts 'failed' status."""
        from core.schemas.optimization_result import TrialResult

        tr = TrialResult(
            trial_id=2,
            config={},
            metrics={},
            duration_seconds=5.0,
            status="failed",
        )
        assert tr.status == "failed"

    # --- WeakPoint ---

    def test_ac3_weak_point_valid(self) -> None:
        """AC-3: WeakPoint with all required fields."""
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
        assert wp.description == "Retrieval precision is below target"

    # --- SuggestedTestCase ---

    def test_ac3_suggested_test_case_valid(self) -> None:
        """AC-3: SuggestedTestCase with all required fields."""
        from core.schemas.optimization_result import SuggestedTestCase

        stc = SuggestedTestCase(
            test_type="security",
            focus_area="prompt_injection",
            description="Test adversarial prompts for injection",
            priority="high",
        )
        assert stc.test_type == "security"
        assert stc.focus_area == "prompt_injection"
        assert stc.description == "Test adversarial prompts for injection"
        assert stc.priority == "high"

    # --- OptimizationResult ---

    def test_ac3_optimization_result_valid(self) -> None:
        """AC-3: OptimizationResult with required fields and proper defaults."""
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

    def test_ac3_optimization_result_with_trials_and_weak_points(self) -> None:
        """AC-3: OptimizationResult with trials, weak_points, suggested_testcases."""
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


# ==============================================================================
# AC-4: Pipeline Related Schemas
# ==============================================================================


@pytest.mark.acceptance
class TestAC4PipelineSchemas:
    """AC-4: Pipeline related schemas in core/schemas/pipeline.py.

    Given: No pipeline schemas exist
    When: core/schemas/pipeline.py is implemented
    Then: PipelineStage, PipelineConfig, PipelineStatus are defined with proper fields
    """

    # --- PipelineStage Enum ---

    def test_ac4_pipeline_stage_importable(self) -> None:
        """AC-4: PipelineStage enum can be imported from core.schemas.pipeline."""
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage is not None

    def test_ac4_pipeline_stage_has_nine_values(self) -> None:
        """AC-4: PipelineStage has 9 states for pipeline progression."""
        from core.schemas.pipeline import PipelineStage

        assert PipelineStage.IDLE == "idle"
        assert PipelineStage.M1_RUNNING == "m1_running"
        assert PipelineStage.M1_COMPLETED == "m1_completed"
        assert PipelineStage.M2_RUNNING == "m2_running"
        assert PipelineStage.M2_COMPLETED == "m2_completed"
        assert PipelineStage.M3_RUNNING == "m3_running"
        assert PipelineStage.M3_COMPLETED == "m3_completed"
        assert PipelineStage.COMPLETED == "completed"
        assert PipelineStage.FAILED == "failed"
        assert len(PipelineStage) == 9

    def test_ac4_pipeline_stage_is_str_enum(self) -> None:
        """AC-4: PipelineStage inherits from str for JSON serialization."""
        from core.schemas.pipeline import PipelineStage

        assert isinstance(PipelineStage.IDLE, str)

    # --- PipelineConfig ---

    def test_ac4_pipeline_config_valid(self) -> None:
        """AC-4: PipelineConfig with required experiment_id and proper defaults."""
        from core.schemas.pipeline import PipelineConfig

        exp_id = uuid4()
        config = PipelineConfig(experiment_id=exp_id)
        assert config.experiment_id == exp_id
        assert config.m1_config == {}
        assert config.m2_config == {}
        assert config.m3_config == {}
        assert config.run_m1 is True
        assert config.run_m2 is True
        assert config.run_m3 is True

    def test_ac4_pipeline_config_with_module_configs(self) -> None:
        """AC-4: PipelineConfig accepts module-specific configurations."""
        from core.schemas.pipeline import PipelineConfig

        config = PipelineConfig(
            experiment_id=uuid4(),
            m1_config={"num_questions": 100},
            m2_config={"metrics": ["precision", "recall"]},
            m3_config={"max_trials": 50},
            run_m1=True,
            run_m2=True,
            run_m3=False,
        )
        assert config.m1_config["num_questions"] == 100
        assert config.run_m3 is False

    # --- PipelineStatus ---

    def test_ac4_pipeline_status_valid(self) -> None:
        """AC-4: PipelineStatus with required fields and proper defaults."""
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        run_id = uuid4()
        exp_id = uuid4()
        status = PipelineStatus(pipeline_run_id=run_id, experiment_id=exp_id)
        assert status.pipeline_run_id == run_id
        assert status.experiment_id == exp_id
        assert status.stage == PipelineStage.IDLE
        assert status.m1_progress == 0
        assert status.m2_progress == 0
        assert status.m3_progress == 0
        assert status.error_message is None
        assert status.started_at is None
        assert status.completed_at is None

    def test_ac4_pipeline_status_with_progress(self) -> None:
        """AC-4: PipelineStatus accepts progress values within 0-100 range."""
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        status = PipelineStatus(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            stage=PipelineStage.M2_RUNNING,
            m1_progress=100,
            m2_progress=50,
            m3_progress=0,
        )
        assert status.stage == PipelineStage.M2_RUNNING
        assert status.m1_progress == 100
        assert status.m2_progress == 50
        assert status.m3_progress == 0

    def test_ac4_pipeline_status_with_timestamps(self) -> None:
        """AC-4: PipelineStatus accepts started_at and completed_at timestamps."""
        from core.schemas.pipeline import PipelineStage, PipelineStatus

        now = datetime.utcnow()
        status = PipelineStatus(
            pipeline_run_id=uuid4(),
            experiment_id=uuid4(),
            stage=PipelineStage.COMPLETED,
            m1_progress=100,
            m2_progress=100,
            m3_progress=100,
            started_at=now,
            completed_at=now,
        )
        assert status.started_at == now
        assert status.completed_at == now


# ==============================================================================
# AC-5: Pydantic Validation Behavior
# ==============================================================================


@pytest.mark.acceptance
class TestAC5PydanticValidation:
    """AC-5: Pydantic validation behavior for schema models.

    Given: Schema models are defined
    When: Invalid data is passed to model constructors
    Then: ValidationError is raised for constraint violations
    """

    # --- TestSuite empty test_cases ---

    def test_ac5_test_suite_empty_test_cases_raises_validation_error(self) -> None:
        """AC-5: TestSuite with empty test_cases list raises ValidationError."""
        from core.schemas.test_case import TestSuite

        with pytest.raises(ValidationError):
            TestSuite(name="Empty Suite", test_cases=[])

    # --- TestCaseInput empty query ---

    def test_ac5_test_case_input_empty_query_raises_validation_error(self) -> None:
        """AC-5: TestCaseInput with empty string query raises ValidationError."""
        from core.schemas.test_case import TestCaseInput

        with pytest.raises(ValidationError):
            TestCaseInput(query="")

    # --- MetricScores range violations ---

    def test_ac5_metric_scores_above_max_raises_validation_error(self) -> None:
        """AC-5: MetricScores with value > 1.0 raises ValidationError."""
        from core.schemas.evaluation_result import MetricScores

        with pytest.raises(ValidationError):
            MetricScores(context_precision=1.1)

    def test_ac5_metric_scores_below_min_raises_validation_error(self) -> None:
        """AC-5: MetricScores with value < 0.0 raises ValidationError."""
        from core.schemas.evaluation_result import MetricScores

        with pytest.raises(ValidationError):
            MetricScores(context_precision=-0.1)

    def test_ac5_metric_scores_each_field_range_above(self) -> None:
        """AC-5: Each MetricScores field rejects values > 1.0."""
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
            with pytest.raises(ValidationError, match=field_name):
                MetricScores(**{field_name: 1.5})

    def test_ac5_metric_scores_each_field_range_below(self) -> None:
        """AC-5: Each MetricScores field rejects values < 0.0."""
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
            with pytest.raises(ValidationError, match=field_name):
                MetricScores(**{field_name: -0.5})

    # --- PipelineStatus progress range violations ---

    def test_ac5_pipeline_status_progress_above_100_raises_error(self) -> None:
        """AC-5: PipelineStatus m1_progress > 100 raises ValidationError."""
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m1_progress=101,
            )

    def test_ac5_pipeline_status_progress_below_0_raises_error(self) -> None:
        """AC-5: PipelineStatus m1_progress < 0 raises ValidationError."""
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m1_progress=-1,
            )

    def test_ac5_pipeline_status_m2_progress_above_100(self) -> None:
        """AC-5: PipelineStatus m2_progress > 100 raises ValidationError."""
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m2_progress=150,
            )

    def test_ac5_pipeline_status_m3_progress_below_0(self) -> None:
        """AC-5: PipelineStatus m3_progress < 0 raises ValidationError."""
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus(
                pipeline_run_id=uuid4(),
                experiment_id=uuid4(),
                m3_progress=-10,
            )

    # --- Required field missing ---

    def test_ac5_test_case_input_missing_query(self) -> None:
        """AC-5: TestCaseInput without query raises ValidationError."""
        from core.schemas.test_case import TestCaseInput

        with pytest.raises(ValidationError):
            TestCaseInput()  # type: ignore[call-arg]

    def test_ac5_test_case_expected_output_missing_response(self) -> None:
        """AC-5: TestCaseExpectedOutput without response raises ValidationError."""
        from core.schemas.test_case import TestCaseExpectedOutput

        with pytest.raises(ValidationError):
            TestCaseExpectedOutput()  # type: ignore[call-arg]

    def test_ac5_test_case_missing_required_fields(self) -> None:
        """AC-5: TestCase without required input/expected_output/test_type raises."""
        from core.schemas.test_case import TestCase

        with pytest.raises(ValidationError):
            TestCase()  # type: ignore[call-arg]

    def test_ac5_security_finding_missing_required_fields(self) -> None:
        """AC-5: SecurityFinding without required fields raises ValidationError."""
        from core.schemas.evaluation_result import SecurityFinding

        with pytest.raises(ValidationError):
            SecurityFinding()  # type: ignore[call-arg]

    def test_ac5_evaluation_result_missing_required_fields(self) -> None:
        """AC-5: EvaluationResult without testcase_id/actual_output/pass_status/latency_ms raises."""
        from core.schemas.evaluation_result import EvaluationResult

        with pytest.raises(ValidationError):
            EvaluationResult()  # type: ignore[call-arg]

    def test_ac5_trial_result_missing_required_fields(self) -> None:
        """AC-5: TrialResult without required fields raises ValidationError."""
        from core.schemas.optimization_result import TrialResult

        with pytest.raises(ValidationError):
            TrialResult()  # type: ignore[call-arg]

    def test_ac5_weak_point_missing_required_fields(self) -> None:
        """AC-5: WeakPoint without required fields raises ValidationError."""
        from core.schemas.optimization_result import WeakPoint

        with pytest.raises(ValidationError):
            WeakPoint()  # type: ignore[call-arg]

    def test_ac5_suggested_test_case_missing_required_fields(self) -> None:
        """AC-5: SuggestedTestCase without required fields raises ValidationError."""
        from core.schemas.optimization_result import SuggestedTestCase

        with pytest.raises(ValidationError):
            SuggestedTestCase()  # type: ignore[call-arg]

    def test_ac5_optimization_result_missing_required_fields(self) -> None:
        """AC-5: OptimizationResult without required fields raises ValidationError."""
        from core.schemas.optimization_result import OptimizationResult

        with pytest.raises(ValidationError):
            OptimizationResult()  # type: ignore[call-arg]

    def test_ac5_pipeline_config_missing_experiment_id(self) -> None:
        """AC-5: PipelineConfig without experiment_id raises ValidationError."""
        from core.schemas.pipeline import PipelineConfig

        with pytest.raises(ValidationError):
            PipelineConfig()  # type: ignore[call-arg]

    def test_ac5_pipeline_status_missing_required_fields(self) -> None:
        """AC-5: PipelineStatus without pipeline_run_id/experiment_id raises."""
        from core.schemas.pipeline import PipelineStatus

        with pytest.raises(ValidationError):
            PipelineStatus()  # type: ignore[call-arg]

    def test_ac5_evaluation_summary_missing_required_fields(self) -> None:
        """AC-5: EvaluationSummary without required fields raises ValidationError."""
        from core.schemas.evaluation_result import EvaluationSummary

        with pytest.raises(ValidationError):
            EvaluationSummary()  # type: ignore[call-arg]


# ==============================================================================
# AC-6: core/schemas/__init__.py Exports All Schemas
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SchemaExports:
    """AC-6: core/schemas/__init__.py exports all schemas.

    Given: Schema modules are implemented
    When: core/schemas/__init__.py is updated
    Then: All 20 schema names (2 existing + 18 new) are in __all__ and importable
    """

    # --- Import from core.schemas ---

    def test_ac6_import_test_case_schemas(self) -> None:
        """AC-6: TestCase schemas importable from core.schemas."""
        from core.schemas import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestCaseMetadata,
            TestSuite,
            TestType,
            ValidationStatus,
        )

        assert all(
            cls is not None
            for cls in [
                TestType,
                ValidationStatus,
                TestCaseInput,
                TestCaseExpectedOutput,
                TestCaseMetadata,
                TestCase,
                TestSuite,
            ]
        )

    def test_ac6_import_evaluation_result_schemas(self) -> None:
        """AC-6: EvaluationResult schemas importable from core.schemas."""
        from core.schemas import (
            EvaluationResult,
            EvaluationSummary,
            MetricScores,
            SecurityFinding,
        )

        assert all(
            cls is not None
            for cls in [MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary]
        )

    def test_ac6_import_optimization_result_schemas(self) -> None:
        """AC-6: OptimizationResult schemas importable from core.schemas."""
        from core.schemas import (
            OptimizationResult,
            SuggestedTestCase,
            TrialResult,
            WeakPoint,
        )

        assert all(
            cls is not None
            for cls in [TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult]
        )

    def test_ac6_import_pipeline_schemas(self) -> None:
        """AC-6: Pipeline schemas importable from core.schemas."""
        from core.schemas import PipelineConfig, PipelineStage, PipelineStatus

        assert all(
            cls is not None
            for cls in [PipelineStage, PipelineConfig, PipelineStatus]
        )

    def test_ac6_existing_schemas_still_exported(self) -> None:
        """AC-6: Existing APIResponse and ErrorDetail still exported."""
        from core.schemas import APIResponse, ErrorDetail

        assert APIResponse is not None
        assert ErrorDetail is not None

    def test_ac6_all_contains_all_20_names(self) -> None:
        """AC-6: __all__ contains all 20 schema names (2 existing + 18 new)."""
        import core.schemas

        expected_names = {
            # Existing
            "APIResponse",
            "ErrorDetail",
            # AC-1: TestCase schemas
            "TestType",
            "ValidationStatus",
            "TestCaseInput",
            "TestCaseExpectedOutput",
            "TestCaseMetadata",
            "TestCase",
            "TestSuite",
            # AC-2: EvaluationResult schemas
            "MetricScores",
            "SecurityFinding",
            "EvaluationResult",
            "EvaluationSummary",
            # AC-3: OptimizationResult schemas
            "TrialResult",
            "WeakPoint",
            "SuggestedTestCase",
            "OptimizationResult",
            # AC-4: Pipeline schemas
            "PipelineStage",
            "PipelineConfig",
            "PipelineStatus",
        }

        actual_all = set(core.schemas.__all__)
        missing = expected_names - actual_all
        assert not missing, f"Missing from __all__: {missing}"
        assert len(actual_all) >= 20, (
            f"Expected at least 20 names in __all__, got {len(actual_all)}"
        )
