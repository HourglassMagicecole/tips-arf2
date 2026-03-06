"""Pydantic Settings 기반 중앙 설정 관리.

.env 파일 또는 환경 변수에서 설정값을 로드한다.
모든 모듈이 이 Settings 인스턴스를 통해 설정에 접근한다.
"""

from typing import Optional

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """애플리케이션 전역 설정.

    환경 변수 또는 .env 파일에서 값을 자동 로드한다.
    필드명의 UPPER_SNAKE_CASE가 환경 변수명이 된다.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # --- Database ---
    database_url: str

    # --- Redis ---
    redis_url: str = "redis://redis:6379/0"

    # --- S3/MinIO ---
    s3_endpoint_url: str = "http://minio:9000"
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    s3_bucket_name: str = "tips-arf2"

    # --- LLM Providers ---
    openai_api_key: Optional[SecretStr] = None  # noqa: UP045
    anthropic_api_key: Optional[SecretStr] = None  # noqa: UP045

    # --- Promptfoo ---
    promptfoo_path: str = "promptfoo"
    promptfoo_timeout: int = 3600

    # --- Cost Management ---
    cost_limit_per_run_usd: float = 50.0

    # --- Test Agent ---
    test_agent_url: str = "http://test-agent:8100"

    # --- Application ---
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:8501"]

    @field_validator("openai_api_key", "anthropic_api_key", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: object) -> object:
        """빈 문자열을 None으로 변환한다.

        .env 파일에서 OPENAI_API_KEY= (빈 값)으로 설정된 경우
        SecretStr('')이 아닌 None으로 처리한다.
        """
        if isinstance(v, str) and v.strip() == "":
            return None
        return v
