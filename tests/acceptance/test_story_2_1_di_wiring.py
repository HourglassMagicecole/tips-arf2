"""Story 2.1 Acceptance Tests: AutoRAG Adapter — DI Wiring Verification.

DI 배선 검증: get_autorag_adapter()가 AutoRAGAdapter를 올바르게 생성하고 반환하는지 확인.

Tests verify:
  - get_autorag_adapter 함수가 app.dependencies에 존재
  - get_autorag_adapter가 AutoRAGAdapter 인스턴스를 반환
  - AutoRAGAdapter가 StorageAdapter를 올바르게 주입받음
  - @lru_cache 적용 여부 (싱글턴)
  - FastAPI dependency_overrides로 교체 가능
  - app/dependencies.py에 AutoRAGAdapter 관련 import 존재

All tests are in RED phase - they will fail until Story 2.1 is implemented.
Mock usage: StorageAdapter (external service) and boto3 are mocked.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.config import Settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# DI Wiring Verification
# ==============================================================================


@pytest.mark.acceptance
class TestDIAutoRAGAdapterWiring:
    """DI wiring: get_autorag_adapter()가 올바르게 동작하는지 검증.

    의존성 체인: Settings → StorageAdapter → AutoRAGAdapter
    """

    def test_di_get_autorag_adapter_importable(self) -> None:
        """DI: get_autorag_adapter를 app.dependencies에서 import할 수 있다."""
        from app.dependencies import get_autorag_adapter

        assert callable(get_autorag_adapter)

    def test_di_get_autorag_adapter_returns_autorag_adapter(self) -> None:
        """DI: get_autorag_adapter()가 AutoRAGAdapter 인스턴스를 반환한다."""
        from app.dependencies import get_autorag_adapter, get_settings, get_storage_adapter
        from core.adapters.autorag_adapter import AutoRAGAdapter

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            adapter = get_autorag_adapter()
            assert isinstance(adapter, AutoRAGAdapter)

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()

    def test_di_get_autorag_adapter_has_cache_clear(self) -> None:
        """DI: get_autorag_adapter에 cache_clear 메서드가 존재한다 (@lru_cache 확인)."""
        from app.dependencies import get_autorag_adapter

        assert hasattr(get_autorag_adapter, "cache_clear")

    def test_di_get_autorag_adapter_singleton(self) -> None:
        """DI: get_autorag_adapter()가 동일 인스턴스를 반환한다 (싱글턴)."""
        from app.dependencies import get_autorag_adapter, get_settings, get_storage_adapter

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            first = get_autorag_adapter()
            second = get_autorag_adapter()
            assert first is second

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()

    def test_di_dependencies_py_imports_autorag_adapter(self) -> None:
        """DI: app/dependencies.py에 AutoRAGAdapter 관련 import가 존재한다."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert "AutoRAGAdapter" in content or "autorag_adapter" in content, (
            "app/dependencies.py must reference AutoRAGAdapter"
        )

    def test_di_dependencies_py_has_get_autorag_adapter_function(self) -> None:
        """DI: app/dependencies.py에 get_autorag_adapter 함수가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert "def get_autorag_adapter" in content, (
            "app/dependencies.py must define get_autorag_adapter function"
        )

    def test_di_get_autorag_adapter_can_be_overridden(self) -> None:
        """DI: FastAPI dependency_overrides로 get_autorag_adapter를 교체할 수 있다."""
        from app.dependencies import get_autorag_adapter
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

        # Cleanup
        del app.dependency_overrides[get_autorag_adapter]

    def test_di_autorag_adapter_receives_storage_adapter(self) -> None:
        """DI: AutoRAGAdapter가 StorageAdapter를 DI로 주입받는다."""
        from app.dependencies import get_autorag_adapter, get_settings, get_storage_adapter
        from core.adapters.autorag_adapter import AutoRAGAdapter

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()

        with patch("core.adapters.storage_adapter.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            adapter = get_autorag_adapter()
            assert isinstance(adapter, AutoRAGAdapter)
            # AutoRAGAdapter 내부에 StorageAdapter가 있어야 함
            # (구현에 따라 _storage_adapter 또는 storage_adapter 속성)
            has_storage = (
                hasattr(adapter, "_storage_adapter")
                or hasattr(adapter, "storage_adapter")
            )
            assert has_storage, "AutoRAGAdapter must have a storage_adapter attribute"

        get_settings.cache_clear()
        get_storage_adapter.cache_clear()
        if hasattr(get_autorag_adapter, "cache_clear"):
            get_autorag_adapter.cache_clear()
