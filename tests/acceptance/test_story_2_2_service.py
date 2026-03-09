"""Story 2.2 Acceptance Tests: TemplateService.

AC-4: TemplateService — list_templates, get_template

Tests verify:
  - AC-4: TemplateService 클래스가 modules/m1/templates.py에 존재
  - AC-4: 생성자가 AsyncSession을 받음
  - AC-4: list_templates(agent_type 필터), get_template(template_id) 메서드
  - AC-4: 존재하지 않는 template_id 시 DataGenerationError (TEMPLATE_NOT_FOUND)

All tests are in RED phase - they will fail until Story 2.2 is implemented.
Mock usage: AsyncSession (external PostgreSQL DB) is mocked.
Internal modules (Template ORM, TemplateResponse, DataGenerationError) use real objects.
"""

import inspect
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import ARFBaseError, DataGenerationError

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
        agent_type="역량진단",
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
            agent_type="역량진단",
            parameters={"default_qa_count": 50},
            is_default=True,
        ),
        Template(
            id=uuid4(),
            agent_type="상담",
            parameters={"default_qa_count": 30},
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

    def test_ac4_list_templates_is_async(self) -> None:
        """[P0] Given list_templates, When async 확인, Then 코루틴 함수."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.list_templates)

    def test_ac4_get_template_is_async(self) -> None:
        """[P0] Given get_template, When async 확인, Then 코루틴 함수."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.get_template)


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
        assert result.agent_type == sample_template.agent_type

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
