"""에러 핸들러 통합 테스트.

FastAPI TestClient를 통해 실제 HTTP 요청으로 에러 핸들러가
APIResponse 형식의 응답을 반환하는지 검증한다.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from core.exceptions import (
    CostLimitExceededError,
    DataGenerationError,
    EvaluationError,
    ExternalServiceError,
    LLMAPIError,
    OptimizationError,
    PipelineError,
    PromptfooExecutionError,
    PromptfooTimeoutError,
    RedTeamError,
    StorageError,
    ValidationError,
)


@pytest.fixture()
def error_test_app(test_settings):
    """에러 테스트용 FastAPI 앱과 TestClient 생성."""
    application = create_app(settings=test_settings)

    # 각 예외 유형에 대한 테스트 엔드포인트 등록
    @application.get("/test/data-generation-error")
    async def raise_data_gen():
        raise DataGenerationError(
            message="Data generation failed",
            error_code="DATA_GEN_FAILED",
            details={"step": "parsing"},
        )

    @application.get("/test/validation-error")
    async def raise_validation():
        raise ValidationError(
            message="Validation failed",
            error_code="VALIDATION_FAILED",
        )

    @application.get("/test/evaluation-error")
    async def raise_evaluation():
        raise EvaluationError(
            message="Evaluation failed",
            error_code="EVAL_FAILED",
        )

    @application.get("/test/redteam-error")
    async def raise_redteam():
        raise RedTeamError(
            message="Red team test failed",
            error_code="REDTEAM_FAILED",
        )

    @application.get("/test/optimization-error")
    async def raise_optimization():
        raise OptimizationError(
            message="Optimization failed",
            error_code="OPT_FAILED",
        )

    @application.get("/test/pipeline-error")
    async def raise_pipeline():
        raise PipelineError(
            message="Pipeline failed",
            error_code="PIPELINE_FAILED",
        )

    @application.get("/test/storage-error")
    async def raise_storage():
        raise StorageError(
            message="Storage unavailable",
            error_code="STORAGE_UNAVAILABLE",
            details={"bucket": "test-bucket"},
        )

    @application.get("/test/external-service-error")
    async def raise_external():
        raise ExternalServiceError(
            message="External service failed",
            error_code="EXTERNAL_FAILED",
        )

    @application.get("/test/promptfoo-execution-error")
    async def raise_promptfoo_exec():
        raise PromptfooExecutionError(
            message="Promptfoo CLI failed",
            error_code="PROMPTFOO_EXEC_FAILED",
        )

    @application.get("/test/promptfoo-timeout-error")
    async def raise_promptfoo_timeout():
        raise PromptfooTimeoutError(
            message="Promptfoo timed out",
            error_code="PROMPTFOO_TIMEOUT",
        )

    @application.get("/test/llmapi-error")
    async def raise_llmapi():
        raise LLMAPIError(
            message="LLM API call failed",
            error_code="LLM_API_FAILED",
        )

    @application.get("/test/cost-limit-error")
    async def raise_cost_limit():
        raise CostLimitExceededError(
            message="Cost limit exceeded",
            error_code="COST_LIMIT_EXCEEDED",
            details={"limit_usd": 50.0, "current_usd": 55.0},
        )

    @application.get("/test/unhandled-exception")
    async def raise_unhandled():
        raise RuntimeError("Unexpected error with sensitive info")

    return TestClient(application, raise_server_exceptions=False)


class TestErrorHandlerAPIResponseFormat:
    """에러 응답이 APIResponse 형식을 따르는지 검증."""

    def test_apiresponse_format_fields(self, error_test_app) -> None:
        """에러 응답에 status, data, error, metadata 필드가 포함된다."""
        response = error_test_app.get("/test/data-generation-error")
        body = response.json()

        assert "status" in body
        assert "data" in body
        assert "error" in body
        assert "metadata" in body

    def test_error_object_has_code_message_details(self, error_test_app) -> None:
        """에러 객체에 code, message, details가 포함된다."""
        response = error_test_app.get("/test/storage-error")
        body = response.json()

        assert body["error"]["code"] == "STORAGE_UNAVAILABLE"
        assert body["error"]["message"] == "Storage unavailable"
        assert body["error"]["details"] == {"bucket": "test-bucket"}

    def test_status_is_error(self, error_test_app) -> None:
        """status 필드가 'error'이다."""
        response = error_test_app.get("/test/validation-error")
        body = response.json()
        assert body["status"] == "error"

    def test_data_is_null(self, error_test_app) -> None:
        """data 필드가 null이다."""
        response = error_test_app.get("/test/validation-error")
        body = response.json()
        assert body["data"] is None

    def test_metadata_is_null(self, error_test_app) -> None:
        """metadata 필드가 null이다."""
        response = error_test_app.get("/test/validation-error")
        body = response.json()
        assert body["metadata"] is None


class TestModuleExceptionsReturn400:
    """모듈별 예외가 HTTP 400을 반환하는지 검증."""

    @pytest.mark.parametrize(
        "path,expected_code",
        [
            ("/test/data-generation-error", "DATA_GEN_FAILED"),
            ("/test/validation-error", "VALIDATION_FAILED"),
            ("/test/evaluation-error", "EVAL_FAILED"),
            ("/test/redteam-error", "REDTEAM_FAILED"),
            ("/test/optimization-error", "OPT_FAILED"),
            ("/test/pipeline-error", "PIPELINE_FAILED"),
        ],
    )
    def test_returns_400(self, error_test_app, path: str, expected_code: str) -> None:
        """모듈별 예외가 HTTP 400을 반환한다."""
        response = error_test_app.get(path)
        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == expected_code


class TestInfraExceptionsReturn502:
    """인프라 예외가 HTTP 502를 반환하는지 검증."""

    @pytest.mark.parametrize(
        "path,expected_code",
        [
            ("/test/storage-error", "STORAGE_UNAVAILABLE"),
            ("/test/external-service-error", "EXTERNAL_FAILED"),
            ("/test/promptfoo-execution-error", "PROMPTFOO_EXEC_FAILED"),
            ("/test/promptfoo-timeout-error", "PROMPTFOO_TIMEOUT"),
            ("/test/llmapi-error", "LLM_API_FAILED"),
        ],
    )
    def test_returns_502(self, error_test_app, path: str, expected_code: str) -> None:
        """인프라 예외가 HTTP 502를 반환한다."""
        response = error_test_app.get(path)
        assert response.status_code == 502
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == expected_code


class TestCostLimitReturns429:
    """CostLimitExceededError가 HTTP 429를 반환하는지 검증."""

    def test_returns_429(self, error_test_app) -> None:
        """CostLimitExceededError가 HTTP 429를 반환한다."""
        response = error_test_app.get("/test/cost-limit-error")
        assert response.status_code == 429
        body = response.json()
        assert body["error"]["code"] == "COST_LIMIT_EXCEEDED"
        assert body["error"]["details"] == {"limit_usd": 50.0, "current_usd": 55.0}


class TestUnhandledExceptionReturns500:
    """미처리 예외가 HTTP 500을 반환하는지 검증."""

    def test_returns_500(self, error_test_app) -> None:
        """미처리 예외가 HTTP 500을 반환한다."""
        response = error_test_app.get("/test/unhandled-exception")
        assert response.status_code == 500

    def test_apiresponse_format(self, error_test_app) -> None:
        """미처리 예외 응답이 APIResponse 형식을 따른다."""
        response = error_test_app.get("/test/unhandled-exception")
        body = response.json()
        assert body["status"] == "error"
        assert body["data"] is None
        assert body["metadata"] is None
        assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"

    def test_hides_sensitive_info(self, error_test_app) -> None:
        """미처리 예외 응답에 원본 에러 메시지가 노출되지 않는다."""
        response = error_test_app.get("/test/unhandled-exception")
        body = response.json()
        assert "sensitive info" not in body["error"]["message"]
        assert "Unexpected error" not in body["error"]["message"]


class TestHealthEndpointWithErrorHandlers:
    """에러 핸들러 등록 후에도 헬스체크가 정상 동작하는지 검증."""

    def test_health_still_works(self, error_test_app) -> None:
        """헬스체크 엔드포인트가 여전히 200을 반환한다."""
        response = error_test_app.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
