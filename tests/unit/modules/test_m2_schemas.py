"""M2 스키마 단위 테스트.

Task 6: M2 전용 Pydantic v2 스키마 유효성 검증.
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestSuite,
    TestType,
)
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    TestSuiteLoadResponse,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
)

# ==============================================================================
# 6.1 TestSuiteSummary
# ==============================================================================


class TestSuiteSummarySchema:
    """TestSuiteSummary 스키마 테스트."""

    def test_suite_summary_valid(self):
        """모든 필드가 유효한 값으로 생성 성공."""
        summary = TestSuiteSummary(
            suite_id=uuid4(),
            name="Test Suite",
            total_cases=10,
            type_distribution={"testing": 5, "security": 3, "training": 2},
            domain_distribution={"교육": 6, "금융": 4},
            status_distribution={"PASSED": 7, "FAILED": 2, "PENDING": 1},
            created_at=datetime.now(timezone.utc),
        )
        assert summary.total_cases == 10
        assert summary.type_distribution["testing"] == 5

    def test_suite_summary_empty_distributions(self):
        """빈 dict로도 생성 가능."""
        summary = TestSuiteSummary(
            suite_id=uuid4(),
            name="Empty Suite",
            total_cases=0,
            type_distribution={},
            domain_distribution={},
            status_distribution={},
            created_at=datetime.now(timezone.utc),
        )
        assert summary.total_cases == 0
        assert summary.type_distribution == {}


# ==============================================================================
# 6.2 TestSuiteUploadRequest
# ==============================================================================


def _make_valid_test_suite():
    """유효한 TestSuite 헬퍼."""
    return TestSuite(
        name="test",
        test_cases=[
            TestCase(
                input=TestCaseInput(query="q", context=["c"]),
                expected_output=TestCaseExpectedOutput(response="r"),
                test_type=TestType.TESTING,
            ),
        ],
    )


class TestSuiteUploadRequestSchema:
    """TestSuiteUploadRequest 스키마 테스트."""

    def test_upload_request_valid(self):
        """정상 요청 생성 성공."""
        req = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Valid Suite",
            test_suite=_make_valid_test_suite(),
        )
        assert req.suite_name == "Valid Suite"

    def test_upload_request_empty_suite_name(self):
        """suite_name="" -> ValidationError."""
        with pytest.raises(ValidationError):
            TestSuiteUploadRequest(
                experiment_id=uuid4(),
                suite_name="",
                test_suite=_make_valid_test_suite(),
            )

    def test_upload_request_empty_test_cases(self):
        """test_suite에 빈 test_cases -> ValidationError."""
        with pytest.raises(ValidationError):
            TestSuiteUploadRequest(
                experiment_id=uuid4(),
                suite_name="Suite",
                test_suite=TestSuite(name="empty", test_cases=[]),
            )


# ==============================================================================
# 6.3 AgentEndpointConfig
# ==============================================================================


class TestAgentEndpointConfigSchema:
    """AgentEndpointConfig 스키마 테스트."""

    def test_agent_config_valid(self):
        """유효한 URL, API 키로 생성 성공."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="sk-test-key-123",
        )
        assert str(config.url) == "https://agent.example.com/api"
        assert config.api_key == "sk-test-key-123"

    def test_agent_config_invalid_url(self):
        """유효하지 않은 URL -> ValidationError."""
        with pytest.raises(ValidationError):
            AgentEndpointConfig(url="not-a-url", api_key="key")

    def test_agent_config_empty_api_key(self):
        """api_key="" -> ValidationError (min_length=1)."""
        with pytest.raises(ValidationError):
            AgentEndpointConfig(
                url="https://agent.example.com/api",
                api_key="",
            )

    def test_agent_config_timeout_too_low(self):
        """timeout_seconds=0 -> ValidationError (ge=1)."""
        with pytest.raises(ValidationError):
            AgentEndpointConfig(
                url="https://agent.example.com/api",
                api_key="key",
                timeout_seconds=0,
            )

    def test_agent_config_timeout_too_high(self):
        """timeout_seconds=61 -> ValidationError (le=60)."""
        with pytest.raises(ValidationError):
            AgentEndpointConfig(
                url="https://agent.example.com/api",
                api_key="key",
                timeout_seconds=61,
            )

    def test_agent_config_default_timeout(self):
        """timeout_seconds 생략 -> 기본값 10."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="key",
        )
        assert config.timeout_seconds == 10


# ==============================================================================
# 6.4 AgentEndpointConfig.mask_api_key()
# ==============================================================================


class TestMaskApiKey:
    """mask_api_key() 경계값 테스트."""

    def test_mask_api_key_long(self):
        """14자 키 -> 앞 4자 + "****"."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="sk-1234abcdefgh",
        )
        assert config.mask_api_key() == "sk-1****"

    def test_mask_api_key_exactly_four(self):
        """정확히 4자 -> 전체 + "****"."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="abcd",
        )
        assert config.mask_api_key() == "abcd****"

    def test_mask_api_key_short(self):
        """3자 미만 -> 전체 + "****"."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="abc",
        )
        assert config.mask_api_key() == "abc****"

    def test_mask_api_key_single_char(self):
        """1자 -> 전체 + "****"."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="x",
        )
        assert config.mask_api_key() == "x****"


# ==============================================================================
# 6.5 AgentConnectionResult
# ==============================================================================


class TestAgentConnectionResultSchema:
    """AgentConnectionResult 스키마 테스트."""

    def test_connection_result_success(self):
        """성공 결과 생성."""
        result = AgentConnectionResult(
            reachable=True,
            status_code=200,
            latency_ms=100.5,
            masked_api_key="sk-1****",
        )
        assert result.reachable is True
        assert result.status_code == 200
        assert result.latency_ms == 100.5

    def test_connection_result_failure(self):
        """실패 결과 생성."""
        result = AgentConnectionResult(
            reachable=False,
            error_message="timeout",
            masked_api_key="sk-1****",
        )
        assert result.reachable is False
        assert result.error_message == "timeout"

    def test_connection_result_optional_fields(self):
        """status_code, latency_ms, error_message가 None일 수 있음."""
        result = AgentConnectionResult(
            reachable=False,
            masked_api_key="sk-1****",
        )
        assert result.status_code is None
        assert result.latency_ms is None
        assert result.error_message is None


# ==============================================================================
# 6.6 TestSuiteLoadResponse / TestSuiteUploadResponse
# ==============================================================================


class TestResponseSchemas:
    """응답 스키마 테스트."""

    def test_load_response_valid(self):
        """TestSuiteLoadResponse 정상 생성."""
        resp = TestSuiteLoadResponse(
            suite_id=uuid4(),
            name="Suite",
            total_cases=5,
            artifact_path="test-suites/abc.json",
        )
        assert resp.total_cases == 5
        assert "test-suites/" in resp.artifact_path

    def test_upload_response_valid(self):
        """TestSuiteUploadResponse 정상 생성."""
        resp = TestSuiteUploadResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/xyz.json",
            total_cases=3,
        )
        assert resp.total_cases == 3
