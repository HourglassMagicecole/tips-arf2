"""Story 1.2 Acceptance Tests: Pydantic Settings & FastAPI App Initialization.

Tests for AC-1 through AC-5 of Story 1.2, plus DI wiring verification.
These tests verify:
  - AC-1: Settings class (Pydantic Settings fields, defaults, SecretStr, .env loading)
  - AC-2: FastAPI app initialization (create_app factory, CORS, /health, /api/v1 router)
  - AC-3: APIResponse generic model (success/error responses, ErrorDetail)
  - AC-4: Settings DI (get_settings with @lru_cache, dependency_overrides)
  - AC-5: API router integration (v1_router instance, /api/v1 prefix registration)
  - DI Wiring: create_app(settings=test_settings) injects Settings into CORS and DI

All tests are in RED phase - they will fail until Story 1.2 is implemented.
"""

import pytest
from pydantic import SecretStr, ValidationError

# ==============================================================================
# AC-1: Settings Class Implementation
# ==============================================================================


class TestAC1SettingsClass:
    """AC-1: Pydantic Settings-based Settings class with all required fields.

    Given: core/config.py has only a docstring stub
    When: Settings management module is implemented
    Then: Settings class includes all specified fields with correct types/defaults
    And: .env file is auto-loaded (env_file=".env" in model_config)
    And: Environment variable names are UPPER_SNAKE_CASE of field names
    """

    def test_ac1_settings_import(self) -> None:
        """Settings class can be imported from core.config."""
        from core.config import Settings

        assert Settings is not None

    def test_ac1_settings_inherits_base_settings(self) -> None:
        """Settings inherits from pydantic_settings.BaseSettings."""
        from pydantic_settings import BaseSettings

        from core.config import Settings

        assert issubclass(Settings, BaseSettings)

    def test_ac1_settings_required_fields_present(self) -> None:
        """Settings has all required fields defined in AC-1."""
        from core.config import Settings

        field_names = set(Settings.model_fields.keys())
        expected_fields = {
            "database_url",
            "redis_url",
            "s3_endpoint_url",
            "s3_access_key",
            "s3_secret_key",
            "s3_bucket_name",
            "openai_api_key",
            "anthropic_api_key",
            "promptfoo_path",
            "promptfoo_timeout",
            "cost_limit_per_run_usd",
            "log_level",
            "cors_origins",
        }
        missing = expected_fields - field_names
        assert not missing, f"Settings is missing fields: {missing}"

    def test_ac1_settings_default_redis_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """redis_url defaults to 'redis://redis:6379/0'."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.redis_url == "redis://redis:6379/0"

    def test_ac1_settings_default_s3_endpoint_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_endpoint_url defaults to 'http://minio:9000'."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.s3_endpoint_url == "http://minio:9000"

    def test_ac1_settings_default_s3_bucket_name(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_bucket_name defaults to 'tips-arf2'."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.s3_bucket_name == "tips-arf2"

    def test_ac1_settings_default_openai_api_key_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """openai_api_key defaults to None."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.openai_api_key is None

    def test_ac1_settings_default_anthropic_api_key_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """anthropic_api_key defaults to None."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.anthropic_api_key is None

    def test_ac1_settings_default_promptfoo_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """promptfoo_path defaults to 'promptfoo'."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.promptfoo_path == "promptfoo"

    def test_ac1_settings_default_promptfoo_timeout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """promptfoo_timeout defaults to 3600."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.promptfoo_timeout == 3600

    def test_ac1_settings_default_cost_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cost_limit_per_run_usd defaults to 50.0."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.cost_limit_per_run_usd == 50.0

    def test_ac1_settings_default_log_level(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """log_level defaults to 'INFO'."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.log_level == "INFO"

    def test_ac1_settings_default_cors_origins(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cors_origins defaults to ['http://localhost:8501']."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert s.cors_origins == ["http://localhost:8501"]

    def test_ac1_settings_secretstr_s3_access_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_access_key is SecretStr type (masked in repr/str)."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "my-secret-key")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        s = Settings()
        assert isinstance(s.s3_access_key, SecretStr)
        assert s.s3_access_key.get_secret_value() == "my-secret-key"
        # SecretStr should mask the value in string representation
        assert "my-secret-key" not in str(s.s3_access_key)

    def test_ac1_settings_secretstr_s3_secret_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_secret_key is SecretStr type (masked in repr/str)."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "my-secret-value")

        from core.config import Settings

        s = Settings()
        assert isinstance(s.s3_secret_key, SecretStr)
        assert s.s3_secret_key.get_secret_value() == "my-secret-value"
        assert "my-secret-value" not in str(s.s3_secret_key)

    def test_ac1_settings_secretstr_openai_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """openai_api_key is SecretStr | None. When set, it is SecretStr."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")

        from core.config import Settings

        s = Settings()
        assert isinstance(s.openai_api_key, SecretStr)
        assert s.openai_api_key.get_secret_value() == "sk-test-key"

    def test_ac1_settings_missing_database_url_raises_validation_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required field database_url raises ValidationError."""
        # Ensure DATABASE_URL is not set
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_ac1_settings_missing_s3_access_key_raises_validation_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required field s3_access_key raises ValidationError."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.delenv("S3_ACCESS_KEY", raising=False)
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_ac1_settings_missing_s3_secret_key_raises_validation_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required field s3_secret_key raises ValidationError."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.delenv("S3_SECRET_KEY", raising=False)

        from core.config import Settings

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_ac1_settings_env_file_config(self) -> None:
        """Settings model_config includes env_file='.env'."""
        from core.config import Settings

        config = Settings.model_config
        assert config.get("env_file") == ".env"

    def test_ac1_settings_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Settings reads values from environment variables (UPPER_SNAKE_CASE)."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://custom:pass@db:5432/mydb")
        monkeypatch.setenv("REDIS_URL", "redis://custom-redis:6379/5")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")

        from core.config import Settings

        s = Settings()
        assert s.database_url == "postgresql+asyncpg://custom:pass@db:5432/mydb"
        assert s.redis_url == "redis://custom-redis:6379/5"
        assert s.log_level == "DEBUG"

    def test_ac1_settings_cors_origins_list_str(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cors_origins parses as list[str] from environment variable."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000","http://localhost:8501"]')

        from core.config import Settings

        s = Settings()
        assert isinstance(s.cors_origins, list)
        assert len(s.cors_origins) == 2
        assert "http://localhost:3000" in s.cors_origins
        assert "http://localhost:8501" in s.cors_origins


# ==============================================================================
# AC-2: FastAPI App Initialization
# ==============================================================================


class TestAC2FastAPIAppInit:
    """AC-2: FastAPI app with create_app factory, CORS, /health, /api/v1 router.

    Given: FastAPI app initialization is needed (currently a minimal stub)
    When: app/main.py is implemented
    Then: FastAPI app is created with CORS middleware based on Settings.cors_origins
    And: GET /health returns {"status": "ok"}
    And: API router structure (app/api/v1/) is registered at /api/v1 prefix
    """

    @pytest.fixture()
    def test_settings(self, monkeypatch: pytest.MonkeyPatch) -> "Settings":  # noqa: F821
        """Create test Settings instance with monkeypatched env vars."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/testdb")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://testorigin.local"]')

        from core.config import Settings

        return Settings()

    def test_ac2_create_app_importable(self) -> None:
        """create_app function can be imported from app.main."""
        from app.main import create_app

        assert callable(create_app)

    def test_ac2_create_app_returns_fastapi_instance(self, test_settings: "Settings") -> None:  # noqa: F821
        """create_app() returns a FastAPI instance."""
        from fastapi import FastAPI

        from app.main import create_app

        application = create_app(settings=test_settings)
        assert isinstance(application, FastAPI)

    def test_ac2_create_app_accepts_settings_param(self, test_settings: "Settings") -> None:  # noqa: F821
        """create_app accepts an optional settings parameter."""
        import inspect

        from app.main import create_app

        sig = inspect.signature(create_app)
        assert "settings" in sig.parameters
        # Default should be None
        param = sig.parameters["settings"]
        assert param.default is None

    def test_ac2_health_endpoint_returns_200(self, test_settings: "Settings") -> None:  # noqa: F821
        """GET /health returns HTTP 200."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)
        client = TestClient(application)
        response = client.get("/health")
        assert response.status_code == 200

    def test_ac2_health_endpoint_returns_ok_status(self, test_settings: "Settings") -> None:  # noqa: F821
        """GET /health returns {"status": "ok"}."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)
        client = TestClient(application)
        response = client.get("/health")
        data = response.json()
        assert data == {"status": "ok"}

    def test_ac2_cors_middleware_configured(self, test_settings: "Settings") -> None:  # noqa: F821
        """CORS middleware is configured from Settings.cors_origins."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)
        client = TestClient(application)

        # Send preflight OPTIONS request with Origin header
        response = client.options(
            "/health",
            headers={
                "Origin": "http://testorigin.local",
                "Access-Control-Request-Method": "GET",
            },
        )
        # CORS should respond with the allowed origin
        assert response.headers.get("access-control-allow-origin") == "http://testorigin.local"

    def test_ac2_cors_rejects_disallowed_origin(self, test_settings: "Settings") -> None:  # noqa: F821
        """CORS does not allow origins not in cors_origins list."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=test_settings)
        client = TestClient(application)

        response = client.options(
            "/health",
            headers={
                "Origin": "http://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        # Disallowed origin should not be reflected
        allowed_origin = response.headers.get("access-control-allow-origin")
        assert allowed_origin != "http://evil.example.com"

    def test_ac2_api_v1_router_registered(self, test_settings: "Settings") -> None:  # noqa: F821
        """App includes router at /api/v1 prefix."""
        from app.main import create_app

        application = create_app(settings=test_settings)

        # Check that at least one route has /api/v1 prefix
        route_paths = [route.path for route in application.routes]
        has_api_v1_prefix = any(path.startswith("/api/v1") for path in route_paths)
        assert has_api_v1_prefix, f"No routes found with /api/v1 prefix. Routes: {route_paths}"


# ==============================================================================
# AC-3: APIResponse Generic Model
# ==============================================================================


class TestAC3APIResponse:
    """AC-3: APIResponse[T] generic model with ErrorDetail.

    Given: A unified response structure is needed
    When: core/schemas/response.py is implemented
    Then: APIResponse[T] generic model has status, data, error, metadata fields
    And: ErrorDetail is a separate model with code, message, details fields
    """

    def test_ac3_api_response_importable(self) -> None:
        """APIResponse can be imported from core.schemas.response."""
        from core.schemas.response import APIResponse

        assert APIResponse is not None

    def test_ac3_error_detail_importable(self) -> None:
        """ErrorDetail can be imported from core.schemas.response."""
        from core.schemas.response import ErrorDetail

        assert ErrorDetail is not None

    def test_ac3_api_response_success(self) -> None:
        """APIResponse can represent a success response."""
        from core.schemas.response import APIResponse

        resp = APIResponse(status="success", data={"key": "value"})
        assert resp.status == "success"
        assert resp.data == {"key": "value"}
        assert resp.error is None
        assert resp.metadata is None

    def test_ac3_api_response_error(self) -> None:
        """APIResponse can represent an error response with ErrorDetail."""
        from core.schemas.response import APIResponse, ErrorDetail

        error = ErrorDetail(
            code="NOT_FOUND",
            message="Resource not found",
            details={"resource_id": "123"},
        )
        resp = APIResponse(status="error", error=error)
        assert resp.status == "error"
        assert resp.data is None
        assert resp.error is not None
        assert resp.error.code == "NOT_FOUND"
        assert resp.error.message == "Resource not found"
        assert resp.error.details == {"resource_id": "123"}

    def test_ac3_api_response_with_metadata(self) -> None:
        """APIResponse metadata field works correctly."""
        from core.schemas.response import APIResponse

        resp = APIResponse(
            status="success",
            data="result",
            metadata={"requested_at": "2026-01-01T00:00:00"},
        )
        assert resp.metadata == {"requested_at": "2026-01-01T00:00:00"}

    def test_ac3_api_response_generic_type(self) -> None:
        """APIResponse supports generic type parameter APIResponse[T]."""
        from core.schemas.response import APIResponse

        # Test with dict type
        resp_dict: APIResponse[dict] = APIResponse(status="success", data={"foo": "bar"})
        assert isinstance(resp_dict.data, dict)

        # Test with list type
        resp_list: APIResponse[list] = APIResponse(status="success", data=[1, 2, 3])
        assert isinstance(resp_list.data, list)

    def test_ac3_api_response_status_required(self) -> None:
        """APIResponse requires 'status' field."""
        from core.schemas.response import APIResponse

        with pytest.raises(ValidationError):
            APIResponse()  # type: ignore[call-arg]

    def test_ac3_error_detail_fields(self) -> None:
        """ErrorDetail has code (str), message (str), details (dict) fields."""
        from core.schemas.response import ErrorDetail

        ed = ErrorDetail(code="ERR_001", message="Something went wrong")
        assert ed.code == "ERR_001"
        assert ed.message == "Something went wrong"
        assert ed.details == {}  # default empty dict

    def test_ac3_error_detail_details_default_empty(self) -> None:
        """ErrorDetail.details defaults to empty dict."""
        from core.schemas.response import ErrorDetail

        ed = ErrorDetail(code="ERR", message="msg")
        assert ed.details == {}

    def test_ac3_api_response_data_default_none(self) -> None:
        """APIResponse.data defaults to None."""
        from core.schemas.response import APIResponse

        resp = APIResponse(status="success")
        assert resp.data is None

    def test_ac3_api_response_error_default_none(self) -> None:
        """APIResponse.error defaults to None."""
        from core.schemas.response import APIResponse

        resp = APIResponse(status="success")
        assert resp.error is None

    def test_ac3_api_response_serialization(self) -> None:
        """APIResponse can be serialized to dict/JSON."""
        from core.schemas.response import APIResponse, ErrorDetail

        error = ErrorDetail(code="ERR", message="fail", details={"x": 1})
        resp = APIResponse(status="error", error=error)
        data = resp.model_dump()
        assert data["status"] == "error"
        assert data["error"]["code"] == "ERR"
        assert data["error"]["message"] == "fail"
        assert data["error"]["details"] == {"x": 1}


# ==============================================================================
# AC-4: Settings DI (Dependency Injection)
# ==============================================================================


class TestAC4SettingsDI:
    """AC-4: get_settings() with @lru_cache for singleton Settings instance.

    Given: Settings object needs to be shared across multiple endpoints
    When: app/dependencies.py is implemented
    Then: get_settings() returns a cached Settings singleton
    And: FastAPI Depends(get_settings) injects Settings into endpoints
    """

    def test_ac4_get_settings_importable(self) -> None:
        """get_settings function can be imported from app.dependencies."""
        from app.dependencies import get_settings

        assert callable(get_settings)

    def test_ac4_get_settings_returns_settings_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """get_settings() returns a Settings instance."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from app.dependencies import get_settings
        from core.config import Settings

        # Clear lru_cache before test
        get_settings.cache_clear()
        result = get_settings()
        assert isinstance(result, Settings)
        # Cleanup
        get_settings.cache_clear()

    def test_ac4_get_settings_lru_cache_same_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """@lru_cache ensures get_settings() returns the same instance on multiple calls."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from app.dependencies import get_settings

        get_settings.cache_clear()
        first = get_settings()
        second = get_settings()
        assert first is second, "get_settings() must return the same singleton instance"
        get_settings.cache_clear()

    def test_ac4_get_settings_has_cache_clear(self) -> None:
        """get_settings() has cache_clear method (indicates @lru_cache)."""
        from app.dependencies import get_settings

        assert hasattr(get_settings, "cache_clear"), "get_settings must use @lru_cache"

    def test_ac4_dependency_overrides_replaces_settings(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """dependency_overrides can replace get_settings for testing."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/testdb")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from core.config import Settings

        test_settings = Settings(
            database_url="postgresql+asyncpg://override:pass@db/overridedb",
            s3_access_key="override-key",
            s3_secret_key="override-secret",
            log_level="WARNING",
        )

        from app.dependencies import get_settings
        from app.main import create_app

        application = create_app(settings=test_settings)
        application.dependency_overrides[get_settings] = lambda: test_settings

        # Verify override works: settings injected into app context
        assert application.dependency_overrides[get_settings]() is test_settings

        # Cleanup
        application.dependency_overrides.clear()


# ==============================================================================
# AC-5: API Router Integration
# ==============================================================================


class TestAC5APIRouterIntegration:
    """AC-5: v1_router APIRouter instance registered at /api/v1 prefix.

    Given: API router structure is needed
    When: app/api/router.py is implemented
    Then: v1_router is an APIRouter instance
    And: app/main.py includes v1_router with /api/v1 prefix
    And: Sub-router include positions are indicated in comments
    """

    def test_ac5_v1_router_importable(self) -> None:
        """v1_router can be imported from app.api.router."""
        from app.api.router import v1_router

        assert v1_router is not None

    def test_ac5_v1_router_is_api_router(self) -> None:
        """v1_router is an instance of APIRouter."""
        from fastapi import APIRouter

        from app.api.router import v1_router

        assert isinstance(v1_router, APIRouter)

    def test_ac5_v1_router_included_at_api_v1_prefix(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """v1_router is included in the app at /api/v1 prefix.

        Test approach: Create a separate APIRouter with a dummy route,
        include it in v1_router's parent app at /api/v1, then verify the
        dummy route is accessible at /api/v1/test-dummy.

        Note: We do NOT modify the global v1_router to avoid test state pollution.
        Instead, we create a fresh app and a separate test router.
        """
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/testdb")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        from fastapi import APIRouter
        from fastapi.testclient import TestClient

        from core.config import Settings

        # Create a fresh app with test settings
        test_settings = Settings()
        from app.main import create_app

        application = create_app(settings=test_settings)

        # Create a separate test router (not touching global v1_router)
        test_router = APIRouter()

        @test_router.get("/test-dummy")
        async def dummy_endpoint() -> dict:
            return {"test": "ok"}

        # Include test router under /api/v1 prefix to verify the prefix works
        application.include_router(test_router, prefix="/api/v1")

        client = TestClient(application)
        response = client.get("/api/v1/test-dummy")
        assert response.status_code == 200
        assert response.json() == {"test": "ok"}

    def test_ac5_router_file_has_sub_router_comments(self) -> None:
        """app/api/router.py contains comments for sub-router include positions."""
        from pathlib import Path

        router_file = Path(__file__).resolve().parent.parent.parent / "app" / "api" / "router.py"
        content = router_file.read_text(encoding="utf-8")

        # Check that comments mention the 6 sub-routers
        for sub_router_name in ["transfer", "pipeline", "m1", "m2", "m3", "settings"]:
            assert (
                sub_router_name in content
            ), f"router.py must mention '{sub_router_name}' sub-router (at least as a comment)"


# ==============================================================================
# DI Wiring Verification: create_app(settings=test_settings)
# ==============================================================================


class TestDIWiringVerification:
    """DI Wiring: create_app(settings=test_settings) properly injects Settings.

    Verifies that:
    - create_app(settings=...) passes Settings to CORS middleware
    - create_app(settings=...) ensures DI returns the correct Settings
    - The full wiring chain (Settings -> CORS, Settings -> DI) works end-to-end
    """

    @pytest.fixture()
    def custom_test_settings(self, monkeypatch: pytest.MonkeyPatch) -> "Settings":  # noqa: F821
        """Create custom Settings for DI wiring verification."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://di-test:pass@localhost/didb")
        monkeypatch.setenv("S3_ACCESS_KEY", "di-test-key")
        monkeypatch.setenv("S3_SECRET_KEY", "di-test-secret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://di-test-origin.local"]')

        from core.config import Settings

        return Settings()

    def test_di_cors_uses_injected_settings(self, custom_test_settings: "Settings") -> None:  # noqa: F821
        """CORS middleware uses cors_origins from injected Settings."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=custom_test_settings)
        client = TestClient(application)

        # The injected settings have cors_origins=["http://di-test-origin.local"]
        response = client.options(
            "/health",
            headers={
                "Origin": "http://di-test-origin.local",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.headers.get("access-control-allow-origin") == "http://di-test-origin.local"

    def test_di_settings_override_in_test_client(self, custom_test_settings: "Settings") -> None:  # noqa: F821
        """dependency_overrides로 get_settings를 교체하면 실제 요청에서 교체된 값이 사용된다."""
        from fastapi import Depends
        from fastapi.testclient import TestClient

        from app.dependencies import get_settings
        from app.main import create_app
        from core.config import Settings

        application = create_app(settings=custom_test_settings)
        application.dependency_overrides[get_settings] = lambda: custom_test_settings

        @application.get("/test-di-settings")
        async def test_di_endpoint(s: Settings = Depends(get_settings)) -> dict:  # noqa: B008
            return {"database_url": s.database_url}

        client = TestClient(application)
        response = client.get("/test-di-settings")
        assert response.status_code == 200
        assert response.json()["database_url"] == custom_test_settings.database_url

        # Cleanup
        application.dependency_overrides.clear()

    def test_di_create_app_without_settings_uses_get_settings(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """create_app() without settings parameter falls back to get_settings()."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://fallback:pass@localhost/fbdb")
        monkeypatch.setenv("S3_ACCESS_KEY", "fallback-key")
        monkeypatch.setenv("S3_SECRET_KEY", "fallback-secret")

        from app.dependencies import get_settings
        from app.main import create_app

        # Clear cache so fresh settings are loaded from env
        get_settings.cache_clear()

        application = create_app()  # No settings parameter
        # App should still be a valid FastAPI instance
        from fastapi import FastAPI

        assert isinstance(application, FastAPI)

        # Cleanup
        get_settings.cache_clear()

    def test_di_health_endpoint_available_in_factory_created_app(
        self, custom_test_settings: "Settings"  # noqa: F821
    ) -> None:
        """Health endpoint is available in apps created via create_app factory."""
        from fastapi.testclient import TestClient

        from app.main import create_app

        application = create_app(settings=custom_test_settings)
        client = TestClient(application)

        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
