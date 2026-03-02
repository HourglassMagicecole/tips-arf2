"""app/dependencies.py DI 함수 단위 테스트.

get_settings(), get_db_session(), get_storage_adapter(), get_autorag_adapter(),
get_ragas_adapter(), get_cost_tracker(), get_m3_report_service()이 올바르게 동작하는지 검증한다.
- Settings 인스턴스 반환
- @lru_cache로 싱글턴 보장
- cache_clear 메서드 존재
- DB 세션 yield
- StorageAdapter 인스턴스 반환
- AutoRAGAdapter 인스턴스 반환
- RAGASAdapter 인스턴스 반환
- LLMCostTracker 인스턴스 반환
- M3ReportService 인스턴스 반환
- FastAPI dependency_overrides로 교체 가능
"""

import importlib
import inspect
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.config import Settings
from core.middleware.cost_tracker import LLMCostTracker


class TestGetSettings:
    """get_settings() 함수 검증."""

    def test_returns_settings_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """get_settings()는 Settings 인스턴스를 반환한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        get_settings.cache_clear()
        result = get_settings()
        assert isinstance(result, Settings)
        get_settings.cache_clear()

    def test_lru_cache_returns_same_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """@lru_cache로 동일 인스턴스를 반환한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        get_settings.cache_clear()
        first = get_settings()
        second = get_settings()
        assert first is second
        get_settings.cache_clear()

    def test_has_cache_clear_method(self) -> None:
        """get_settings()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        assert hasattr(get_settings, "cache_clear")


class TestGetDbSession:
    """get_db_session() 함수 검증."""

    def test_is_async_generator_function(self) -> None:
        """get_db_session은 async generator 함수이다."""
        assert inspect.isasyncgenfunction(get_db_session)

    def test_return_type_annotation(self) -> None:
        """get_db_session의 반환 타입 어노테이션에 AsyncSession이 포함된다."""
        hints = inspect.signature(get_db_session).return_annotation
        hint_str = str(hints)
        assert "AsyncSession" in hint_str or "AsyncGenerator" in hint_str

    @pytest.mark.asyncio
    async def test_yields_async_session(self) -> None:
        """get_db_session이 AsyncSession을 yield한다."""
        import core.database

        importlib.reload(core.database)
        from core.database import init_db

        init_db("sqlite+aiosqlite:///:memory:")

        # get_db_session을 다시 import해서 reload된 database 모듈 사용
        from app.dependencies import get_db_session

        async for session in get_db_session():
            assert isinstance(session, AsyncSession)
            break

    def test_dependency_overrides_pattern(self) -> None:
        """FastAPI dependency_overrides로 get_db_session을 교체할 수 있다."""
        from app.main import create_app

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        async def mock_session():
            yield None

        app.dependency_overrides[get_db_session] = mock_session
        assert get_db_session in app.dependency_overrides
        del app.dependency_overrides[get_db_session]


class TestGetStorageAdapter:
    """get_storage_adapter() 함수 검증."""

    def test_returns_storage_adapter_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """get_storage_adapter()는 StorageAdapter 인스턴스를 반환한다."""
        from core.adapters.storage_adapter import StorageAdapter

        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            adapter = get_storage_adapter()
            assert isinstance(adapter, StorageAdapter)

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()

    def test_has_cache_clear_method(self) -> None:
        """get_storage_adapter()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        assert hasattr(get_storage_adapter, "cache_clear")

    def test_dependency_overrides_pattern(self) -> None:
        """FastAPI dependency_overrides로 get_storage_adapter를 교체할 수 있다."""
        from app.main import create_app

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_adapter = MagicMock()
        app.dependency_overrides[get_storage_adapter] = lambda: mock_adapter
        assert get_storage_adapter in app.dependency_overrides
        del app.dependency_overrides[get_storage_adapter]


class TestGetAutoRAGAdapter:
    """get_autorag_adapter() 함수 검증."""

    def test_returns_autorag_adapter_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """get_autorag_adapter()는 AutoRAGAdapter 인스턴스를 반환한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        get_autorag_adapter.cache_clear()

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            adapter = get_autorag_adapter()
            assert isinstance(adapter, AutoRAGAdapter)

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        get_autorag_adapter.cache_clear()

    def test_has_cache_clear_method(self) -> None:
        """get_autorag_adapter()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        assert hasattr(get_autorag_adapter, "cache_clear")

    def test_dependency_overrides_pattern(self) -> None:
        """FastAPI dependency_overrides로 get_autorag_adapter를 교체할 수 있다."""
        from app.main import create_app

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_adapter = MagicMock()
        app.dependency_overrides[get_autorag_adapter] = lambda: mock_adapter
        assert get_autorag_adapter in app.dependency_overrides
        del app.dependency_overrides[get_autorag_adapter]


class TestGetRAGASAdapter:
    """get_ragas_adapter() 함수 검증."""

    def test_returns_ragas_adapter_instance(self) -> None:
        """get_ragas_adapter()는 RAGASAdapter 인스턴스를 반환한다."""
        get_ragas_adapter.cache_clear()
        adapter = get_ragas_adapter()
        assert isinstance(adapter, RAGASAdapter)
        get_ragas_adapter.cache_clear()

    def test_lru_cache_returns_same_instance(self) -> None:
        """@lru_cache로 동일 인스턴스를 반환한다."""
        get_ragas_adapter.cache_clear()
        first = get_ragas_adapter()
        second = get_ragas_adapter()
        assert first is second
        get_ragas_adapter.cache_clear()

    def test_has_cache_clear_method(self) -> None:
        """get_ragas_adapter()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        assert hasattr(get_ragas_adapter, "cache_clear")

    def test_dependency_overrides_pattern(self) -> None:
        """FastAPI dependency_overrides로 get_ragas_adapter를 교체할 수 있다."""
        from app.main import create_app

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_adapter = MagicMock()
        app.dependency_overrides[get_ragas_adapter] = lambda: mock_adapter
        assert get_ragas_adapter in app.dependency_overrides
        del app.dependency_overrides[get_ragas_adapter]


class TestGetCostTracker:
    """get_cost_tracker() 함수 검증."""

    def test_has_cache_clear_method(self) -> None:
        """get_cost_tracker()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        assert hasattr(get_cost_tracker, "cache_clear")

    def test_returns_llm_cost_tracker_instance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """get_cost_tracker()는 LLMCostTracker 인스턴스를 반환한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")

        # DB 초기화 (get_session_factory를 위해)
        import core.database

        importlib.reload(core.database)
        from core.database import init_db

        init_db("sqlite+aiosqlite:///:memory:")

        get_settings.cache_clear()
        get_cost_tracker.cache_clear()

        tracker = get_cost_tracker()
        assert isinstance(tracker, LLMCostTracker)

        get_settings.cache_clear()
        get_cost_tracker.cache_clear()

    def test_dependency_overrides_pattern(self) -> None:
        """FastAPI dependency_overrides로 get_cost_tracker를 교체할 수 있다."""
        from app.main import create_app

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        from unittest.mock import AsyncMock

        mock_tracker = AsyncMock(spec=LLMCostTracker)
        app.dependency_overrides[get_cost_tracker] = lambda: mock_tracker
        assert get_cost_tracker in app.dependency_overrides
        del app.dependency_overrides[get_cost_tracker]


# ==============================================================================
# Story 4.4: get_m3_report_service 검증
# ==============================================================================


class TestGetM3ReportService:
    """get_m3_report_service() 함수 검증."""

    def test_returns_m3_report_service_instance(self) -> None:
        """get_m3_report_service()는 M3ReportService 인스턴스를 반환한다."""
        from app.dependencies import get_m3_report_service
        from modules.m3.report_service import M3ReportService

        get_m3_report_service.cache_clear()
        instance = get_m3_report_service()
        assert isinstance(instance, M3ReportService)
        get_m3_report_service.cache_clear()

    def test_lru_cache_returns_same_instance(self) -> None:
        """@lru_cache로 동일 인스턴스를 반환한다."""
        from app.dependencies import get_m3_report_service

        get_m3_report_service.cache_clear()
        first = get_m3_report_service()
        second = get_m3_report_service()
        assert first is second
        get_m3_report_service.cache_clear()

    def test_has_cache_clear_method(self) -> None:
        """get_m3_report_service()에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        from app.dependencies import get_m3_report_service

        assert hasattr(get_m3_report_service, "cache_clear")
