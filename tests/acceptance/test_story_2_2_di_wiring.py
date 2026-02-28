"""Story 2.2 Acceptance Tests: DI 배선 검증.

DI 배선 검증: TemplateService가 AsyncSession을 올바르게 주입받는지 확인.

Tests verify:
  - TemplateService 생성자가 AsyncSession을 받아 정상 생성
  - API 엔드포인트에서 get_db_session → TemplateService 배선
  - app/api/v1/m1.py에 라우터가 정의되어 있음
  - app/api/router.py에 m1 라우터가 include되어 있음
  - M1 전용 스키마(TemplateResponse, TemplateListResponse) 존재
  - TemplateResponse가 ORM 모델에서 변환 가능 (from_attributes=True)

All tests are in RED phase - they will fail until Story 2.2 is implemented.
Mock usage: AsyncSession (external PostgreSQL DB) is mocked.
Internal modules (TemplateService, Template, TemplateResponse) use real objects.
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# DI Wiring: TemplateService + AsyncSession
# ==============================================================================


@pytest.mark.acceptance
class TestDITemplateServiceWiring:
    """DI 배선: TemplateService가 AsyncSession을 올바르게 주입받는지 검증."""

    def test_di_template_service_accepts_async_session(self) -> None:
        """[P0] Given TemplateService, When AsyncSession 전달, Then 정상 생성."""
        from modules.m1.templates import TemplateService

        mock_session = AsyncMock()
        service = TemplateService(mock_session)
        assert service is not None

    def test_di_template_service_stores_session(self) -> None:
        """[P0] Given TemplateService 인스턴스, When 세션 확인, Then 저장됨."""
        from modules.m1.templates import TemplateService

        mock_session = AsyncMock()
        service = TemplateService(mock_session)

        # 구현에 따라 _session 또는 session 속성
        has_session = hasattr(service, "_session") or hasattr(service, "session")
        assert has_session, "TemplateService must store the session as _session or session"

    def test_di_no_separate_factory_needed(self) -> None:
        """[P1] Given app.dependencies, When 확인, Then get_template_service 없음.

        TemplateService는 API 핸들러에서 직접 생성하므로
        별도의 팩토리 함수가 필요하지 않다.
        """
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        # get_template_service가 없어야 한다 (설계 결정 #1)
        assert "get_template_service" not in content, (
            "No separate factory needed for TemplateService " "(it's created directly in API handlers)"
        )


# ==============================================================================
# DI Wiring: M1 Router 등록
# ==============================================================================


@pytest.mark.acceptance
class TestDIM1RouterRegistration:
    """DI 배선: m1 라우터가 FastAPI 앱에 올바르게 등록되는지 검증."""

    def test_di_m1_router_file_has_router(self) -> None:
        """[P0] Given app/api/v1/m1.py, When 내용 확인, Then router 정의 존재."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "router" in content, "m1.py must define a router"
        assert "APIRouter" in content, "m1.py must use APIRouter"

    def test_di_m1_router_has_templates_endpoint(self) -> None:
        """[P0] Given m1 라우터, When 엔드포인트 확인, Then /templates 존재."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "templates" in content, "m1.py must define templates endpoint"

    def test_di_router_py_includes_m1(self) -> None:
        """[P0] Given app/api/router.py, When m1 include 확인, Then 활성화."""
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        # 주석 처리가 해제되어야 한다
        assert "m1_router" in content or "m1" in content
        # 주석이 아닌 실제 include 구문이 있어야 함
        lines = content.split("\n")
        active_m1_lines = [line for line in lines if "m1" in line and not line.strip().startswith("#")]
        assert len(active_m1_lines) >= 1, "router.py must have active (uncommented) m1 router include"

    def test_di_m1_router_importable(self) -> None:
        """[P0] Given app.api.v1.m1, When import router, Then import 성공."""
        from app.api.v1.m1 import router

        assert router is not None

    def test_di_m1_api_accessible(self) -> None:
        """[P0] Given FastAPI 앱, When /api/v1/m1/templates 접근, Then 응답."""
        from unittest.mock import MagicMock

        from fastapi.testclient import TestClient

        from app.dependencies import get_db_session, get_settings
        from app.main import create_app
        from core.config import Settings

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        app.dependency_overrides[get_settings] = lambda: test_settings

        client = TestClient(app)
        response = client.get("/api/v1/m1/templates")

        # 404가 아닌 200이어야 한다 (라우터가 등록됨)
        assert response.status_code == 200, (
            f"Expected 200, got {response.status_code}. " "M1 router may not be registered in the app."
        )


# ==============================================================================
# DI Wiring: M1 스키마 (TemplateResponse, TemplateListResponse)
# ==============================================================================


@pytest.mark.acceptance
class TestDIM1Schemas:
    """DI 배선: M1 전용 스키마 검증."""

    def test_di_schemas_file_exists(self) -> None:
        """[P0] Given modules/m1/, When schemas.py 확인, Then 파일 존재."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "schemas.py"
        assert source_file.exists(), "modules/m1/schemas.py must exist"

    def test_di_template_response_importable(self) -> None:
        """[P0] Given modules.m1.schemas, When import, Then TemplateResponse 존재."""
        from modules.m1.schemas import TemplateResponse

        assert TemplateResponse is not None

    def test_di_template_response_is_pydantic_model(self) -> None:
        """[P0] Given TemplateResponse, When 상속 확인, Then BaseModel 상속."""
        from pydantic import BaseModel

        from modules.m1.schemas import TemplateResponse

        assert issubclass(TemplateResponse, BaseModel)

    def test_di_template_response_has_from_attributes(self) -> None:
        """[P0] Given TemplateResponse, When model_config 확인, Then from_attributes=True."""
        from modules.m1.schemas import TemplateResponse

        config = TemplateResponse.model_config
        assert (
            config.get("from_attributes") is True
        ), "TemplateResponse must have from_attributes=True for ORM conversion"

    def test_di_template_response_has_required_fields(self) -> None:
        """[P0] Given TemplateResponse, When 필드 확인, Then 필수 필드 존재."""
        from modules.m1.schemas import TemplateResponse

        fields = TemplateResponse.model_fields
        required_fields = [
            "id",
            "name",
            "agent_type",
            "category",
            "prompt_template",
            "parameters",
            "is_default",
        ]
        for field in required_fields:
            assert field in fields, f"TemplateResponse must have '{field}' field"

    def test_di_template_response_from_orm_instance(self) -> None:
        """[P0] Given Template ORM 인스턴스, When model_validate, Then 변환 성공."""
        from core.models.template import Template
        from modules.m1.schemas import TemplateResponse

        now = datetime.now(timezone.utc)
        template = Template(
            id=uuid4(),
            name="테스트 템플릿",
            agent_type="역량진단",
            category="testing",
            prompt_template="프롬프트 내용",
            parameters={"default_qa_count": 50},
            is_default=True,
        )
        template.created_at = now
        template.updated_at = now

        response = TemplateResponse.model_validate(template)
        assert response.name == "테스트 템플릿"
        assert response.agent_type == "역량진단"
        assert response.category == "testing"

    def test_di_template_list_response_importable(self) -> None:
        """[P0] Given modules.m1.schemas, When import, Then TemplateListResponse 존재."""
        from modules.m1.schemas import TemplateListResponse

        assert TemplateListResponse is not None

    def test_di_template_list_response_has_templates_and_total(self) -> None:
        """[P0] Given TemplateListResponse, When 필드 확인, Then templates+total."""
        from modules.m1.schemas import TemplateListResponse

        fields = TemplateListResponse.model_fields
        assert "templates" in fields, "TemplateListResponse must have 'templates' field"
        assert "total" in fields, "TemplateListResponse must have 'total' field"

    def test_di_template_list_response_instantiation(self) -> None:
        """[P1] Given TemplateListResponse, When 인스턴스 생성, Then 정상."""
        from modules.m1.schemas import TemplateListResponse, TemplateResponse

        now = datetime.now(timezone.utc)
        tmpl = TemplateResponse(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters={},
            is_default=True,
            created_at=now,
            updated_at=now,
        )
        list_response = TemplateListResponse(
            templates=[tmpl],
            total=1,
        )
        assert list_response.total == 1
        assert len(list_response.templates) == 1
