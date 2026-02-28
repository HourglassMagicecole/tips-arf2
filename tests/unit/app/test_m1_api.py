"""M1 API 엔드포인트 단위 테스트.

GET /api/v1/m1/templates, GET /api/v1/m1/templates/{template_id}를 검증한다.

Mock 사용: get_db_session (외부 PostgreSQL DB 접근 mock 허용).
내부 모듈 (TemplateService, Template, APIResponse) — 실제 객체 사용.
TemplateService를 mock하지 않는다 (내부 모듈 mock 금지).
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.template import Template


@pytest.fixture
def test_settings():
    """테스트용 Settings."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
    )


@pytest.fixture
def sample_templates():
    """테스트용 Template ORM 인스턴스 리스트."""
    now = datetime.now(timezone.utc)
    templates = [
        Template(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="역량진단 기능 검증 프롬프트",
            parameters={"default_qa_count": 50, "language": "ko"},
            is_default=True,
        ),
        Template(
            id=uuid4(),
            name="상담 - 학습 데이터",
            agent_type="상담",
            category="training",
            prompt_template="상담 학습 데이터 프롬프트",
            parameters={"default_qa_count": 30, "language": "ko"},
            is_default=True,
        ),
    ]
    for t in templates:
        t.created_at = now
        t.updated_at = now
    return templates


def _make_client_for_list(test_settings, templates_to_return):
    """list 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = templates_to_return
    mock_session.execute.return_value = mock_result

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


def _make_client_for_get(test_settings, template_or_none):
    """단일 조회 엔드포인트용 TestClient를 생성한다."""
    app = create_app(settings=test_settings)

    mock_session = AsyncMock()
    mock_session.get.return_value = template_or_none

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


class TestListTemplatesAPI:
    """GET /api/v1/m1/templates 엔드포인트 검증."""

    def test_list_templates_200(self, test_settings, sample_templates) -> None:
        """정상 조회: 200 OK."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        assert response.status_code == 200

    def test_list_templates_apiresponse_format(self, test_settings, sample_templates) -> None:
        """APIResponse 형식 반환."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data
        assert "templates" in data["data"]
        assert "total" in data["data"]

    def test_list_templates_total_count(self, test_settings, sample_templates) -> None:
        """total이 실제 목록 수와 일치한다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["data"]["total"] == len(sample_templates)

    def test_list_templates_filter_agent_type(self, test_settings, sample_templates) -> None:
        """agent_type 쿼리 파라미터로 필터링."""
        filtered = [t for t in sample_templates if t.agent_type == "역량진단"]
        client = _make_client_for_list(test_settings, filtered)
        response = client.get("/api/v1/m1/templates?agent_type=역량진단")
        data = response.json()

        assert response.status_code == 200
        for tmpl in data["data"]["templates"]:
            assert tmpl["agent_type"] == "역량진단"

    def test_list_templates_empty(self, test_settings) -> None:
        """빈 결과: 빈 리스트 + total=0."""
        client = _make_client_for_list(test_settings, [])
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["status"] == "success"
        assert data["data"]["templates"] == []
        assert data["data"]["total"] == 0

    def test_list_templates_has_metadata(self, test_settings, sample_templates) -> None:
        """응답에 metadata가 포함된다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "metadata" in data

    def test_list_templates_has_required_fields(self, test_settings, sample_templates) -> None:
        """템플릿 응답에 필수 필드가 포함된다."""
        client = _make_client_for_list(test_settings, sample_templates)
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        if data["data"]["templates"]:
            tmpl = data["data"]["templates"][0]
            for field in [
                "id",
                "name",
                "agent_type",
                "category",
                "prompt_template",
                "parameters",
                "is_default",
            ]:
                assert field in tmpl, f"Missing field: {field}"


class TestGetTemplateAPI:
    """GET /api/v1/m1/templates/{template_id} 엔드포인트 검증."""

    def test_get_template_200(self, test_settings, sample_templates) -> None:
        """존재하는 template_id: 200 OK."""
        template = sample_templates[0]
        client = _make_client_for_get(test_settings, template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        assert response.status_code == 200

    def test_get_template_apiresponse_format(self, test_settings, sample_templates) -> None:
        """APIResponse 형식 반환."""
        template = sample_templates[0]
        client = _make_client_for_get(test_settings, template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data

    def test_get_template_not_found(self, test_settings) -> None:
        """존재하지 않는 ID: 에러 응답 (400)."""
        client = _make_client_for_get(test_settings, None)
        response = client.get(f"/api/v1/m1/templates/{uuid4()}")
        assert response.status_code in (400, 404)

    def test_get_template_error_has_code(self, test_settings) -> None:
        """에러 응답에 error.code가 포함된다."""
        client = _make_client_for_get(test_settings, None)
        response = client.get(f"/api/v1/m1/templates/{uuid4()}")
        data = response.json()

        assert data["status"] == "error"
        assert "error" in data
        assert data["error"]["code"] == "TEMPLATE_NOT_FOUND"
