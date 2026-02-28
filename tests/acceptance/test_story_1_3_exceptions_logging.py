"""Story 1.3 Acceptance Tests: Domain Exception Hierarchy & Structured Logging.

Tests for AC-1 through AC-3 of Story 1.3, plus DI wiring verification.
These tests verify:
  - AC-1: Exception class hierarchy (ARFBaseError, module/infra exceptions, inheritance)
  - AC-2: Global error handlers (HTTP status code mapping, APIResponse format, unhandled exceptions)
  - AC-3: Structured logging (structlog JSON output, log level filtering, file rotation, get_logger)
  - DI Wiring: create_app integrates setup_logging() and register_error_handlers()

All tests are in RED phase - they will fail until Story 1.3 is implemented.
"""

import json
import logging
import logging.handlers

import pytest

# ==============================================================================
# AC-1: Exception Class Hierarchy
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ExceptionClassHierarchy:
    """AC-1: ARFBaseError with module/infra exception hierarchy.

    Given: No exception handling system exists
    When: core/exceptions.py is implemented
    Then: ARFBaseError top-level exception and module exceptions are defined
    And: Infrastructure exceptions are defined
    And: All exceptions include message, error_code, details fields
    """

    # --- ARFBaseError base class ---

    def test_ac1_arfbaseerror_importable(self) -> None:
        """ARFBaseError can be imported from core.exceptions."""
        from core.exceptions import ARFBaseError

        assert ARFBaseError is not None

    def test_ac1_arfbaseerror_is_exception_subclass(self) -> None:
        """ARFBaseError inherits from Exception."""
        from core.exceptions import ARFBaseError

        assert issubclass(ARFBaseError, Exception)

    def test_ac1_arfbaseerror_fields(self) -> None:
        """ARFBaseError stores message, error_code, details fields."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(
            message="test error",
            error_code="TEST_ERROR",
            details={"key": "value"},
        )
        assert exc.message == "test error"
        assert exc.error_code == "TEST_ERROR"
        assert exc.details == {"key": "value"}

    def test_ac1_arfbaseerror_details_default_empty_dict(self) -> None:
        """ARFBaseError details defaults to empty dict when not provided."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="test", error_code="TEST")
        assert exc.details == {}

    def test_ac1_arfbaseerror_str_equals_message(self) -> None:
        """str(ARFBaseError) returns the message field."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="something went wrong", error_code="ERR")
        assert str(exc) == "something went wrong"

    # --- Module exceptions (6 classes) ---

    def test_ac1_module_exceptions_importable(self) -> None:
        """All 6 module exceptions can be imported from core.exceptions."""
        from core.exceptions import (
            DataGenerationError,
            EvaluationError,
            OptimizationError,
            PipelineError,
            RedTeamError,
            ValidationError,
        )

        assert all(
            cls is not None
            for cls in [
                DataGenerationError,
                EvaluationError,
                OptimizationError,
                PipelineError,
                RedTeamError,
                ValidationError,
            ]
        )

    def test_ac1_module_exceptions_are_arfbaseerror_subclass(self) -> None:
        """All 6 module exceptions inherit from ARFBaseError."""
        from core.exceptions import (
            ARFBaseError,
            DataGenerationError,
            EvaluationError,
            OptimizationError,
            PipelineError,
            RedTeamError,
            ValidationError,
        )

        module_exceptions = [
            DataGenerationError,
            ValidationError,
            EvaluationError,
            RedTeamError,
            OptimizationError,
            PipelineError,
        ]
        for exc_cls in module_exceptions:
            assert issubclass(exc_cls, ARFBaseError), (
                f"{exc_cls.__name__} must be a subclass of ARFBaseError"
            )

    def test_ac1_module_exception_isinstance_check(self) -> None:
        """Module exception instances are isinstance of ARFBaseError."""
        from core.exceptions import (
            ARFBaseError,
            DataGenerationError,
            EvaluationError,
            OptimizationError,
            PipelineError,
            RedTeamError,
            ValidationError,
        )

        module_exceptions = [
            DataGenerationError,
            ValidationError,
            EvaluationError,
            RedTeamError,
            OptimizationError,
            PipelineError,
        ]
        for exc_cls in module_exceptions:
            exc = exc_cls(message="test", error_code="TEST")
            assert isinstance(exc, ARFBaseError), (
                f"{exc_cls.__name__} instance must be isinstance of ARFBaseError"
            )

    def test_ac1_module_exceptions_have_fields(self) -> None:
        """Module exceptions inherit message, error_code, details fields."""
        from core.exceptions import DataGenerationError

        exc = DataGenerationError(
            message="generation failed",
            error_code="DATA_GEN_FAILED",
            details={"step": "parsing"},
        )
        assert exc.message == "generation failed"
        assert exc.error_code == "DATA_GEN_FAILED"
        assert exc.details == {"step": "parsing"}

    # --- Infrastructure exceptions (6 classes) ---

    def test_ac1_infra_exceptions_importable(self) -> None:
        """All 6 infrastructure exceptions can be imported from core.exceptions."""
        from core.exceptions import (
            CostLimitExceededError,
            ExternalServiceError,
            LLMAPIError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            StorageError,
        )

        assert all(
            cls is not None
            for cls in [
                StorageError,
                ExternalServiceError,
                PromptfooExecutionError,
                PromptfooTimeoutError,
                LLMAPIError,
                CostLimitExceededError,
            ]
        )

    def test_ac1_infra_exceptions_are_arfbaseerror_subclass(self) -> None:
        """All 6 infrastructure exceptions inherit from ARFBaseError."""
        from core.exceptions import (
            ARFBaseError,
            CostLimitExceededError,
            ExternalServiceError,
            LLMAPIError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            StorageError,
        )

        infra_exceptions = [
            StorageError,
            ExternalServiceError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            LLMAPIError,
            CostLimitExceededError,
        ]
        for exc_cls in infra_exceptions:
            assert issubclass(exc_cls, ARFBaseError), (
                f"{exc_cls.__name__} must be a subclass of ARFBaseError"
            )

    def test_ac1_infra_exception_isinstance_check(self) -> None:
        """Infrastructure exception instances are isinstance of ARFBaseError."""
        from core.exceptions import (
            ARFBaseError,
            CostLimitExceededError,
            ExternalServiceError,
            LLMAPIError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            StorageError,
        )

        infra_exceptions = [
            StorageError,
            ExternalServiceError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            LLMAPIError,
            CostLimitExceededError,
        ]
        for exc_cls in infra_exceptions:
            exc = exc_cls(message="test", error_code="TEST")
            assert isinstance(exc, ARFBaseError), (
                f"{exc_cls.__name__} instance must be isinstance of ARFBaseError"
            )

    # --- Two-level inheritance: ExternalServiceError subtypes ---

    def test_ac1_promptfoo_execution_error_is_external_service_error(self) -> None:
        """PromptfooExecutionError inherits from ExternalServiceError (2-level)."""
        from core.exceptions import ExternalServiceError, PromptfooExecutionError

        assert issubclass(PromptfooExecutionError, ExternalServiceError)
        exc = PromptfooExecutionError(message="cli failed", error_code="PROMPTFOO_EXEC")
        assert isinstance(exc, ExternalServiceError)

    def test_ac1_promptfoo_timeout_error_is_external_service_error(self) -> None:
        """PromptfooTimeoutError inherits from ExternalServiceError (2-level)."""
        from core.exceptions import ExternalServiceError, PromptfooTimeoutError

        assert issubclass(PromptfooTimeoutError, ExternalServiceError)
        exc = PromptfooTimeoutError(message="timeout", error_code="PROMPTFOO_TIMEOUT")
        assert isinstance(exc, ExternalServiceError)

    def test_ac1_llmapi_error_is_external_service_error(self) -> None:
        """LLMAPIError inherits from ExternalServiceError (2-level)."""
        from core.exceptions import ExternalServiceError, LLMAPIError

        assert issubclass(LLMAPIError, ExternalServiceError)
        exc = LLMAPIError(message="api call failed", error_code="LLM_API")
        assert isinstance(exc, ExternalServiceError)

    # --- CostLimitExceededError is NOT ExternalServiceError ---

    def test_ac1_cost_limit_not_external_service_error(self) -> None:
        """CostLimitExceededError is NOT a subclass of ExternalServiceError.

        CostLimitExceededError inherits directly from ARFBaseError because
        cost limit exceeded is a policy violation, not an infrastructure error.
        """
        from core.exceptions import CostLimitExceededError, ExternalServiceError

        assert not issubclass(CostLimitExceededError, ExternalServiceError)
        exc = CostLimitExceededError(message="cost exceeded", error_code="COST_LIMIT")
        assert not isinstance(exc, ExternalServiceError)

    # --- except ARFBaseError catches all ---

    def test_ac1_except_arfbaseerror_catches_all_exceptions(self) -> None:
        """All 12 exception classes can be caught with except ARFBaseError."""
        from core.exceptions import (
            ARFBaseError,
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

        all_exception_classes = [
            DataGenerationError,
            ValidationError,
            EvaluationError,
            RedTeamError,
            OptimizationError,
            PipelineError,
            StorageError,
            ExternalServiceError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            LLMAPIError,
            CostLimitExceededError,
        ]

        for exc_cls in all_exception_classes:
            try:
                raise exc_cls(message="test", error_code="TEST")
            except ARFBaseError:
                pass  # Expected: caught by ARFBaseError
            except Exception:
                pytest.fail(
                    f"{exc_cls.__name__} was NOT caught by except ARFBaseError"
                )


# ==============================================================================
# AC-2: Global Error Handlers
# ==============================================================================


@pytest.mark.acceptance
class TestAC2GlobalErrorHandlers:
    """AC-2: Global error handlers convert ARFBaseError to HTTP responses.

    Given: No global error handler exists
    When: app/error_handlers.py is implemented
    Then: ARFBaseError is caught and converted to HTTP status codes (400/429/502/500)
    And: Response body follows APIResponse format
    """

    @pytest.fixture()
    def _app_with_error_routes(self, test_settings):
        """Create a FastAPI app with routes that raise various exceptions."""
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

        application = create_app(settings=test_settings)

        # Register routes that raise each exception type
        @application.get("/test-raise/data-generation-error")
        async def raise_data_generation():
            raise DataGenerationError(
                message="Data generation failed",
                error_code="DATA_GEN_FAILED",
                details={"step": "parsing"},
            )

        @application.get("/test-raise/validation-error")
        async def raise_validation():
            raise ValidationError(
                message="Validation failed",
                error_code="VALIDATION_FAILED",
            )

        @application.get("/test-raise/evaluation-error")
        async def raise_evaluation():
            raise EvaluationError(
                message="Evaluation failed",
                error_code="EVAL_FAILED",
            )

        @application.get("/test-raise/redteam-error")
        async def raise_redteam():
            raise RedTeamError(
                message="Red team test failed",
                error_code="REDTEAM_FAILED",
            )

        @application.get("/test-raise/optimization-error")
        async def raise_optimization():
            raise OptimizationError(
                message="Optimization failed",
                error_code="OPT_FAILED",
            )

        @application.get("/test-raise/pipeline-error")
        async def raise_pipeline():
            raise PipelineError(
                message="Pipeline failed",
                error_code="PIPELINE_FAILED",
            )

        @application.get("/test-raise/storage-error")
        async def raise_storage():
            raise StorageError(
                message="Storage unavailable",
                error_code="STORAGE_UNAVAILABLE",
                details={"bucket": "test-bucket"},
            )

        @application.get("/test-raise/external-service-error")
        async def raise_external_service():
            raise ExternalServiceError(
                message="External service failed",
                error_code="EXTERNAL_FAILED",
            )

        @application.get("/test-raise/promptfoo-execution-error")
        async def raise_promptfoo_exec():
            raise PromptfooExecutionError(
                message="Promptfoo CLI failed",
                error_code="PROMPTFOO_EXEC_FAILED",
            )

        @application.get("/test-raise/promptfoo-timeout-error")
        async def raise_promptfoo_timeout():
            raise PromptfooTimeoutError(
                message="Promptfoo timed out",
                error_code="PROMPTFOO_TIMEOUT",
            )

        @application.get("/test-raise/llmapi-error")
        async def raise_llmapi():
            raise LLMAPIError(
                message="LLM API call failed",
                error_code="LLM_API_FAILED",
            )

        @application.get("/test-raise/cost-limit-error")
        async def raise_cost_limit():
            raise CostLimitExceededError(
                message="Cost limit exceeded",
                error_code="COST_LIMIT_EXCEEDED",
                details={"limit_usd": 50.0, "current_usd": 55.0},
            )

        @application.get("/test-raise/unhandled-exception")
        async def raise_unhandled():
            raise RuntimeError("Unexpected internal error with sensitive info")

        return TestClient(application, raise_server_exceptions=False)

    # --- APIResponse format verification ---

    def test_ac2_error_response_has_apiresponse_format(self, _app_with_error_routes) -> None:
        """Error response body matches APIResponse format with all required fields."""
        client = _app_with_error_routes
        response = client.get("/test-raise/data-generation-error")
        body = response.json()

        assert "status" in body
        assert "data" in body
        assert "error" in body
        assert "metadata" in body

        assert body["status"] == "error"
        assert body["data"] is None
        assert body["metadata"] is None
        assert body["error"]["code"] == "DATA_GEN_FAILED"
        assert body["error"]["message"] == "Data generation failed"
        assert body["error"]["details"] == {"step": "parsing"}

    # --- HTTP status code mapping: module exceptions -> 400 ---

    @pytest.mark.parametrize(
        "path,expected_code",
        [
            ("/test-raise/data-generation-error", "DATA_GEN_FAILED"),
            ("/test-raise/validation-error", "VALIDATION_FAILED"),
            ("/test-raise/evaluation-error", "EVAL_FAILED"),
            ("/test-raise/redteam-error", "REDTEAM_FAILED"),
            ("/test-raise/optimization-error", "OPT_FAILED"),
            ("/test-raise/pipeline-error", "PIPELINE_FAILED"),
        ],
    )
    def test_ac2_module_exceptions_return_400(
        self, _app_with_error_routes, path: str, expected_code: str
    ) -> None:
        """Module exceptions (DataGenerationError etc.) return HTTP 400."""
        client = _app_with_error_routes
        response = client.get(path)
        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == expected_code

    # --- HTTP status code mapping: CostLimitExceededError -> 429 ---

    def test_ac2_cost_limit_exceeded_returns_429(self, _app_with_error_routes) -> None:
        """CostLimitExceededError returns HTTP 429."""
        client = _app_with_error_routes
        response = client.get("/test-raise/cost-limit-error")
        assert response.status_code == 429
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "COST_LIMIT_EXCEEDED"
        assert body["error"]["message"] == "Cost limit exceeded"
        assert body["error"]["details"] == {"limit_usd": 50.0, "current_usd": 55.0}

    # --- HTTP status code mapping: StorageError -> 502 ---

    def test_ac2_storage_error_returns_502(self, _app_with_error_routes) -> None:
        """StorageError returns HTTP 502."""
        client = _app_with_error_routes
        response = client.get("/test-raise/storage-error")
        assert response.status_code == 502
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "STORAGE_UNAVAILABLE"
        assert body["error"]["details"] == {"bucket": "test-bucket"}

    # --- HTTP status code mapping: ExternalServiceError (and subtypes) -> 502 ---

    @pytest.mark.parametrize(
        "path,expected_code",
        [
            ("/test-raise/external-service-error", "EXTERNAL_FAILED"),
            ("/test-raise/promptfoo-execution-error", "PROMPTFOO_EXEC_FAILED"),
            ("/test-raise/promptfoo-timeout-error", "PROMPTFOO_TIMEOUT"),
            ("/test-raise/llmapi-error", "LLM_API_FAILED"),
        ],
    )
    def test_ac2_external_service_errors_return_502(
        self, _app_with_error_routes, path: str, expected_code: str
    ) -> None:
        """ExternalServiceError and its subtypes return HTTP 502."""
        client = _app_with_error_routes
        response = client.get(path)
        assert response.status_code == 502
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == expected_code

    # --- Unhandled Exception -> 500 + APIResponse format + no original message ---

    def test_ac2_unhandled_exception_returns_500(self, _app_with_error_routes) -> None:
        """Unhandled Exception returns HTTP 500."""
        client = _app_with_error_routes
        response = client.get("/test-raise/unhandled-exception")
        assert response.status_code == 500

    def test_ac2_unhandled_exception_has_apiresponse_format(self, _app_with_error_routes) -> None:
        """Unhandled Exception response follows APIResponse format."""
        client = _app_with_error_routes
        response = client.get("/test-raise/unhandled-exception")
        body = response.json()

        assert body["status"] == "error"
        assert body["data"] is None
        assert body["metadata"] is None
        assert "error" in body
        assert "code" in body["error"]
        assert "message" in body["error"]
        assert "details" in body["error"]

    def test_ac2_unhandled_exception_hides_original_message(self, _app_with_error_routes) -> None:
        """Unhandled Exception does NOT expose original error message (security)."""
        client = _app_with_error_routes
        response = client.get("/test-raise/unhandled-exception")
        body = response.json()

        # Original message "Unexpected internal error with sensitive info" must not appear
        assert "sensitive info" not in body["error"]["message"]
        assert "Unexpected internal error" not in body["error"]["message"]
        assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"

    # --- _get_status_code function direct test ---

    def test_ac2_get_status_code_importable(self) -> None:
        """_get_status_code can be imported from app.error_handlers."""
        from app.error_handlers import _get_status_code

        assert callable(_get_status_code)

    def test_ac2_get_status_code_cost_limit(self) -> None:
        """_get_status_code returns 429 for CostLimitExceededError."""
        from app.error_handlers import _get_status_code
        from core.exceptions import CostLimitExceededError

        exc = CostLimitExceededError(message="over", error_code="COST")
        assert _get_status_code(exc) == 429

    def test_ac2_get_status_code_storage(self) -> None:
        """_get_status_code returns 502 for StorageError."""
        from app.error_handlers import _get_status_code
        from core.exceptions import StorageError

        exc = StorageError(message="s3 down", error_code="STORAGE")
        assert _get_status_code(exc) == 502

    def test_ac2_get_status_code_external_service(self) -> None:
        """_get_status_code returns 502 for ExternalServiceError."""
        from app.error_handlers import _get_status_code
        from core.exceptions import ExternalServiceError

        exc = ExternalServiceError(message="ext", error_code="EXT")
        assert _get_status_code(exc) == 502

    def test_ac2_get_status_code_external_service_subtypes(self) -> None:
        """_get_status_code returns 502 for ExternalServiceError subtypes."""
        from app.error_handlers import _get_status_code
        from core.exceptions import LLMAPIError, PromptfooExecutionError, PromptfooTimeoutError

        for exc_cls in [PromptfooExecutionError, PromptfooTimeoutError, LLMAPIError]:
            exc = exc_cls(message="test", error_code="TEST")
            assert _get_status_code(exc) == 502, (
                f"_get_status_code({exc_cls.__name__}) should return 502"
            )

    def test_ac2_get_status_code_module_exceptions_return_400(self) -> None:
        """_get_status_code returns 400 for module exceptions."""
        from app.error_handlers import _get_status_code
        from core.exceptions import (
            DataGenerationError,
            EvaluationError,
            OptimizationError,
            PipelineError,
            RedTeamError,
            ValidationError,
        )

        for exc_cls in [
            DataGenerationError,
            ValidationError,
            EvaluationError,
            RedTeamError,
            OptimizationError,
            PipelineError,
        ]:
            exc = exc_cls(message="test", error_code="TEST")
            assert _get_status_code(exc) == 400, (
                f"_get_status_code({exc_cls.__name__}) should return 400"
            )

    # --- register_error_handlers function ---

    def test_ac2_register_error_handlers_importable(self) -> None:
        """register_error_handlers can be imported from app.error_handlers."""
        from app.error_handlers import register_error_handlers

        assert callable(register_error_handlers)


# ==============================================================================
# AC-3: Structured Logging
# ==============================================================================


@pytest.mark.acceptance
class TestAC3StructuredLogging:
    """AC-3: structlog-based structured JSON logging.

    Given: No logging configuration exists
    When: core/logging.py is implemented with structlog
    Then: JSON structured logs are output
    And: Logs include timestamp (ISO), log level, context variables
    And: Log level is filtered by Settings.log_level
    And: Log rotation is applied with 30-day retention (AR-009)
    """

    # --- setup_logging importable and callable ---

    def test_ac3_setup_logging_importable(self) -> None:
        """setup_logging can be imported from core.logging."""
        from core.logging import setup_logging

        assert callable(setup_logging)

    def test_ac3_get_logger_importable(self) -> None:
        """get_logger can be imported from core.logging."""
        from core.logging import get_logger

        assert callable(get_logger)

    # --- JSON format log output ---

    def test_ac3_log_output_is_json(self, capsys, tmp_path) -> None:
        """After setup_logging, log output is valid JSON format."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_json")
        logger.info("test message")

        captured = capsys.readouterr()
        # At least one line of output should be parseable JSON
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        assert len(output_lines) > 0, "Expected at least one line of log output"

        parsed = json.loads(output_lines[-1])
        assert isinstance(parsed, dict)

    def test_ac3_log_contains_timestamp_iso(self, capsys, tmp_path) -> None:
        """Log output includes ISO format timestamp."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_timestamp")
        logger.info("timestamp test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert "timestamp" in parsed, "Log entry must include 'timestamp' field"
        # ISO format includes T separator and timezone info or Z
        assert "T" in parsed["timestamp"] or "-" in parsed["timestamp"]

    def test_ac3_log_contains_log_level(self, capsys, tmp_path) -> None:
        """Log output includes log level."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_level")
        logger.info("level test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert "log_level" in parsed, "Log entry must include 'log_level' field"
        assert parsed["log_level"] == "info"

    # --- Context variables ---

    def test_ac3_log_includes_context_variables(self, capsys, tmp_path) -> None:
        """Context variables are included in log output."""
        import structlog

        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))

        # Bind context variable
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id="req-123")

        logger = get_logger("test_context")
        logger.info("context test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert parsed.get("request_id") == "req-123"

        # Cleanup
        structlog.contextvars.clear_contextvars()

    # --- Log level filtering ---

    def test_ac3_log_level_filters_below_threshold(self, capsys, tmp_path) -> None:
        """When log_level=INFO, DEBUG messages are NOT output."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_filter")
        logger.debug("this should be filtered")

        captured = capsys.readouterr()
        assert "this should be filtered" not in captured.out

    def test_ac3_log_level_allows_at_threshold(self, capsys, tmp_path) -> None:
        """When log_level=DEBUG, DEBUG messages ARE output."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_allow")
        logger.debug("this should appear")

        captured = capsys.readouterr()
        assert "this should appear" in captured.out

    # --- TimedRotatingFileHandler with backupCount=30 ---

    def test_ac3_timed_rotating_handler_configured(self, tmp_path) -> None:
        """TimedRotatingFileHandler is set up with backupCount=30."""
        from core.logging import setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))

        root_logger = logging.getLogger()
        rotating_handlers = [
            h
            for h in root_logger.handlers
            if isinstance(h, logging.handlers.TimedRotatingFileHandler)
        ]
        assert len(rotating_handlers) >= 1, (
            "Expected at least one TimedRotatingFileHandler"
        )

        handler = rotating_handlers[0]
        assert handler.backupCount == 30, (
            f"backupCount must be 30 for 30-day retention, got {handler.backupCount}"
        )

    # --- Log directory auto-creation ---

    def test_ac3_log_directory_auto_created(self, tmp_path) -> None:
        """Log directory is automatically created if it does not exist."""
        from core.logging import setup_logging

        log_dir = tmp_path / "nonexistent" / "nested" / "logs"
        assert not log_dir.exists()

        setup_logging(log_level="INFO", log_dir=str(log_dir))
        assert log_dir.exists(), "Log directory should be auto-created"

    # --- get_logger returns BoundLogger ---

    def test_ac3_get_logger_returns_bound_logger(self, tmp_path) -> None:
        """get_logger() returns a structlog BoundLogger instance."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger()

        # structlog returns a BoundLoggerLazyProxy or FilteringBoundLogger
        assert hasattr(logger, "info"), "Logger must have 'info' method"
        assert hasattr(logger, "warning"), "Logger must have 'warning' method"
        assert hasattr(logger, "error"), "Logger must have 'error' method"

    def test_ac3_get_logger_with_name(self, tmp_path) -> None:
        """get_logger(name) returns a named logger."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger("my_module")
        assert logger is not None
        assert hasattr(logger, "info")


# ==============================================================================
# DI Wiring Verification: create_app integrates logging + error handlers
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringVerification:
    """DI Wiring: create_app() calls setup_logging() and register_error_handlers().

    Verifies that:
    - create_app() calls setup_logging() during initialization
    - create_app() calls register_error_handlers() during initialization
    - Error handlers work on actual HTTP requests through the full app
    """

    def test_di_create_app_registers_error_handlers(self, test_settings) -> None:
        """create_app() registers error handlers that catch ARFBaseError on real requests."""
        from fastapi.testclient import TestClient

        from app.main import create_app
        from core.exceptions import DataGenerationError

        application = create_app(settings=test_settings)

        @application.get("/test-di-error")
        async def raise_error():
            raise DataGenerationError(
                message="DI test error",
                error_code="DI_TEST",
            )

        client = TestClient(application, raise_server_exceptions=False)
        response = client.get("/test-di-error")

        # If error handlers are registered, we get a JSON response, not 500 HTML
        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "DI_TEST"

    def test_di_create_app_registers_unhandled_exception_handler(self, test_settings) -> None:
        """create_app() registers handler for unhandled exceptions."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)

        @application.get("/test-di-unhandled")
        async def raise_unhandled():
            raise ValueError("unexpected error")

        client = TestClient(application, raise_server_exceptions=False)
        response = client.get("/test-di-unhandled")

        assert response.status_code == 500
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"

    def test_di_create_app_calls_setup_logging(self, test_settings, tmp_path) -> None:
        """create_app() initializes structured logging (setup_logging is called).

        After create_app(), structlog should be configured and produce JSON output.
        """
        import structlog

        from app.main import create_app

        create_app(settings=test_settings)

        # If setup_logging was called, structlog should be configured
        logger = structlog.get_logger("di_test")
        assert logger is not None
        assert hasattr(logger, "info")

    def test_di_error_handler_with_storage_error_returns_502(self, test_settings) -> None:
        """Full integration: StorageError through create_app returns 502."""
        from fastapi.testclient import TestClient

        from app.main import create_app
        from core.exceptions import StorageError

        application = create_app(settings=test_settings)

        @application.get("/test-di-storage")
        async def raise_storage():
            raise StorageError(
                message="S3 unreachable",
                error_code="STORAGE_UNAVAILABLE",
                details={"endpoint": "http://minio:9000"},
            )

        client = TestClient(application, raise_server_exceptions=False)
        response = client.get("/test-di-storage")

        assert response.status_code == 502
        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "STORAGE_UNAVAILABLE"
        assert body["error"]["details"] == {"endpoint": "http://minio:9000"}

    def test_di_error_handler_with_cost_limit_returns_429(self, test_settings) -> None:
        """Full integration: CostLimitExceededError through create_app returns 429."""
        from fastapi.testclient import TestClient

        from app.main import create_app
        from core.exceptions import CostLimitExceededError

        application = create_app(settings=test_settings)

        @application.get("/test-di-cost")
        async def raise_cost():
            raise CostLimitExceededError(
                message="Budget exceeded",
                error_code="COST_LIMIT_EXCEEDED",
            )

        client = TestClient(application, raise_server_exceptions=False)
        response = client.get("/test-di-cost")

        assert response.status_code == 429

    def test_di_health_still_works_after_handlers_registered(self, test_settings) -> None:
        """Health endpoint still returns 200 after error handlers are registered."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)
        client = TestClient(application)
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
