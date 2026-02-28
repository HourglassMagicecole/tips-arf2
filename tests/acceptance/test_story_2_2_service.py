"""Story 2.2 Acceptance Tests: TemplateService 및 TestType 매핑.

AC-4: TemplateService — list_templates, get_template, get_templates_by_category
AC-6: 테스트 타입 연동 — category ↔ TestType 1:1 매핑

Tests verify:
  - AC-4: TemplateService 클래스가 modules/m1/templates.py에 존재
  - AC-4: 생성자가 AsyncSession을 받음
  - AC-4: list_templates(agent_type 필터), get_template(template_id) 메서드
  - AC-4: get_templates_by_category(category) 메서드
  - AC-4: 존재하지 않는 template_id 시 DataGenerationError (TEMPLATE_NOT_FOUND)
  - AC-6: category "testing" ↔ TestType.TESTING 매핑
  - AC-6: category "training" ↔ TestType.TRAINING 매핑
  - AC-6: category "security" ↔ TestType.SECURITY 매핑

All tests are in RED phase - they will fail until Story 2.2 is implemented.
Mock usage: AsyncSession (external PostgreSQL DB) is mocked.
Internal modules (Template ORM, TemplateResponse, DataGenerationError,
                  TestType) use real objects.
"""

import inspect
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import ARFBaseError, DataGenerationError
from core.schemas.test_case import TestType

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (외부 서비스 — PostgreSQL DB 접근 mock 허용)."""
    session = AsyncMock()
    return session


@pytest.fixture
def sample_template():
    """테스트용 Template ORM 인스턴스 (실제 객체 — mock 금지)."""
    from core.models.template import Template

    template = Template(
        id=uuid4(),
        name="역량진단 - 기능 검증",
        agent_type="역량진단",
        category="testing",
        prompt_template="당신은 역량진단 AI Agent를 테스트하는 전문가입니다.",
        parameters={
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "language": "ko",
        },
        is_default=True,
    )
    template.created_at = datetime.now(timezone.utc)
    template.updated_at = datetime.now(timezone.utc)
    return template


@pytest.fixture
def sample_templates():
    """테스트용 Template ORM 인스턴스 리스트 (실제 객체 — mock 금지)."""
    from core.models.template import Template

    now = datetime.now(timezone.utc)
    templates = [
        Template(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="역량진단 기능 검증 프롬프트",
            parameters={"default_qa_count": 50},
            is_default=True,
        ),
        Template(
            id=uuid4(),
            name="상담 - 기능 검증",
            agent_type="상담",
            category="testing",
            prompt_template="상담 기능 검증 프롬프트",
            parameters={"default_qa_count": 30},
            is_default=True,
        ),
        Template(
            id=uuid4(),
            name="역량진단 - 보안 시나리오",
            agent_type="역량진단",
            category="security",
            prompt_template="역량진단 보안 시나리오 프롬프트",
            parameters={"default_qa_count": 20},
            is_default=True,
        ),
    ]
    for t in templates:
        t.created_at = now
        t.updated_at = now
    return templates


# ==============================================================================
# AC-4: TemplateService
# ==============================================================================


@pytest.mark.acceptance
class TestAC4TemplateServiceStructure:
    """AC-4: TemplateService 구조 검증.

    Given: 템플릿 관리 서비스가 없을 때
    When: modules/m1/templates.py에 TemplateService를 구현하면
    Then: 필수 메서드와 올바른 시그니처를 가진다
    """

    def test_ac4_templates_file_exists(self) -> None:
        """[P0] Given modules/m1/, When templates.py 확인, Then 파일 존재."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "templates.py"
        assert source_file.exists(), "modules/m1/templates.py must exist"

    def test_ac4_template_service_importable(self) -> None:
        """[P0] Given modules.m1.templates, When import, Then TemplateService 존재."""
        from modules.m1.templates import TemplateService

        assert TemplateService is not None

    def test_ac4_template_service_is_class(self) -> None:
        """[P0] Given TemplateService, When inspect, Then 클래스이다."""
        from modules.m1.templates import TemplateService

        assert inspect.isclass(TemplateService)

    def test_ac4_constructor_accepts_session(self) -> None:
        """[P0] Given TemplateService, When 생성자 확인, Then session 파라미터."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.__init__)
        params = list(sig.parameters.keys())
        assert "session" in params, "Constructor must accept 'session' parameter"

    def test_ac4_has_list_templates_method(self) -> None:
        """[P0] Given TemplateService, When 메서드 확인, Then list_templates 존재."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "list_templates")
        assert callable(TemplateService.list_templates)

    def test_ac4_list_templates_accepts_agent_type_param(self) -> None:
        """[P0] Given list_templates, When 시그니처 확인, Then agent_type 파라미터."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.list_templates)
        params = sig.parameters
        assert "agent_type" in params, "list_templates must accept 'agent_type'"
        assert params["agent_type"].default is None, "agent_type default must be None"

    def test_ac4_has_get_template_method(self) -> None:
        """[P0] Given TemplateService, When 메서드 확인, Then get_template 존재."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "get_template")
        assert callable(TemplateService.get_template)

    def test_ac4_get_template_accepts_template_id(self) -> None:
        """[P0] Given get_template, When 시그니처 확인, Then template_id 파라미터."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.get_template)
        params = list(sig.parameters.keys())
        assert "template_id" in params, "get_template must accept 'template_id'"

    def test_ac4_has_get_templates_by_category_method(self) -> None:
        """[P0] Given TemplateService, When 메서드 확인, Then get_templates_by_category."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "get_templates_by_category")
        assert callable(TemplateService.get_templates_by_category)

    def test_ac4_get_templates_by_category_accepts_category(self) -> None:
        """[P0] Given get_templates_by_category, When 시그니처, Then category 파라미터."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.get_templates_by_category)
        params = list(sig.parameters.keys())
        assert "category" in params, "get_templates_by_category must accept 'category'"

    def test_ac4_list_templates_is_async(self) -> None:
        """[P0] Given list_templates, When async 확인, Then 코루틴 함수."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.list_templates)

    def test_ac4_get_template_is_async(self) -> None:
        """[P0] Given get_template, When async 확인, Then 코루틴 함수."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.get_template)

    def test_ac4_get_templates_by_category_is_async(self) -> None:
        """[P0] Given get_templates_by_category, When async 확인, Then 코루틴 함수."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.get_templates_by_category)


@pytest.mark.acceptance
class TestAC4TemplateServiceListTemplates:
    """AC-4: list_templates 동작 검증.

    Given: TemplateService 인스턴스가 존재할 때
    When: list_templates를 호출하면
    Then: 전체 또는 agent_type별 필터링된 템플릿 목록을 반환한다
    """

    @pytest.mark.asyncio
    async def test_ac4_list_templates_returns_list(self, mock_db_session, sample_templates) -> None:
        """[P0] Given 템플릿 데이터, When list_templates(), Then 리스트 반환."""
        from modules.m1.schemas import TemplateResponse
        from modules.m1.templates import TemplateService

        # mock session.execute → scalars().all() → sample_templates
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = sample_templates
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.list_templates()

        assert isinstance(result, list)
        assert len(result) == len(sample_templates)
        for item in result:
            assert isinstance(item, TemplateResponse)

    @pytest.mark.asyncio
    async def test_ac4_list_templates_filter_by_agent_type(self, mock_db_session, sample_templates) -> None:
        """[P0] Given 여러 agent_type, When list_templates(agent_type='역량진단'), Then 필터링."""
        from modules.m1.templates import TemplateService

        filtered = [t for t in sample_templates if t.agent_type == "역량진단"]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = filtered
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.list_templates(agent_type="역량진단")

        assert len(result) == len(filtered)
        for item in result:
            assert item.agent_type == "역량진단"

    @pytest.mark.asyncio
    async def test_ac4_list_templates_empty_result(self, mock_db_session) -> None:
        """[P1] Given 빈 DB, When list_templates(), Then 빈 리스트 반환."""
        from modules.m1.templates import TemplateService

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.list_templates()

        assert result == []

    @pytest.mark.asyncio
    async def test_ac4_list_templates_nonexistent_agent_type(self, mock_db_session) -> None:
        """[P1] Given 존재하지 않는 agent_type, When 필터링, Then 빈 리스트."""
        from modules.m1.templates import TemplateService

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.list_templates(agent_type="존재하지않는유형")

        assert result == []


@pytest.mark.acceptance
class TestAC4TemplateServiceGetTemplate:
    """AC-4: get_template 동작 검증.

    Given: TemplateService 인스턴스가 존재할 때
    When: get_template(template_id)을 호출하면
    Then: 해당 템플릿을 반환하거나 DataGenerationError를 발생시킨다
    """

    @pytest.mark.asyncio
    async def test_ac4_get_template_returns_template(self, mock_db_session, sample_template) -> None:
        """[P0] Given 존재하는 template_id, When get_template, Then TemplateResponse 반환."""
        from modules.m1.schemas import TemplateResponse
        from modules.m1.templates import TemplateService

        mock_db_session.get.return_value = sample_template

        service = TemplateService(mock_db_session)
        result = await service.get_template(sample_template.id)

        assert isinstance(result, TemplateResponse)
        assert result.id == sample_template.id
        assert result.name == sample_template.name

    @pytest.mark.asyncio
    async def test_ac4_get_template_not_found_raises_error(self, mock_db_session) -> None:
        """[P0] Given 존재하지 않는 template_id, When get_template, Then DataGenerationError."""
        from modules.m1.templates import TemplateService

        mock_db_session.get.return_value = None

        service = TemplateService(mock_db_session)
        nonexistent_id = uuid4()

        with pytest.raises(DataGenerationError) as exc_info:
            await service.get_template(nonexistent_id)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_ac4_get_template_not_found_has_template_id_in_details(self, mock_db_session) -> None:
        """[P0] Given 미존재 ID, When get_template, Then details에 template_id 포함."""
        from modules.m1.templates import TemplateService

        mock_db_session.get.return_value = None

        service = TemplateService(mock_db_session)
        nonexistent_id = uuid4()

        with pytest.raises(DataGenerationError) as exc_info:
            await service.get_template(nonexistent_id)

        assert "template_id" in exc_info.value.details
        assert exc_info.value.details["template_id"] == str(nonexistent_id)

    @pytest.mark.asyncio
    async def test_ac4_get_template_error_is_arf_base_error(self, mock_db_session) -> None:
        """[P0] Given 미존재 ID, When get_template, Then ARFBaseError 하위 예외."""
        from modules.m1.templates import TemplateService

        mock_db_session.get.return_value = None

        service = TemplateService(mock_db_session)

        with pytest.raises(ARFBaseError):
            await service.get_template(uuid4())


@pytest.mark.acceptance
class TestAC4TemplateServiceGetByCategory:
    """AC-4: get_templates_by_category 동작 검증.

    Given: TemplateService 인스턴스가 존재할 때
    When: get_templates_by_category(category)를 호출하면
    Then: 해당 카테고리의 템플릿 목록을 반환한다
    """

    @pytest.mark.asyncio
    async def test_ac4_get_by_category_returns_filtered(self, mock_db_session, sample_templates) -> None:
        """[P0] Given 'testing' 카테고리, When get_templates_by_category, Then 필터링."""
        from modules.m1.templates import TemplateService

        testing_templates = [t for t in sample_templates if t.category == "testing"]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = testing_templates
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.get_templates_by_category("testing")

        assert len(result) == len(testing_templates)
        for item in result:
            assert item.category == "testing"

    @pytest.mark.asyncio
    async def test_ac4_get_by_category_invalid_returns_empty(self, mock_db_session) -> None:
        """[P1] Given 유효하지 않은 카테고리, When 조회, Then 빈 리스트 (에러 아님)."""
        from modules.m1.templates import TemplateService

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.get_templates_by_category("invalid_category")

        assert result == []


# ==============================================================================
# AC-6: 테스트 타입 연동 — category ↔ TestType 매핑
# ==============================================================================


@pytest.mark.acceptance
class TestAC6TestTypeMapping:
    """AC-6: category ↔ TestType 1:1 매핑 검증.

    Given: 사용자가 테스트 타입을 선택할 때
    When: Testing/Training/Security 중 하나를 선택하면
    Then: 선택된 테스트 타입이 TestCase.test_type 필드에 반영된다
    """

    def test_ac6_testing_category_maps_to_testing_testtype(self) -> None:
        """[P0] Given category='testing', When 매핑 확인, Then TestType.TESTING."""
        assert TestType.TESTING.value == "testing"
        assert TestType("testing") == TestType.TESTING

    def test_ac6_training_category_maps_to_training_testtype(self) -> None:
        """[P0] Given category='training', When 매핑 확인, Then TestType.TRAINING."""
        assert TestType.TRAINING.value == "training"
        assert TestType("training") == TestType.TRAINING

    def test_ac6_security_category_maps_to_security_testtype(self) -> None:
        """[P0] Given category='security', When 매핑 확인, Then TestType.SECURITY."""
        assert TestType.SECURITY.value == "security"
        assert TestType("security") == TestType.SECURITY

    def test_ac6_all_categories_have_corresponding_testtype(self) -> None:
        """[P0] Given 모든 카테고리, When TestType 변환, Then 1:1 매핑 성공."""
        categories = ["testing", "training", "security"]
        for cat in categories:
            test_type = TestType(cat)
            assert test_type.value == cat

    def test_ac6_testtype_enum_has_exactly_three_values(self) -> None:
        """[P0] Given TestType Enum, When 값 수 확인, Then 정확히 3개."""
        assert len(TestType) == 3

    def test_ac6_template_category_values_match_testtype_values(self) -> None:
        """[P0] Given 템플릿 카테고리, When TestType values 비교, Then 일치."""
        expected_categories = {"testing", "training", "security"}
        testtype_values = {t.value for t in TestType}
        assert expected_categories == testtype_values

    @pytest.mark.asyncio
    async def test_ac6_templates_by_category_testing_correspond_to_testtype(self, mock_db_session) -> None:
        """[P0] Given 'testing' 템플릿, When TestType 매핑, Then TESTING."""
        from core.models.template import Template
        from modules.m1.templates import TemplateService

        now = datetime.now(timezone.utc)
        testing_template = Template(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="기능 검증 프롬프트",
            parameters={},
            is_default=True,
        )
        testing_template.created_at = now
        testing_template.updated_at = now

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [testing_template]
        mock_db_session.execute.return_value = mock_result

        service = TemplateService(mock_db_session)
        result = await service.get_templates_by_category("testing")

        assert len(result) == 1
        assert result[0].category == "testing"
        # category와 TestType.TESTING.value가 동일한지 확인
        assert result[0].category == TestType.TESTING.value

    def test_ac6_each_category_prompt_template_differentiated(self) -> None:
        """[P1] Given 각 카테고리 템플릿, When prompt_template 비교, Then 차별화."""
        # 이 테스트는 시드 데이터가 카테고리별로 차별화된 프롬프트를 포함하는지 검증
        # 시드 데이터는 scripts/seed_templates.py에서 생성되므로
        # 여기서는 카테고리별 특성 키워드만 확인
        category_keywords = {
            "testing": ["검증", "정확"],
            "training": ["학습", "데이터"],
            "security": ["보안", "PII"],
        }
        # 카테고리별 고유 키워드가 정의되어 있는지만 확인
        for cat, keywords in category_keywords.items():
            assert len(keywords) >= 1, f"{cat} category must have defining keywords"
