"""M3 DI 배선 단위 테스트.

Task 6: get_m3_service(), get_m3_analyzer() 팩토리 존재 및 반환 타입 검증.
"""

from __future__ import annotations

from unittest.mock import create_autospec, patch

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service


class TestDIM3Factories:
    """Task 6: DI 팩토리 존재 및 타입 검증."""

    def test_get_m3_analyzer_exists(self) -> None:
        """get_m3_analyzer 팩토리 함수가 존재한다."""
        from app.dependencies import get_m3_analyzer

        assert callable(get_m3_analyzer)

    def test_get_m3_service_exists(self) -> None:
        """get_m3_service 팩토리 함수가 존재한다."""
        from app.dependencies import get_m3_service

        assert callable(get_m3_service)

    def test_get_m3_analyzer_returns_correct_type(self) -> None:
        """get_m3_analyzer가 M3Analyzer 인스턴스를 반환한다."""
        from app.dependencies import get_m3_analyzer

        get_m3_analyzer.cache_clear()
        result = get_m3_analyzer()
        assert isinstance(result, M3Analyzer)
        get_m3_analyzer.cache_clear()

    def test_get_m3_service_returns_correct_type(self) -> None:
        """get_m3_service가 M3Service 인스턴스를 반환한다.

        NOTE: get_m3_service()는 Story 5.2에서 @lru_cache를 제거함
        (patch("modules.m3.service.M3Service") 호환을 위해 매 호출마다 새 인스턴스 생성).
        """
        from app.dependencies import get_m3_service

        mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
        mock_storage = create_autospec(StorageAdapter, instance=True)
        mock_analyzer = M3Analyzer()

        with (
            patch("app.dependencies.get_autorag_adapter", return_value=mock_autorag),
            patch("app.dependencies.get_storage_adapter", return_value=mock_storage),
            patch("app.dependencies.get_m3_analyzer", return_value=mock_analyzer),
        ):
            result = get_m3_service()
            assert isinstance(result, M3Service)
