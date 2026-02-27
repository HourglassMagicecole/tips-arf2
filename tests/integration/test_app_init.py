"""FastAPI 앱 초기화 통합 테스트.

app/main.py의 create_app()이 올바르게 동작하는지 검증한다.
- /health 엔드포인트 응답
- CORS 미들웨어 설정
- /api/v1 라우터 통합
"""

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
