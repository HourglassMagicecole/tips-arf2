"""테스트 공통 픽스처.

Settings override, TestClient 생성 등 공통 픽스처를 제공한다.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import JSON

from app.dependencies import get_settings, get_storage_adapter
from core.config import Settings
from core.models.base import Base


def sqlite_create_all_safe(conn_run_sync_fn):
    """SQLite에서 Base.metadata.create_all을 안전하게 실행하는 동기 헬퍼.

    PostgreSQL 전용 JSONB 타입을 SQLite 호환 JSON으로 일시 변환한 뒤
    DDL을 생성하고, 완료 후 원래 타입으로 복원한다.
    Base.metadata는 프로세스 전역 싱글턴이므로 복원하지 않으면
    다른 테스트에서 타입 검사가 실패한다.

    Usage (async)::

        async with engine.begin() as conn:
            await conn.run_sync(sqlite_create_all_safe)

    Usage (sync, inside run_sync callback)::

        def _create(connection):
            sqlite_create_all_safe(connection)
    """
    from sqlalchemy.dialects.postgresql import JSONB

    original_types: dict[tuple[str, str], object] = {}
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                original_types[(table.name, col.name)] = col.type
                col.type = JSON()
    try:
        Base.metadata.create_all(bind=conn_run_sync_fn)
    finally:
        for (table_name, col_name), orig_type in original_types.items():
            Base.metadata.tables[table_name].columns[col_name].type = orig_type


# 프로젝트 루트의 .env 파일이 테스트 환경을 오염시키지 않도록
# 테스트 세션 동안 임시로 비활성화한다.
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
_ENV_FILE_BAK = _ENV_FILE.with_suffix(".env.bak")


@pytest.fixture(autouse=True, scope="session")
def _disable_dotenv_for_tests():
    """테스트 세션 동안 .env 파일을 비활성화한다.

    pydantic_settings가 .env 파일에서 값을 읽어
    monkeypatch로 설정한 테스트 환경 변수를 덮어쓰는 것을 방지한다.
    """
    renamed = False
    if _ENV_FILE.exists():
        _ENV_FILE.rename(_ENV_FILE_BAK)
        renamed = True
    yield
    if renamed and _ENV_FILE_BAK.exists():
        _ENV_FILE_BAK.rename(_ENV_FILE)


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """각 테스트 전후에 get_settings, get_storage_adapter 캐시를 초기화한다."""
    get_settings.cache_clear()
    get_storage_adapter.cache_clear()
    yield
    get_settings.cache_clear()
    get_storage_adapter.cache_clear()


@pytest.fixture(autouse=True)
def _clean_env_for_settings(monkeypatch: pytest.MonkeyPatch):
    """Settings 관련 환경 변수를 깨끗한 상태로 시작한다.

    이전 테스트에서 설정된 환경 변수가 남아있지 않도록
    Settings 필드와 관련된 환경 변수를 모두 제거한 후,
    필수 환경 변수를 테스트 기본값으로 설정한다.
    각 테스트에서 monkeypatch.setenv로 다른 값을 오버라이드할 수 있다.
    """
    env_vars_to_clean = [
        "DATABASE_URL",
        "REDIS_URL",
        "S3_ENDPOINT_URL",
        "S3_ACCESS_KEY",
        "S3_SECRET_KEY",
        "S3_BUCKET_NAME",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "PROMPTFOO_PATH",
        "PROMPTFOO_TIMEOUT",
        "COST_LIMIT_PER_RUN_USD",
        "LOG_LEVEL",
        "CORS_ORIGINS",
    ]
    for var in env_vars_to_clean:
        monkeypatch.delenv(var, raising=False)

    # 필수 환경 변수 기본값 설정 (Settings 생성에 필요)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test_db")
    monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
    monkeypatch.setenv("S3_SECRET_KEY", "testsecret")


@pytest.fixture
def test_settings() -> Settings:
    """테스트용 Settings 인스턴스.

    실제 .env 대신 테스트용 기본값을 사용한다.
    """
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    """FastAPI TestClient.

    test_settings로 Settings를 오버라이드한 TestClient를 반환한다.
    """
    from app.main import create_app

    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(application)
