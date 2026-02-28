"""FastAPI 앱 초기화 통합 테스트.

app/main.py의 create_app()이 올바르게 동작하는지 검증한다.
- /health 엔드포인트 응답
- CORS 미들웨어 설정
- /api/v1 라우터 통합
- lifespan DB 초기화/정리
"""

import importlib

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.main import create_app
from core.config import Settings


@pytest.fixture()
def app_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """통합 테스트용 Settings 인스턴스."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/testdb")
    monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
    monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
    monkeypatch.setenv("CORS_ORIGINS", '["http://integration-test.local"]')

    return Settings()


class TestHealthEndpoint:
    """헬스체크 엔드포인트 검증."""

    def test_health_returns_200(self, app_settings: Settings) -> None:
        """/health가 200 응답을 반환한다."""
        application = create_app(settings=app_settings)
        client = TestClient(application)
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_returns_ok_status(self, app_settings: Settings) -> None:
        """/health가 {"status": "ok"}을 반환한다."""
        application = create_app(settings=app_settings)
        client = TestClient(application)
        response = client.get("/health")
        assert response.json() == {"status": "ok"}


class TestCORSMiddleware:
    """CORS 미들웨어 검증."""

    def test_cors_allows_configured_origin(self, app_settings: Settings) -> None:
        """설정된 origin의 CORS 요청을 허용한다."""
        application = create_app(settings=app_settings)
        client = TestClient(application)

        response = client.options(
            "/health",
            headers={
                "Origin": "http://integration-test.local",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.headers.get("access-control-allow-origin") == "http://integration-test.local"

    def test_cors_rejects_unknown_origin(self, app_settings: Settings) -> None:
        """설정에 없는 origin의 CORS 요청을 거부한다."""
        application = create_app(settings=app_settings)
        client = TestClient(application)

        response = client.options(
            "/health",
            headers={
                "Origin": "http://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        allowed_origin = response.headers.get("access-control-allow-origin")
        assert allowed_origin != "http://evil.example.com"


class TestAPIV1RouterIntegration:
    """/api/v1 라우터 통합 검증.

    전역 v1_router를 수정하지 않고, 별도 테스트 라우터를 생성하여
    /api/v1 prefix가 올바르게 동작하는지 확인한다.
    """

    def test_api_v1_prefix_accessible(self, app_settings: Settings) -> None:
        """/api/v1 prefix로 라우터가 접근 가능하다."""
        application = create_app(settings=app_settings)

        # 별도 테스트 라우터 생성 (전역 v1_router 변경 없음)
        test_router = APIRouter()

        @test_router.get("/test-integration")
        async def test_endpoint() -> dict:
            return {"integration": "ok"}

        application.include_router(test_router, prefix="/api/v1")
        client = TestClient(application)

        response = client.get("/api/v1/test-integration")
        assert response.status_code == 200
        assert response.json() == {"integration": "ok"}


class TestLifespanDbInitialization:
    """lifespan에서 DB 초기화/정리가 올바르게 수행되는지 검증."""

    def test_lifespan_initializes_db_on_startup(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """앱 startup 시 lifespan이 init_db를 호출하여 DB가 초기화된다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, get_session_factory

        # SQLite in-memory로 Settings 구성
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://localhost"]')

        settings = Settings()
        application = create_app(settings=settings)

        # TestClient의 with 블록 진입 시 lifespan startup이 실행된다
        with TestClient(application):
            # startup 이후이므로 DB 엔진과 세션 팩토리가 초기화되어 있어야 한다
            engine = get_engine()
            assert engine is not None

            factory = get_session_factory()
            assert factory is not None

    def test_lifespan_cleans_up_db_on_shutdown(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """앱 shutdown 시 lifespan이 close_db를 호출하여 DB가 정리된다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, get_session_factory

        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
        monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
        monkeypatch.setenv("CORS_ORIGINS", '["http://localhost"]')

        settings = Settings()
        application = create_app(settings=settings)

        # with 블록을 빠져나오면 lifespan shutdown이 실행된다
        with TestClient(application):
            pass

        # shutdown 이후에는 DB가 리셋되어 접근 불가해야 한다
        with pytest.raises(RuntimeError, match="Database not initialized"):
            get_engine()
        with pytest.raises(RuntimeError, match="Database not initialized"):
            get_session_factory()
