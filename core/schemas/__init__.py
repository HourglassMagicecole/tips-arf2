"""Core schemas 패키지.

Pydantic v2 내부 스키마를 제공한다.
"""

from core.schemas.evaluation_result import (
    EvaluationResult,
    EvaluationSummary,
    MetricScores,
    SecurityFinding,
)
from core.schemas.optimization_result import (
    OptimizationResult,
    SuggestedTestCase,
    TrialResult,
    WeakPoint,
)
from core.schemas.pipeline import PipelineConfig, PipelineStage, PipelineStatus
from core.schemas.response import APIResponse, ErrorDetail
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestSuite,
    TestType,
    ValidationStatus,
)

__all__ = [
    # response.py (기존)
    "APIResponse",
    "ErrorDetail",
    # test_case.py
    "TestType",
    "ValidationStatus",
    "TestCaseInput",
    "TestCaseExpectedOutput",
    "TestCaseMetadata",
    "TestCase",
    "TestSuite",
    # evaluation_result.py
    "MetricScores",
    "SecurityFinding",
    "EvaluationResult",
    "EvaluationSummary",
    # optimization_result.py
    "TrialResult",
    "WeakPoint",
    "SuggestedTestCase",
    "OptimizationResult",
    # pipeline.py
    "PipelineStage",
    "PipelineConfig",
    "PipelineStatus",
]
