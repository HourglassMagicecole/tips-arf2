"""Unit tests for core.schemas.__init__.py exports.

Verifies that all 20 schema names (2 existing + 18 new) are exported.
No Mocks — all tests use real imports.
"""


class TestSchemasExport:
    """core/schemas/__init__.py export 검증."""

    def test_all_contains_20_names(self) -> None:
        import core.schemas

        assert len(core.schemas.__all__) >= 20

    def test_existing_schemas_exported(self) -> None:
        from core.schemas import APIResponse, ErrorDetail

        assert APIResponse is not None
        assert ErrorDetail is not None

    def test_test_case_schemas_exported(self) -> None:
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

    def test_evaluation_result_schemas_exported(self) -> None:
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

    def test_optimization_result_schemas_exported(self) -> None:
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

    def test_pipeline_schemas_exported(self) -> None:
        from core.schemas import PipelineConfig, PipelineStage, PipelineStatus

        assert all(
            cls is not None
            for cls in [PipelineStage, PipelineConfig, PipelineStatus]
        )

    def test_all_expected_names_in_all(self) -> None:
        import core.schemas

        expected_names = {
            "APIResponse",
            "ErrorDetail",
            "TestType",
            "ValidationStatus",
            "TestCaseInput",
            "TestCaseExpectedOutput",
            "TestCaseMetadata",
            "TestCase",
            "TestSuite",
            "MetricScores",
            "SecurityFinding",
            "EvaluationResult",
            "EvaluationSummary",
            "TrialResult",
            "WeakPoint",
            "SuggestedTestCase",
            "OptimizationResult",
            "PipelineStage",
            "PipelineConfig",
            "PipelineStatus",
        }
        actual_all = set(core.schemas.__all__)
        missing = expected_names - actual_all
        assert not missing, f"Missing from __all__: {missing}"
