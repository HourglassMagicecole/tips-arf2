"""Story 2.2 Acceptance Tests: API 엔드포인트 및 시드 데이터.

AC-3: 기본 템플릿 시드 데이터 — 3 Agent 유형 × 3 카테고리 = 최소 9개
AC-5: GET /api/v1/m1/templates API — APIResponse 형식, agent_type 필터링

Tests verify:
  - AC-3: 시드 데이터 정의에 최소 9개 템플릿 (3 유형 × 3 카테고리)
  - AC-3: 각 템플릿 필수 필드 존재
  - AC-3: is_default=True
  - AC-3: prompt_template 타입별 차별화
  - AC-3: parameters 기본값 포함
  - AC-5: GET /api/v1/m1/templates 정상 응답 (APIResponse)
  - AC-5: agent_type 쿼리 파라미터 필터링
  - AC-5: GET /api/v1/m1/templates/{template_id} 단일 조회
  - AC-5: 존재하지 않는 ID 시 에러 응답

All tests are in RED phase - they will fail until Story 2.2 is implemented.
Mock usage: AsyncSession (external PostgreSQL DB) is mocked for API tests.
           Seed data tests use no mocks (data definition validation).
Internal modules (Template, TemplateService, APIResponse, TemplateResponse)
                  use real objects.
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-3: 기본 템플릿 시드 데이터
# ==============================================================================


@pytest.mark.acceptance
class TestAC3SeedDataDefinition:
    """AC-3: 기본 템플릿 시드 데이터 검증.

    Given: templates 테이블이 비어 있을 때
    When: 시드 데이터 스크립트를 실행하면
    Then: 최소 3개 Agent 유형에 대한 기본 템플릿이 삽입된다
    """

    def test_ac3_seed_script_exists(self) -> None:
        """[P0] Given scripts/, When seed_templates.py 확인, Then 파일 존재."""
        seed_file = PROJECT_ROOT / "scripts" / "seed_templates.py"
        assert seed_file.exists(), "scripts/seed_templates.py must exist"

    def test_ac3_seed_data_importable(self) -> None:
        """[P0] Given seed_templates, When import, Then 시드 데이터 접근 가능."""
        # seed_templates.py에서 시드 데이터 정의를 가져올 수 있어야 한다
        # 구현에 따라 SEED_TEMPLATES, DEFAULT_TEMPLATES 등의 상수 또는
        # get_seed_data() 함수를 제공할 수 있다
        import scripts.seed_templates as seed_module

        # 시드 데이터에 접근 가능한 방법이 있어야 한다
        has_data = (
            hasattr(seed_module, "SEED_TEMPLATES")
            or hasattr(seed_module, "DEFAULT_TEMPLATES")
            or hasattr(seed_module, "get_seed_data")
            or hasattr(seed_module, "seed_data")
        )
        assert has_data, (
            "seed_templates.py must expose seed data via "
            "SEED_TEMPLATES, DEFAULT_TEMPLATES, get_seed_data, or seed_data"
        )

    def test_ac3_seed_data_minimum_count(self) -> None:
        """[P0] Given 시드 데이터, When 수량 확인, Then 최소 9개 (3 유형 × 3 카테고리)."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        assert len(seed_data) >= 9, f"Seed data must have at least 9 templates, got {len(seed_data)}"

    def test_ac3_seed_data_three_agent_types(self) -> None:
        """[P0] Given 시드 데이터, When agent_type 확인, Then 3개 유형 이상."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        agent_types = {_get_field(t, "agent_type") for t in seed_data}
        assert len(agent_types) >= 3, f"Must have at least 3 agent types, got {agent_types}"

    def test_ac3_seed_data_has_required_agent_types(self) -> None:
        """[P0] Given 시드 데이터, When 유형 확인, Then 역량진단/상담/학습멘토 포함."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        agent_types = {_get_field(t, "agent_type") for t in seed_data}
        assert "역량진단" in agent_types, "Must include '역량진단' agent type"
        assert "상담" in agent_types, "Must include '상담' agent type"
        assert "학습멘토" in agent_types, "Must include '학습멘토' agent type"

    def test_ac3_seed_data_three_categories_per_type(self) -> None:
        """[P0] Given 시드 데이터, When 카테고리 확인, Then 각 유형별 3개 카테고리."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        agent_types = {_get_field(t, "agent_type") for t in seed_data}

        for agent_type in agent_types:
            categories = {_get_field(t, "category") for t in seed_data if _get_field(t, "agent_type") == agent_type}
            assert {"testing", "training", "security"}.issubset(categories), (
                f"Agent type '{agent_type}' must have testing/training/security " f"categories, got {categories}"
            )

    def test_ac3_seed_data_has_name_field(self) -> None:
        """[P0] Given 시드 데이터, When 필드 확인, Then 모든 항목에 name 존재."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            name = _get_field(t, "name")
            assert name is not None and len(str(name)) > 0, f"Seed template {i} must have non-empty 'name'"

    def test_ac3_seed_data_has_prompt_template(self) -> None:
        """[P0] Given 시드 데이터, When 필드 확인, Then prompt_template 비어있지 않음."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            prompt = _get_field(t, "prompt_template")
            assert (
                prompt is not None and len(str(prompt)) > 0
            ), f"Seed template {i} must have non-empty 'prompt_template'"

    def test_ac3_seed_data_is_default_true(self) -> None:
        """[P0] Given 시드 데이터, When is_default 확인, Then 모든 항목 True."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            is_default = _get_field(t, "is_default")
            assert is_default is True, f"Seed template {i} must have is_default=True"

    def test_ac3_seed_data_has_parameters(self) -> None:
        """[P1] Given 시드 데이터, When parameters 확인, Then 기본 파라미터 포함."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            params = _get_field(t, "parameters")
            assert params is not None, f"Seed template {i} must have parameters"
            assert isinstance(params, dict), f"Seed template {i} parameters must be dict"

    def test_ac3_seed_data_parameters_has_qa_count(self) -> None:
        """[P1] Given 시드 데이터 parameters, When 확인, Then default_qa_count 포함."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            params = _get_field(t, "parameters")
            assert "default_qa_count" in params, f"Seed template {i} parameters must include 'default_qa_count'"

    def test_ac3_seed_data_parameters_has_language(self) -> None:
        """[P1] Given 시드 데이터 parameters, When 확인, Then language 포함."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        for i, t in enumerate(seed_data):
            params = _get_field(t, "parameters")
            assert "language" in params, f"Seed template {i} parameters must include 'language'"

    def test_ac3_seed_data_prompt_template_differentiated(self) -> None:
        """[P1] Given 같은 유형의 다른 카테고리 템플릿, When 비교, Then 차별화."""
        import scripts.seed_templates as seed_module

        seed_data = _get_seed_data(seed_module)
        # 역량진단의 testing vs security 비교
        testing_prompts = [
            _get_field(t, "prompt_template")
            for t in seed_data
            if _get_field(t, "agent_type") == "역량진단" and _get_field(t, "category") == "testing"
        ]
        security_prompts = [
            _get_field(t, "prompt_template")
            for t in seed_data
            if _get_field(t, "agent_type") == "역량진단" and _get_field(t, "category") == "security"
        ]
        if testing_prompts and security_prompts:
            assert testing_prompts[0] != security_prompts[0], "testing and security prompt_templates must be different"


# ==============================================================================
# AC-5: GET /api/v1/m1/templates API
# ==============================================================================


@pytest.mark.acceptance
class TestAC5TemplatesAPIListEndpoint:
    """AC-5: GET /api/v1/m1/templates 엔드포인트 검증.

    Given: 사용자가 템플릿 목록을 조회하려 할 때
    When: GET /api/v1/m1/templates를 호출하면
    Then: APIResponse 형식으로 템플릿 목록이 반환된다
    """

    def test_ac5_api_list_templates_200(self) -> None:
        """[P0] Given 템플릿 데이터, When GET /templates, Then 200 OK."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        assert response.status_code == 200

    def test_ac5_api_list_templates_apiresponse_format(self) -> None:
        """[P0] Given 응답, When JSON 확인, Then APIResponse 형식."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "status" in data
        assert data["status"] == "success"
        assert "data" in data

    def test_ac5_api_list_templates_data_has_templates(self) -> None:
        """[P0] Given 응답 data, When 확인, Then templates 리스트 존재."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "templates" in data["data"]
        assert isinstance(data["data"]["templates"], list)

    def test_ac5_api_list_templates_data_has_total(self) -> None:
        """[P0] Given 응답 data, When 확인, Then total 필드 존재."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "total" in data["data"]
        assert isinstance(data["data"]["total"], int)

    def test_ac5_api_list_templates_has_metadata(self) -> None:
        """[P1] Given 응답, When metadata 확인, Then metadata 존재."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert "metadata" in data

    def test_ac5_api_list_templates_filter_by_agent_type(self) -> None:
        """[P0] Given agent_type 쿼리, When GET ?agent_type=역량진단, Then 필터링."""
        templates = _make_templates_list()
        filtered = [t for t in templates if t.agent_type == "역량진단"]
        client = _create_test_client_with_mock_session(filtered)

        response = client.get("/api/v1/m1/templates?agent_type=역량진단")
        assert response.status_code == 200
        data = response.json()

        for tmpl in data["data"]["templates"]:
            assert tmpl["agent_type"] == "역량진단"

    def test_ac5_api_list_templates_empty_result(self) -> None:
        """[P1] Given 빈 데이터, When GET /templates, Then 빈 리스트 + total=0."""
        client = _create_test_client_with_mock_session([])
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        assert data["status"] == "success"
        assert data["data"]["templates"] == []
        assert data["data"]["total"] == 0

    def test_ac5_api_template_response_has_required_fields(self) -> None:
        """[P0] Given 템플릿 응답, When 필드 확인, Then 필수 필드 포함."""
        client = _create_test_client_with_mock_session(_make_templates_list())
        response = client.get("/api/v1/m1/templates")
        data = response.json()

        if data["data"]["templates"]:
            tmpl = data["data"]["templates"][0]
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
                assert field in tmpl, f"Template response must include '{field}'"


@pytest.mark.acceptance
class TestAC5TemplatesAPIGetEndpoint:
    """AC-5: GET /api/v1/m1/templates/{template_id} 단일 조회.

    Given: 특정 템플릿을 조회하려 할 때
    When: GET /api/v1/m1/templates/{template_id}를 호출하면
    Then: 해당 템플릿이 APIResponse 형식으로 반환된다
    """

    def test_ac5_api_get_template_200(self) -> None:
        """[P0] Given 존재하는 template_id, When GET, Then 200 OK."""
        template = _make_single_template()
        client = _create_test_client_for_get(template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        assert response.status_code == 200

    def test_ac5_api_get_template_apiresponse_format(self) -> None:
        """[P0] Given 응답, When JSON 확인, Then APIResponse 형식."""
        template = _make_single_template()
        client = _create_test_client_for_get(template)
        response = client.get(f"/api/v1/m1/templates/{template.id}")
        data = response.json()

        assert data["status"] == "success"
        assert "data" in data

    def test_ac5_api_get_template_not_found(self) -> None:
        """[P0] Given 존재하지 않는 ID, When GET, Then 에러 응답."""
        client = _create_test_client_for_get(None)
        nonexistent_id = uuid4()
        response = client.get(f"/api/v1/m1/templates/{nonexistent_id}")

        # DataGenerationError → 400 에러 (전역 핸들러)
        assert response.status_code in (400, 404)

    def test_ac5_api_get_template_error_has_error_code(self) -> None:
        """[P0] Given 에러 응답, When JSON 확인, Then error.code 포함."""
        client = _create_test_client_for_get(None)
        nonexistent_id = uuid4()
        response = client.get(f"/api/v1/m1/templates/{nonexistent_id}")
        data = response.json()

        assert data["status"] == "error"
        assert "error" in data
        assert "code" in data["error"]
        assert data["error"]["code"] == "TEMPLATE_NOT_FOUND"


# ==============================================================================
# Helper Functions
# ==============================================================================


def _get_seed_data(seed_module):
    """시드 모듈에서 시드 데이터를 추출하는 헬퍼."""
    if hasattr(seed_module, "SEED_TEMPLATES"):
        return seed_module.SEED_TEMPLATES
    elif hasattr(seed_module, "DEFAULT_TEMPLATES"):
        return seed_module.DEFAULT_TEMPLATES
    elif hasattr(seed_module, "get_seed_data"):
        return seed_module.get_seed_data()
    elif hasattr(seed_module, "seed_data"):
        return seed_module.seed_data
    raise AttributeError("Cannot find seed data in seed_templates module")


def _get_field(template_data, field_name):
    """시드 데이터 항목에서 필드값을 추출하는 헬퍼 (dict 또는 객체)."""
    if isinstance(template_data, dict):
        return template_data.get(field_name)
    return getattr(template_data, field_name, None)


def _make_single_template():
    """테스트용 Template ORM 인스턴스 생성."""
    from core.models.template import Template

    now = datetime.now(timezone.utc)
    template = Template(
        id=uuid4(),
        name="역량진단 - 기능 검증",
        agent_type="역량진단",
        category="testing",
        prompt_template="역량진단 기능 검증 프롬프트",
        parameters={"default_qa_count": 50, "language": "ko"},
        is_default=True,
    )
    template.created_at = now
    template.updated_at = now
    return template


def _make_templates_list():
    """테스트용 Template ORM 인스턴스 리스트 생성."""
    from core.models.template import Template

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


def _create_test_client_with_mock_session(templates_to_return):
    """mock DB 세션으로 TestClient를 생성하는 헬퍼 (list 엔드포인트용).

    TemplateService를 mock하지 않는다 (내부 모듈 mock 금지).
    대신 get_db_session을 override하여 mock AsyncSession을 주입한다.
    """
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
    mock_result.scalars.return_value.all.return_value = templates_to_return
    mock_session.execute.return_value = mock_result

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)


def _create_test_client_for_get(template_or_none):
    """mock DB 세션으로 TestClient를 생성하는 헬퍼 (단일 조회용).

    get_template은 session.get()을 사용하므로 그에 맞게 mock한다.
    """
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
    mock_session.get.return_value = template_or_none

    async def override_get_db_session():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    return TestClient(app)
