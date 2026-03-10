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

    def test_agent_config_none_api_key(self):
        """api_key=None -> 성공 (Optional)."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key=None,
        )
        assert config.api_key is None

    def test_agent_config_default_api_key_none(self):
        """api_key 생략 -> 기본값 None."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
        )
        assert config.api_key is None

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

    def test_mask_api_key_none(self):
        """api_key=None -> "(자동)" 반환."""
        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key=None,
        )
        assert config.mask_api_key() == "(자동)"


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


# ==============================================================================
# Story 3.7 비동기 스키마
# ==============================================================================


class TestTaskStatusResponseSchema:
    """TaskStatusResponse 스키마 테스트."""

    def test_valid_creation(self):
        """모든 필드로 정상 생성."""
        from modules.m2.schemas import TaskStatusResponse

        resp = TaskStatusResponse(
            task_id="celery-task-123",
            state="PROGRESS",
            progress={"step": "evaluating", "completed": 3, "total": 10},
        )
        assert resp.task_id == "celery-task-123"
        assert resp.state == "PROGRESS"
        assert resp.progress["completed"] == 3

    def test_optional_fields_default_none(self):
        """progress, result, error가 기본값 None이다."""
        from modules.m2.schemas import TaskStatusResponse

        resp = TaskStatusResponse(task_id="test", state="PENDING")
        assert resp.progress is None
        assert resp.result is None
        assert resp.error is None

    def test_failure_with_error(self):
        """FAILURE 상태에서 error 정보를 담을 수 있다."""
        from modules.m2.schemas import TaskStatusResponse

        resp = TaskStatusResponse(
            task_id="fail-task",
            state="FAILURE",
            error={"code": "EVAL_FAILED", "message": "평가 실패"},
        )
        assert resp.error["code"] == "EVAL_FAILED"


class TestAsyncTaskSubmitResponseSchema:
    """AsyncTaskSubmitResponse 스키마 테스트."""

    def test_valid_creation(self):
        """task_id, evaluation_run_id로 정상 생성."""
        from modules.m2.schemas import AsyncTaskSubmitResponse

        resp = AsyncTaskSubmitResponse(
            task_id="celery-123",
            evaluation_run_id=uuid4(),
        )
        assert resp.task_id == "celery-123"
        assert resp.status == "submitted"

    def test_missing_task_id_raises(self):
        """task_id 누락 시 ValidationError."""
        from modules.m2.schemas import AsyncTaskSubmitResponse

        with pytest.raises(ValidationError):
            AsyncTaskSubmitResponse(evaluation_run_id=uuid4())


class TestAsyncEvaluationRequestSchema:
    """AsyncEvaluationRequest 스키마 테스트."""

    def test_valid_creation(self):
        """유효한 요청 정상 생성."""
        from modules.m2.schemas import AsyncEvaluationRequest

        req = AsyncEvaluationRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            metric_names=["context_precision", "context_recall"],
            agent_endpoint="http://agent:8080/predict",
        )
        assert len(req.metric_names) == 2

    def test_empty_metric_names_raises(self):
        """metric_names 빈 리스트 시 ValidationError."""
        from modules.m2.schemas import AsyncEvaluationRequest

        with pytest.raises(ValidationError):
            AsyncEvaluationRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                metric_names=[],
            )

    def test_default_agent_endpoint(self):
        """agent_endpoint 기본값이 'async'이다."""
        from modules.m2.schemas import AsyncEvaluationRequest

        req = AsyncEvaluationRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            metric_names=["context_precision"],
        )
        assert req.agent_endpoint == "async"


class TestAsyncRedTeamRequestSchema:
    """AsyncRedTeamRequest 스키마 테스트."""

    def test_valid_creation(self):
        """유효한 요청 정상 생성."""
        from modules.m2.schemas import AsyncRedTeamRequest

        req = AsyncRedTeamRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            target_url="http://agent:8080/predict",
            categories=["pii", "jailbreak"],
            num_tests=10,
        )
        assert len(req.categories) == 2
        assert req.num_tests == 10

    def test_empty_categories_raises(self):
        """categories 빈 리스트 시 ValidationError."""
        from modules.m2.schemas import AsyncRedTeamRequest

        with pytest.raises(ValidationError):
            AsyncRedTeamRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                target_url="http://agent:8080/predict",
                categories=[],
            )

    def test_num_tests_range(self):
        """num_tests는 1~100 범위여야 한다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        with pytest.raises(ValidationError):
            AsyncRedTeamRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                target_url="http://agent:8080/predict",
                categories=["pii"],
                num_tests=0,
            )

    def test_timeout_range(self):
        """timeout은 60~86400 범위여야 한다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        with pytest.raises(ValidationError):
            AsyncRedTeamRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                target_url="http://agent:8080/predict",
                categories=["pii"],
                timeout=10,
            )

    def test_defaults(self):
        """기본값: num_tests=1, timeout=3600, target_label='test-agent'."""
        from modules.m2.schemas import AsyncRedTeamRequest

        req = AsyncRedTeamRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            target_url="http://agent:8080/predict",
            categories=["pii"],
        )
        assert req.num_tests == 1
        assert req.timeout == 3600
        assert req.target_label == "test-agent"


# ==============================================================================
# SingleCaseEvaluation 스키마
# ==============================================================================


class TestSingleCaseEvaluationRequestSchema:
    """SingleCaseEvaluationRequest 스키마 테스트."""

    def test_valid_creation(self):
        """유효한 요청 정상 생성."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        req = SingleCaseEvaluationRequest(
            suite_id=uuid4(),
            case_index=0,
            metric_names=["context_precision"],
            agent_url="http://test-agent:8100/chat",
            actual_response="전문가 평가 응답",
        )
        assert req.case_index == 0
        assert len(req.metric_names) == 1
        assert req.agent_url == "http://test-agent:8100/chat"
        assert req.actual_response == "전문가 평가 응답"

    def test_actual_response_defaults_to_none(self):
        """actual_response 미지정 시 None."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        req = SingleCaseEvaluationRequest(
            suite_id=uuid4(),
            case_index=0,
            metric_names=["context_precision"],
            agent_url="http://test-agent:8100/chat",
        )
        assert req.actual_response is None

    def test_negative_case_index_raises(self):
        """case_index < 0 -> ValidationError."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        with pytest.raises(ValidationError):
            SingleCaseEvaluationRequest(
                suite_id=uuid4(),
                case_index=-1,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )

    def test_empty_metric_names_raises(self):
        """metric_names 빈 리스트 -> ValidationError."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        with pytest.raises(ValidationError):
            SingleCaseEvaluationRequest(
                suite_id=uuid4(),
                case_index=0,
                metric_names=[],
                agent_url="http://test-agent:8100/chat",
            )

    def test_missing_agent_url_raises(self):
        """agent_url 누락 -> ValidationError."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        with pytest.raises(ValidationError):
            SingleCaseEvaluationRequest(
                suite_id=uuid4(),
                case_index=0,
                metric_names=["context_precision"],
            )

    def test_empty_agent_url_raises(self):
        """agent_url 빈 문자열 -> ValidationError."""
        from modules.m2.schemas import SingleCaseEvaluationRequest

        with pytest.raises(ValidationError):
            SingleCaseEvaluationRequest(
                suite_id=uuid4(),
                case_index=0,
                metric_names=["context_precision"],
                agent_url="",
            )


class TestSingleCaseEvaluationResponseSchema:
    """SingleCaseEvaluationResponse 스키마 테스트."""

    def test_valid_creation(self):
        """유효한 응답 정상 생성."""
        from modules.m2.schemas import SingleCaseEvaluationResponse

        resp = SingleCaseEvaluationResponse(
            case_index=0,
            testcase_id="abc-123",
            query="RAG 품질이란?",
            actual_response="Precision 등 여러 메트릭으로 측정합니다",
            expected_response="검색 품질을 측정하는 메트릭입니다",
            metrics={"context_precision": 0.85, "context_recall": None},
            pass_status=True,
            system_time_ms=10.5,
            agent_time_ms=45.0,
            llm_time_ms=200.0,
        )
        assert resp.case_index == 0
        assert resp.query == "RAG 품질이란?"
        assert resp.actual_response == "Precision 등 여러 메트릭으로 측정합니다"
        assert resp.expected_response == "검색 품질을 측정하는 메트릭입니다"
        assert resp.metrics["context_precision"] == 0.85
        assert resp.metrics["context_recall"] is None
        assert resp.pass_status is True
        assert resp.agent_time_ms == 45.0

    def test_expected_response_nullable(self):
        """expected_response=None도 허용."""
        from modules.m2.schemas import SingleCaseEvaluationResponse

        resp = SingleCaseEvaluationResponse(
            case_index=1,
            testcase_id="def-456",
            query="테스트 질문",
            actual_response="에이전트 응답",
            expected_response=None,
            metrics={"faithfulness": 0.9},
            pass_status=True,
            system_time_ms=5.0,
            agent_time_ms=0.0,
            llm_time_ms=100.0,
        )
        assert resp.expected_response is None


# ==============================================================================
# TestSuiteListItem source_document_path 필드 검증 (hotfix_rag-document-path AC-4)
# ==============================================================================


class TestTestSuiteListItemSourceDocumentPath:
    """TestSuiteListItem.source_document_path 필드 검증."""

    def test_source_document_path_default_none(self) -> None:
        """source_document_path 미지정 시 기본값 None."""
        from datetime import datetime, timezone
        from uuid import uuid4

        from modules.m2.schemas import TestSuiteListItem

        item = TestSuiteListItem(
            id=uuid4(),
            name="Test Suite",
            total_cases=10,
            created_at=datetime.now(timezone.utc),
        )
        assert item.source_document_path is None

    def test_source_document_path_with_value(self) -> None:
        """source_document_path 명시 시 올바르게 저장."""
        from datetime import datetime, timezone
        from uuid import uuid4

        from modules.m2.schemas import TestSuiteListItem

        path = "datasets/exp1/corpus.parquet"
        item = TestSuiteListItem(
            id=uuid4(),
            name="Test Suite",
            total_cases=10,
            created_at=datetime.now(timezone.utc),
            source_document_path=path,
        )
        assert item.source_document_path == path

    def test_source_document_path_in_model_fields(self) -> None:
        """source_document_path가 TestSuiteListItem의 model_fields에 존재한다."""
        from modules.m2.schemas import TestSuiteListItem

        assert "source_document_path" in TestSuiteListItem.model_fields


# ==============================================================================
# Hotfix: RedTeamRequest plugin_num_tests 필드 (AC-1)
# ==============================================================================


class TestRedTeamRequestPluginNumTests:
    """RedTeamRequest.plugin_num_tests 필드 검증."""

    def test_plugin_num_tests_default_empty_dict(self) -> None:
        """plugin_num_tests 미지정 시 빈 dict."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
        )
        assert req.plugin_num_tests == {}

    def test_plugin_num_tests_with_values(self) -> None:
        """plugin_num_tests 명시 시 올바르게 저장."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
            plugin_num_tests={"pii:direct": 10, "pii:session": 5},
        )
        assert req.plugin_num_tests == {"pii:direct": 10, "pii:session": 5}

    def test_num_tests_default_changed_to_1(self) -> None:
        """num_tests 기본값이 1로 변경됨."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
        )
        assert req.num_tests == 1

    def test_num_tests_fallback_when_plugin_num_tests_empty(self) -> None:
        """plugin_num_tests가 빈 dict일 때 num_tests가 폴백으로 사용됨."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
            num_tests=3,
            plugin_num_tests={},
        )
        assert req.num_tests == 3
        assert req.plugin_num_tests == {}


class TestAsyncRedTeamRequestPluginNumTests:
    """AsyncRedTeamRequest.plugin_num_tests 필드 검증."""

    def test_plugin_num_tests_default_empty_dict(self) -> None:
        """plugin_num_tests 미지정 시 빈 dict."""
        from modules.m2.schemas import AsyncRedTeamRequest

        req = AsyncRedTeamRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            target_url="http://agent:8080/chat",
            categories=["pii"],
        )
        assert req.plugin_num_tests == {}

    def test_plugin_num_tests_with_values(self) -> None:
        """plugin_num_tests 명시 시 올바르게 저장."""
        from modules.m2.schemas import AsyncRedTeamRequest

        req = AsyncRedTeamRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            target_url="http://agent:8080/chat",
            categories=["pii"],
            plugin_num_tests={"pii:direct": 10},
        )
        assert req.plugin_num_tests == {"pii:direct": 10}

    def test_num_tests_default_changed_to_1(self) -> None:
        """num_tests 기본값이 1로 변경됨."""
        from modules.m2.schemas import AsyncRedTeamRequest

        req = AsyncRedTeamRequest(
            experiment_id=uuid4(),
            suite_id=uuid4(),
            target_url="http://agent:8080/chat",
            categories=["pii"],
        )
        assert req.num_tests == 1


# ==============================================================================
# CR v1 이슈 3: plugin_num_tests 입력 검증 (VALID_PLUGIN_IDS, 값 범위)
# ==============================================================================


class TestRedTeamRequestPluginValidation:
    """RedTeamRequest.plugin_num_tests 유효성 검증 테스트."""

    def test_invalid_plugin_id_rejected(self) -> None:
        """유효하지 않은 플러그인 ID는 거부된다."""
        import pytest

        from modules.m2.schemas import RedTeamRequest

        with pytest.raises(ValueError, match="유효하지 않은 플러그인 ID"):
            RedTeamRequest(
                target_url="http://agent:8080/chat",
                categories=["pii"],
                plugin_num_tests={"invalid_plugin": 5},
            )

    def test_value_below_range_rejected(self) -> None:
        """값이 1 미만이면 거부된다."""
        import pytest

        from modules.m2.schemas import RedTeamRequest

        with pytest.raises(ValueError, match="1~100 범위"):
            RedTeamRequest(
                target_url="http://agent:8080/chat",
                categories=["pii"],
                plugin_num_tests={"pii:direct": 0},
            )

    def test_value_above_range_rejected(self) -> None:
        """값이 100 초과이면 거부된다."""
        import pytest

        from modules.m2.schemas import RedTeamRequest

        with pytest.raises(ValueError, match="1~100 범위"):
            RedTeamRequest(
                target_url="http://agent:8080/chat",
                categories=["pii"],
                plugin_num_tests={"pii:direct": 101},
            )

    def test_valid_plugin_ids_accepted(self) -> None:
        """모든 유효 플러그인 ID가 수용된다."""
        from modules.m2.schemas import VALID_PLUGIN_IDS, RedTeamRequest

        pnt = dict.fromkeys(VALID_PLUGIN_IDS, 1)
        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
            plugin_num_tests=pnt,
        )
        assert len(req.plugin_num_tests) == len(VALID_PLUGIN_IDS)

    def test_boundary_values_accepted(self) -> None:
        """경계값 1과 100이 수용된다."""
        from modules.m2.schemas import RedTeamRequest

        req = RedTeamRequest(
            target_url="http://agent:8080/chat",
            categories=["pii"],
            plugin_num_tests={"pii:direct": 1, "pii:session": 100},
        )
        assert req.plugin_num_tests["pii:direct"] == 1
        assert req.plugin_num_tests["pii:session"] == 100


class TestAsyncRedTeamRequestPluginValidation:
    """AsyncRedTeamRequest.plugin_num_tests 유효성 검증 테스트."""

    def test_invalid_plugin_id_rejected(self) -> None:
        """유효하지 않은 플러그인 ID는 거부된다."""
        import pytest

        from modules.m2.schemas import AsyncRedTeamRequest

        with pytest.raises(ValueError, match="유효하지 않은 플러그인 ID"):
            AsyncRedTeamRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                target_url="http://agent:8080/chat",
                categories=["pii"],
                plugin_num_tests={"nonexistent": 5},
            )

    def test_value_out_of_range_rejected(self) -> None:
        """값 범위 밖이면 거부된다."""
        import pytest

        from modules.m2.schemas import AsyncRedTeamRequest

        with pytest.raises(ValueError, match="1~100 범위"):
            AsyncRedTeamRequest(
                experiment_id=uuid4(),
                suite_id=uuid4(),
                target_url="http://agent:8080/chat",
                categories=["pii"],
                plugin_num_tests={"pii:direct": 200},
            )
