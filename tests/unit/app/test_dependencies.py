"""get_settings DI 함수 단위 테스트.

app/dependencies.py의 get_settings()가 올바르게 동작하는지 검증한다.
- Settings 인스턴스 반환
- @lru_cache로 싱글턴 보장
- cache_clear 메서드 존재
"""

import pytest

from app.dependencies import get_settings
from core.config import Settings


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
