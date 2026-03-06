"""Unit tests for core.schemas.test_case module.

Tests for TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput,
TestCaseMetadata, TestCase, TestSuite.
No Mocks — all tests use real Pydantic model instances.
"""

from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError


class TestTestTypeEnum:
    """TestType enum tests."""

    def test_testing_value(self) -> None:
        from core.schemas.test_case import TestType

        assert TestType.TESTING == "testing"

    def test_training_value(self) -> None:
        from core.schemas.test_case import TestType

        assert TestType.TRAINING == "training"

    def test_security_value(self) -> None:
        from core.schemas.test_case import TestType

        assert TestType.SECURITY == "security"

    def test_is_str_instance(self) -> None:
        from core.schemas.test_case import TestType

        assert isinstance(TestType.TESTING, str)

    def test_has_exactly_three_members(self) -> None:
        from core.schemas.test_case import TestType

        assert len(TestType) == 3


class TestValidationStatusEnum:
    """ValidationStatus enum tests."""

    def test_pending_value(self) -> None:
        from core.schemas.test_case import ValidationStatus

        assert ValidationStatus.PENDING == "PENDING"

    def test_passed_value(self) -> None:
        from core.schemas.test_case import ValidationStatus

        assert ValidationStatus.PASSED == "PASSED"

    def test_failed_value(self) -> None:
        from core.schemas.test_case import ValidationStatus

        assert ValidationStatus.FAILED == "FAILED"

    def test_is_str_instance(self) -> None:
        from core.schemas.test_case import ValidationStatus

        assert isinstance(ValidationStatus.PENDING, str)

    def test_has_exactly_three_members(self) -> None:
        from core.schemas.test_case import ValidationStatus

        assert len(ValidationStatus) == 3


class TestTestCaseInput:
    """TestCaseInput model tests."""

    def test_valid_query(self) -> None:
        from core.schemas.test_case import TestCaseInput

        inp = TestCaseInput(query="What is AI?")
        assert inp.query == "What is AI?"

    def test_default_context_is_empty_list(self) -> None:
        from core.schemas.test_case import TestCaseInput

        inp = TestCaseInput(query="test")
        assert inp.context == []

    def test_with_context(self) -> None:
        from core.schemas.test_case import TestCaseInput

        inp = TestCaseInput(query="Q", context=["doc1", "doc2"])
        assert inp.context == ["doc1", "doc2"]

    def test_empty_query_raises_validation_error(self) -> None:
        from core.schemas.test_case import TestCaseInput

        with pytest.raises(ValidationError):
            TestCaseInput(query="")

    def test_missing_query_raises_validation_error(self) -> None:
        from core.schemas.test_case import TestCaseInput

        with pytest.raises(ValidationError):
            TestCaseInput()  # type: ignore[call-arg]


class TestTestCaseExpectedOutput:
    """TestCaseExpectedOutput model tests."""

    def test_valid_response(self) -> None:
        from core.schemas.test_case import TestCaseExpectedOutput

        out = TestCaseExpectedOutput(response="AI is...")
        assert out.response == "AI is..."

    def test_default_retrieval_gt_is_empty_list(self) -> None:
        from core.schemas.test_case import TestCaseExpectedOutput

        out = TestCaseExpectedOutput(response="answer")
        assert out.retrieval_gt == []

    def test_with_retrieval_gt(self) -> None:
        from core.schemas.test_case import TestCaseExpectedOutput

        out = TestCaseExpectedOutput(response="A", retrieval_gt=["id1", "id2"])
        assert out.retrieval_gt == ["id1", "id2"]

    def test_missing_response_raises_validation_error(self) -> None:
        from core.schemas.test_case import TestCaseExpectedOutput

        with pytest.raises(ValidationError):
            TestCaseExpectedOutput()  # type: ignore[call-arg]


class TestTestCaseMetadata:
    """TestCaseMetadata model tests."""

    def test_all_defaults(self) -> None:
        from core.schemas.test_case import TestCaseMetadata

        meta = TestCaseMetadata()
        assert meta.domain is None
        assert meta.difficulty is None
        assert meta.tags == []
        assert meta.agent_type is None

    def test_created_at_auto_generated(self) -> None:
        from core.schemas.test_case import TestCaseMetadata

        meta = TestCaseMetadata()
        assert isinstance(meta.created_at, datetime)

    def test_with_all_values(self) -> None:
        from core.schemas.test_case import TestCaseMetadata

        meta = TestCaseMetadata(
            domain="healthcare",
            difficulty="hard",
            tags=["medical"],
            agent_type="qa_bot",
        )
        assert meta.domain == "healthcare"
        assert meta.difficulty == "hard"
        assert meta.tags == ["medical"]
        assert meta.agent_type == "qa_bot"


class TestTestCase:
    """TestCase model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        assert isinstance(tc.id, UUID)
        assert tc.input.query == "Q"
        assert tc.expected_output.response == "A"
        assert tc.test_type == TestType.TESTING

    def test_default_validation_status_is_pending(self) -> None:
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
            ValidationStatus,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        assert tc.validation_status == ValidationStatus.PENDING

    def test_default_metadata(self) -> None:
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        assert isinstance(tc.metadata.created_at, datetime)

    def test_fr_m1_006_fields_exist(self) -> None:
        """FR-M1-006: id, input.query, input.context, expected_output, test_type, metadata, validation_status."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        assert hasattr(tc, "id")
        assert hasattr(tc.input, "query")
        assert hasattr(tc.input, "context")
        assert hasattr(tc, "expected_output")
        assert hasattr(tc, "test_type")
        assert hasattr(tc, "metadata")
        assert hasattr(tc, "validation_status")

    def test_missing_required_fields_raises(self) -> None:
        from core.schemas.test_case import TestCase

        with pytest.raises(ValidationError):
            TestCase()  # type: ignore[call-arg]


class TestTestSuite:
    """TestSuite model tests."""

    def test_valid_creation(self) -> None:
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        suite = TestSuite(name="Suite 1", test_cases=[tc])
        assert isinstance(suite.id, UUID)
        assert suite.name == "Suite 1"
        assert len(suite.test_cases) == 1

    def test_created_at_auto_generated(self) -> None:
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        suite = TestSuite(name="S", test_cases=[tc])
        assert isinstance(suite.created_at, datetime)

    def test_empty_test_cases_raises_validation_error(self) -> None:
        from core.schemas.test_case import TestSuite

        with pytest.raises(ValidationError):
            TestSuite(name="Empty", test_cases=[])

    def test_system_prompt_default_none(self) -> None:
        """system_prompt 미지정 시 기본값 None."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        suite = TestSuite(name="S", test_cases=[tc])
        assert suite.system_prompt is None

    def test_system_prompt_with_value(self) -> None:
        """system_prompt 명시 시 올바르게 저장."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        prompt = "당신은 의료 분야의 역량진단 AI 어시스턴트입니다."
        suite = TestSuite(name="S", test_cases=[tc], system_prompt=prompt)
        assert suite.system_prompt == prompt

    def test_system_prompt_serialization(self) -> None:
        """system_prompt가 JSON 직렬화/역직렬화에서 정상 처리."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        prompt = "테스트 프롬프트"
        suite = TestSuite(name="S", test_cases=[tc], system_prompt=prompt)
        json_str = suite.model_dump_json()
        assert "system_prompt" in json_str
        assert prompt in json_str

        # 역직렬화
        restored = TestSuite.model_validate_json(json_str)
        assert restored.system_prompt == prompt

    def test_system_prompt_none_serialization(self) -> None:
        """system_prompt=None인 경우 JSON 직렬화에서 None 포함."""
        from core.schemas.test_case import (
            TestCase,
            TestCaseExpectedOutput,
            TestCaseInput,
            TestSuite,
            TestType,
        )

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        suite = TestSuite(name="S", test_cases=[tc])
        data = suite.model_dump()
        assert "system_prompt" in data
        assert data["system_prompt"] is None
