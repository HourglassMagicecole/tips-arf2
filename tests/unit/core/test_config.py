"""Settings 클래스 단위 테스트.

core/config.py의 Settings 클래스가 올바르게 동작하는지 검증한다.
- 기본값 설정 확인
- 환경 변수 로드 확인 (monkeypatch 사용)
- SecretStr 마스킹 확인
- 필수 필드 누락 시 ValidationError 발생 확인
- cors_origins list[str] 파싱 확인
"""

import pytest
from pydantic import SecretStr, ValidationError

from core.config import Settings


class TestSettingsDefaults:
    """Settings 기본값 검증."""

    def test_redis_url_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """redis_url 기본값은 'redis://redis:6379/0'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.redis_url == "redis://redis:6379/0"

    def test_s3_endpoint_url_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_endpoint_url 기본값은 'http://minio:9000'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.s3_endpoint_url == "http://minio:9000"

    def test_s3_bucket_name_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_bucket_name 기본값은 'tips-arf2'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.s3_bucket_name == "tips-arf2"

    def test_openai_api_key_default_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """openai_api_key 기본값은 None이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)

        s = Settings()
        assert s.openai_api_key is None

    def test_anthropic_api_key_default_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """anthropic_api_key 기본값은 None이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

        s = Settings()
        assert s.anthropic_api_key is None

    def test_promptfoo_path_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """promptfoo_path 기본값은 'promptfoo'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.promptfoo_path == "promptfoo"

    def test_promptfoo_timeout_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """promptfoo_timeout 기본값은 3600이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.promptfoo_timeout == 3600

    def test_cost_limit_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cost_limit_per_run_usd 기본값은 50.0이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.cost_limit_per_run_usd == 50.0

    def test_log_level_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """log_level 기본값은 'INFO'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.log_level == "INFO"

    def test_cors_origins_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cors_origins 기본값은 ['http://localhost:8501']이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert s.cors_origins == ["http://localhost:8501"]


class TestSettingsSecretStr:
    """SecretStr 필드 마스킹 검증."""

    def test_s3_access_key_is_secretstr(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_access_key는 SecretStr 타입이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "my-secret")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        s = Settings()
        assert isinstance(s.s3_access_key, SecretStr)
        assert s.s3_access_key.get_secret_value() == "my-secret"
        assert "my-secret" not in str(s.s3_access_key)

    def test_s3_secret_key_is_secretstr(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_secret_key는 SecretStr 타입이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "my-secret-value")

        s = Settings()
        assert isinstance(s.s3_secret_key, SecretStr)
        assert s.s3_secret_key.get_secret_value() == "my-secret-value"
        assert "my-secret-value" not in str(s.s3_secret_key)

    def test_openai_api_key_is_secretstr_when_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """openai_api_key가 설정되면 SecretStr 타입이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

        s = Settings()
        assert isinstance(s.openai_api_key, SecretStr)
        assert s.openai_api_key.get_secret_value() == "sk-test"


class TestSettingsValidation:
    """필수 필드 누락 시 ValidationError 발생 검증."""

    def test_missing_database_url_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """database_url 누락 시 ValidationError가 발생한다."""
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_missing_s3_access_key_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_access_key 누락 시 ValidationError가 발생한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.delenv("S3_ACCESS_KEY", raising=False)
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_missing_s3_secret_key_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """s3_secret_key 누락 시 ValidationError가 발생한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.delenv("S3_SECRET_KEY", raising=False)

        with pytest.raises(ValidationError):
            Settings(_env_file=None)


class TestSettingsEnvOverride:
    """환경 변수 오버라이드 검증."""

    def test_env_override_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """환경 변수로 설정값을 오버라이드할 수 있다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://custom:pass@db:5432/mydb")
        monkeypatch.setenv("REDIS_URL", "redis://custom-redis:6379/5")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")

        s = Settings()
        assert s.database_url == "postgresql+asyncpg://custom:pass@db:5432/mydb"
        assert s.redis_url == "redis://custom-redis:6379/5"
        assert s.log_level == "DEBUG"

    def test_cors_origins_from_env_json(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """cors_origins는 환경 변수에서 JSON 배열로 파싱된다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000","http://localhost:8501"]')

        s = Settings()
        assert isinstance(s.cors_origins, list)
        assert len(s.cors_origins) == 2
        assert "http://localhost:3000" in s.cors_origins
        assert "http://localhost:8501" in s.cors_origins


class TestSettingsTestAgentUrl:
    """test_agent_url 기본값 검증."""

    def test_test_agent_url_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """test_agent_url 기본값은 'http://test-agent:8100'이다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.delenv("TEST_AGENT_URL", raising=False)

        s = Settings()
        assert s.test_agent_url == "http://test-agent:8100"

    def test_test_agent_url_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """TEST_AGENT_URL 환경변수로 오버라이드할 수 있다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("TEST_AGENT_URL", "http://custom-agent:9999")

        s = Settings()
        assert s.test_agent_url == "http://custom-agent:9999"


class TestSettingsModelConfig:
    """model_config 검증."""

    def test_env_file_config(self) -> None:
        """model_config에 env_file='.env'가 설정되어 있다."""
        config = Settings.model_config
        assert config.get("env_file") == ".env"

    def test_case_sensitive_false(self) -> None:
        """model_config에 case_sensitive=False가 설정되어 있다."""
        config = Settings.model_config
        assert config.get("case_sensitive") is False
