"""Pydantic Settings 기반 중앙 설정 관리.

.env 파일 또는 환경 변수에서 설정값을 로드한다.
모든 모듈이 이 Settings 인스턴스를 통해 설정에 접근한다.
"""

from datetime import timedelta, timezone
from functools import lru_cache
from typing import Optional

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 로그·결과 CSV·성적서에 적는 시각의 기준 시간대. 인증 업체가 보내는 시각이 KST라
# 산출물도 전부 KST로 맞춘다(09-17). 고정 오프셋 — 서머타임이 없어 tzdata가 필요 없다.
KST = timezone(timedelta(hours=9), "KST")


class Settings(BaseSettings):
    """애플리케이션 전역 설정.

    환경 변수 또는 .env 파일에서 값을 자동 로드한다.
    필드명의 UPPER_SNAKE_CASE가 환경 변수명이 된다.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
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

    # --- LLM Models ---
    default_llm_model: str = "gpt-5-nano"
    m1_llm_model: str | None = None
    m2_agent_llm_model: str | None = None
    m2_m3_eval_llm_model: str | None = None
    m3_generator_llm_model: str | None = None
    default_llm_temperature: float | None = 0.7
    default_embedding_model: str = "text-embedding-3-small"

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

    @field_validator(
        "openai_api_key",
        "anthropic_api_key",
        "default_llm_temperature",
        "m1_llm_model",
        "m2_agent_llm_model",
        "m2_m3_eval_llm_model",
        "m3_generator_llm_model",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, v: object) -> object:
        """빈 문자열을 None으로 변환한다.

        .env 파일에서 값이 비어있는 경우 (예: DEFAULT_LLM_TEMPERATURE=)
        None으로 처리한다.
        """
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


@lru_cache
def get_settings() -> Settings:
    """Settings 싱글턴 인스턴스를 반환한다.

    @lru_cache로 한 번만 생성하고 이후 동일 인스턴스를 재사용한다.
    core 레이어에 위치하여 modules/, core/adapters/ 등에서 안전하게 import 가능하다.
    """
    return Settings()
