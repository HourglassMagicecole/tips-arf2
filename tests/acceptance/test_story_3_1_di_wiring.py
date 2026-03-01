"""Story 3.1 인수 테스트 — DI 배선 검증.

M2Service, M2 라우터, DI 의존성이 올바르게 연결되는지 확인한다.
프로젝트 규칙: DI 배선 검증 테스트 필수 포함 (project-context.md).

검증 항목:
- M2Service 인스턴스화 정상 동작
- M2Service 핵심 메서드 존재 (load_test_suite, get_suite_summary, upload_test_suite)
- test_agent_connection이 @staticmethod로 구현
- M2 라우터가 v1_router에 등록
- DI 의존성 함수 존재 (get_db_session, get_storage_adapter)
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

# ==============================================================================
# DI 배선 검증 테스트
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiring:
    """DI 배선 검증: M2Service, 라우터, 의존성 연결."""

    def test_m2service_instantiation(self):
        """[P0] Given AsyncSession과 StorageAdapter가 주어질 때
        When M2Service(session, storage_adapter)를 생성하면
        Then 정상적으로 인스턴스가 생성된다.
        """
        from core.adapters.storage_adapter import StorageAdapter
        from modules.m2.service import M2Service

        mock_session = AsyncMock()
        mock_storage = MagicMock(spec=StorageAdapter)

        service = M2Service(session=mock_session, storage_adapter=mock_storage)
        assert service is not None

    def test_m2service_has_load_test_suite(self):
        """[P0] Given M2Service 인스턴스일 때
        When load_test_suite 메서드를 확인하면
        Then 해당 메서드가 존재한다.
        """
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "load_test_suite")
        assert callable(M2Service.load_test_suite)

    def test_m2service_has_get_suite_summary(self):
        """[P0] Given M2Service 인스턴스일 때
        When get_suite_summary 메서드를 확인하면
        Then 해당 메서드가 존재한다.
        """
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "get_suite_summary")
        assert callable(M2Service.get_suite_summary)

    def test_m2service_has_upload_test_suite(self):
        """[P0] Given M2Service 인스턴스일 때
        When upload_test_suite 메서드를 확인하면
        Then 해당 메서드가 존재한다.
        """
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "upload_test_suite")
        assert callable(M2Service.upload_test_suite)

    def test_m2service_test_agent_connection_is_staticmethod(self):
        """[P0] Given M2Service 클래스일 때
        When test_agent_connection을 확인하면
        Then @staticmethod로 구현되어 있다.
        """
        from modules.m2.service import M2Service

        # @staticmethod 검증: 클래스 __dict__에서 직접 확인
        assert isinstance(
            M2Service.__dict__["test_agent_connection"], staticmethod
        ), "test_agent_connection은 @staticmethod여야 한다"

    def test_m2_router_registered_in_v1(self):
        """[P0] Given app/api/router.py의 v1_router일 때
        When 등록된 라우터를 확인하면
        Then M2 라우터가 /m2 prefix로 등록되어 있다.
        """
        from app.api.router import v1_router

        route_paths = [route.path for route in v1_router.routes]
        # M2 라우터가 포함된 경로가 최소 1개 존재해야 함
        m2_paths = [p for p in route_paths if "/m2" in p]
        assert len(m2_paths) > 0, f"v1_router에 /m2 경로가 없습니다. 등록된 경로: {route_paths}"

    def test_di_get_db_session_exists(self):
        """[P0] Given app/dependencies.py일 때
        When get_db_session 함수를 import하면
        Then 정상적으로 import된다.
        """
        from app.dependencies import get_db_session

        assert callable(get_db_session)

    def test_di_get_storage_adapter_exists(self):
        """[P0] Given app/dependencies.py일 때
        When get_storage_adapter 함수를 import하면
        Then 정상적으로 import된다.
        """
        from app.dependencies import get_storage_adapter

        assert callable(get_storage_adapter)

    def test_m2_schemas_importable(self):
        """[P0] Given modules/m2/schemas.py가 존재할 때
        When 핵심 스키마를 import하면
        Then 모든 스키마가 정상 import된다.
        """
        from modules.m2.schemas import (
            AgentConnectionResult,
            AgentEndpointConfig,
            TestSuiteLoadResponse,
            TestSuiteSummary,
            TestSuiteUploadRequest,
            TestSuiteUploadResponse,
        )

        assert AgentConnectionResult is not None
        assert AgentEndpointConfig is not None
        assert TestSuiteSummary is not None
        assert TestSuiteLoadResponse is not None
        assert TestSuiteUploadRequest is not None
        assert TestSuiteUploadResponse is not None
