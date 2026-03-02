"""TemplateService 단위 테스트.

list_templates, get_template, get_templates_by_category,
category ↔ TestType 매핑을 검증한다.

Mock 사용: AsyncSession (외부 PostgreSQL DB 접근 mock 허용).
내부 모듈 (Template, TemplateResponse, DataGenerationError, TestType) — 실제 객체 사용.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from core.exceptions import ARFBaseError, DataGenerationError
from core.models.template import Template
from core.schemas.test_case import TestType
from modules.m1.schemas import TemplateCreateRequest, TemplateDeleteResponse, TemplateResponse, TemplateUpdateRequest
from modules.m1.templates import CATEGORY_TESTTYPE_MAP, TemplateService


@pytest.fixture
def mock_session():
    """AsyncSession mock."""
    return AsyncMock()


@pytest.fixture
def sample_template():
    """테스트용 Template ORM 인스턴스 (실제 객체)."""
    now = datetime.now(timezone.utc)
    template = Template(
        id=uuid4(),
        name="역량진단 - 기능 검증",
        agent_type="역량진단",
        category="testing",
        prompt_template="역량진단 기능 검증 프롬프트",
        parameters={
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "language": "ko",
        },
        is_default=True,
    )
    template.created_at = now
    template.updated_at = now
    return template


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
            prompt_template="역량진단 보안 프롬프트",
            parameters={"default_qa_count": 20},
            is_default=True,
        ),
    ]
    for t in templates:
        t.created_at = now
        t.updated_at = now
    return templates


class TestListTemplates:
    """list_templates 메서드 검증."""

    @pytest.mark.asyncio
    async def test_returns_all_templates(self, mock_session, sample_templates) -> None:
        """agent_type=None: 전체 템플릿 반환."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = sample_templates
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.list_templates()

        assert len(result) == 3
        for item in result:
            assert isinstance(item, TemplateResponse)

    @pytest.mark.asyncio
    async def test_filter_by_agent_type(self, mock_session, sample_templates) -> None:
        """agent_type 지정: 해당 유형만 필터링."""
        filtered = [t for t in sample_templates if t.agent_type == "역량진단"]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = filtered
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.list_templates(agent_type="역량진단")

        assert len(result) == 2
        for item in result:
            assert item.agent_type == "역량진단"

    @pytest.mark.asyncio
    async def test_empty_result(self, mock_session) -> None:
        """빈 결과: 빈 리스트 반환."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.list_templates()

        assert result == []


class TestGetTemplate:
    """get_template 메서드 검증."""

    @pytest.mark.asyncio
    async def test_returns_template(self, mock_session, sample_template) -> None:
        """존재하는 template_id: TemplateResponse 반환."""
        mock_session.get.return_value = sample_template

        service = TemplateService(mock_session)
        result = await service.get_template(sample_template.id)

        assert isinstance(result, TemplateResponse)
        assert result.id == sample_template.id
        assert result.name == sample_template.name

    @pytest.mark.asyncio
    async def test_not_found_raises_error(self, mock_session) -> None:
        """존재하지 않는 template_id: DataGenerationError 발생."""
        mock_session.get.return_value = None

        service = TemplateService(mock_session)
        nonexistent_id = uuid4()

        with pytest.raises(DataGenerationError) as exc_info:
            await service.get_template(nonexistent_id)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"
        assert "template_id" in exc_info.value.details
        assert exc_info.value.details["template_id"] == str(nonexistent_id)

    @pytest.mark.asyncio
    async def test_error_is_arf_base_error(self, mock_session) -> None:
        """DataGenerationError는 ARFBaseError 하위 예외이다."""
        mock_session.get.return_value = None

        service = TemplateService(mock_session)

        with pytest.raises(ARFBaseError):
            await service.get_template(uuid4())


class TestGetTemplatesByCategory:
    """get_templates_by_category 메서드 검증."""

    @pytest.mark.asyncio
    async def test_returns_filtered(self, mock_session, sample_templates) -> None:
        """'testing' 카테고리: 해당 카테고리 템플릿만 반환."""
        testing_templates = [t for t in sample_templates if t.category == "testing"]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = testing_templates
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.get_templates_by_category("testing")

        assert len(result) == 2
        for item in result:
            assert item.category == "testing"

    @pytest.mark.asyncio
    async def test_invalid_category_returns_empty(self, mock_session) -> None:
        """유효하지 않은 카테고리: 빈 리스트 반환 (에러 아님)."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.get_templates_by_category("invalid_category")

        assert result == []


class TestCategoryTestTypeMapping:
    """category ↔ TestType 매핑 검증."""

    def test_testing_maps_to_testing(self) -> None:
        """category 'testing' → TestType.TESTING."""
        assert TestType("testing") == TestType.TESTING
        assert "testing" in CATEGORY_TESTTYPE_MAP
        assert CATEGORY_TESTTYPE_MAP["testing"] is TestType.TESTING

    def test_training_maps_to_training(self) -> None:
        """category 'training' → TestType.TRAINING."""
        assert TestType("training") == TestType.TRAINING
        assert "training" in CATEGORY_TESTTYPE_MAP
        assert CATEGORY_TESTTYPE_MAP["training"] is TestType.TRAINING

    def test_security_maps_to_security(self) -> None:
        """category 'security' → TestType.SECURITY."""
        assert TestType("security") == TestType.SECURITY
        assert "security" in CATEGORY_TESTTYPE_MAP
        assert CATEGORY_TESTTYPE_MAP["security"] is TestType.SECURITY

    def test_all_categories_have_testtype(self) -> None:
        """모든 카테고리가 TestType에 대응한다."""
        for cat, test_type in CATEGORY_TESTTYPE_MAP.items():
            assert isinstance(test_type, TestType)
            assert test_type.value == cat

    def test_testtype_values_match_categories(self) -> None:
        """TestType values와 카테고리 값이 일치한다."""
        expected = {"testing", "training", "security"}
        testtype_values = {t.value for t in TestType}
        assert expected == testtype_values

    def test_map_values_are_testtype_enum(self) -> None:
        """CATEGORY_TESTTYPE_MAP의 값이 모두 TestType enum 인스턴스이다."""
        for value in CATEGORY_TESTTYPE_MAP.values():
            assert isinstance(value, TestType)


class TestDBExceptionConversion:
    """DB 예외 → DataGenerationError 변환 검증."""

    @pytest.mark.asyncio
    async def test_list_templates_db_error_raises_domain_error(self, mock_session) -> None:
        """list_templates: SQLAlchemyError → DataGenerationError 변환."""
        mock_session.execute.side_effect = OperationalError("connection refused", {}, None)

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.list_templates()

        assert exc_info.value.error_code == "TEMPLATE_LIST_FAILED"
        assert "original_error" in exc_info.value.details

    @pytest.mark.asyncio
    async def test_get_template_db_error_raises_domain_error(self, mock_session) -> None:
        """get_template: SQLAlchemyError → DataGenerationError 변환."""
        mock_session.get.side_effect = OperationalError("connection refused", {}, None)

        service = TemplateService(mock_session)
        template_id = uuid4()

        with pytest.raises(DataGenerationError) as exc_info:
            await service.get_template(template_id)

        assert exc_info.value.error_code == "TEMPLATE_GET_FAILED"
        assert "original_error" in exc_info.value.details
        assert exc_info.value.details["template_id"] == str(template_id)

    @pytest.mark.asyncio
    async def test_get_templates_by_category_db_error_raises_domain_error(self, mock_session) -> None:
        """get_templates_by_category: SQLAlchemyError → DataGenerationError 변환."""
        mock_session.execute.side_effect = OperationalError("connection refused", {}, None)

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.get_templates_by_category("testing")

        assert exc_info.value.error_code == "TEMPLATE_CATEGORY_LIST_FAILED"
        assert "original_error" in exc_info.value.details
        assert exc_info.value.details["category"] == "testing"

    @pytest.mark.asyncio
    async def test_db_error_is_arf_base_error(self, mock_session) -> None:
        """DB 에러 변환 결과도 ARFBaseError 하위 예외이다."""
        mock_session.execute.side_effect = OperationalError("connection refused", {}, None)

        service = TemplateService(mock_session)

        with pytest.raises(ARFBaseError):
            await service.list_templates()

    @pytest.mark.asyncio
    async def test_db_error_preserves_cause(self, mock_session) -> None:
        """DB 에러 변환 시 원본 예외가 __cause__에 보존된다."""
        original_error = OperationalError("connection refused", {}, None)
        mock_session.execute.side_effect = original_error

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.list_templates()

        assert exc_info.value.__cause__ is original_error


# =============================================================================
# CRUD 서비스 단위 테스트 (Story 2.8)
# =============================================================================


@pytest.fixture
def sample_custom_template():
    """커스텀 Template ORM 인스턴스 (is_default=False)."""
    now = datetime.now(timezone.utc)
    template = Template(
        id=uuid4(),
        name="나의 커스텀 템플릿",
        agent_type="커스텀Agent",
        category="testing",
        prompt_template="커스텀 프롬프트 내용입니다.",
        parameters={"custom_param": "value"},
        is_default=False,
    )
    template.created_at = now
    template.updated_at = now
    return template


@pytest.fixture
def sample_default_template():
    """기본 Template ORM 인스턴스 (is_default=True)."""
    now = datetime.now(timezone.utc)
    template = Template(
        id=uuid4(),
        name="기본 역량진단 템플릿",
        agent_type="역량진단",
        category="testing",
        prompt_template="기본 프롬프트 내용입니다.",
        parameters={"default_qa_count": 50},
        is_default=True,
    )
    template.created_at = now
    template.updated_at = now
    return template


class TestCreateTemplate:
    """create_template 메서드 검증."""

    @pytest.mark.asyncio
    async def test_creates_with_is_default_false(self, mock_session) -> None:
        """create_template은 항상 is_default=False로 생성한다."""
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        request = TemplateCreateRequest(
            name="새 커스텀 템플릿",
            agent_type="커스텀Agent",
            category="testing",
            prompt_template="프롬프트 내용",
            parameters={"p": "v"},
        )

        service = TemplateService(mock_session)
        result = await service.create_template(request)

        assert isinstance(result, TemplateResponse)
        assert result.is_default is False
        assert result.name == "새 커스텀 템플릿"

    @pytest.mark.asyncio
    async def test_creates_with_id_and_timestamps(self, mock_session) -> None:
        """생성된 템플릿에 id, created_at, updated_at이 설정된다."""
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        request = TemplateCreateRequest(
            name="테스트",
            agent_type="테스트",
            category="training",
            prompt_template="내용",
        )

        service = TemplateService(mock_session)
        result = await service.create_template(request)

        assert result.id is not None
        assert result.created_at is not None
        assert result.updated_at is not None

    @pytest.mark.asyncio
    async def test_db_error_raises_data_generation_error(self, mock_session) -> None:
        """DB commit 실패 시 DataGenerationError가 발생한다."""
        mock_session.commit = AsyncMock(
            side_effect=OperationalError("connection refused", {}, None)
        )

        request = TemplateCreateRequest(
            name="테스트",
            agent_type="테스트",
            category="testing",
            prompt_template="내용",
        )

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.create_template(request)

        assert exc_info.value.error_code == "TEMPLATE_CREATE_FAILED"

    @pytest.mark.asyncio
    async def test_parameters_none_is_allowed(self, mock_session) -> None:
        """parameters=None으로도 생성 가능하다."""
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        request = TemplateCreateRequest(
            name="테스트",
            agent_type="테스트",
            category="security",
            prompt_template="내용",
            parameters=None,
        )

        service = TemplateService(mock_session)
        result = await service.create_template(request)

        assert result.parameters is None


class TestUpdateTemplate:
    """update_template 메서드 검증."""

    @pytest.mark.asyncio
    async def test_updates_partial_fields(self, mock_session, sample_custom_template) -> None:
        """None이 아닌 필드만 업데이트한다."""
        mock_session.get = AsyncMock(return_value=sample_custom_template)
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        request = TemplateUpdateRequest(name="수정된 이름")

        service = TemplateService(mock_session)
        result = await service.update_template(sample_custom_template.id, request)

        assert result.name == "수정된 이름"
        # 다른 필드는 원래 값 유지
        assert result.agent_type == sample_custom_template.agent_type

    @pytest.mark.asyncio
    async def test_default_template_immutable(self, mock_session, sample_default_template) -> None:
        """기본 템플릿(is_default=True)은 수정할 수 없다."""
        mock_session.get = AsyncMock(return_value=sample_default_template)

        request = TemplateUpdateRequest(name="수정 시도")

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(sample_default_template.id, request)

        assert exc_info.value.error_code == "DEFAULT_TEMPLATE_IMMUTABLE"

    @pytest.mark.asyncio
    async def test_not_found_raises_error(self, mock_session) -> None:
        """존재하지 않는 template_id는 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=None)

        request = TemplateUpdateRequest(name="수정")
        nonexistent_id = uuid4()

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(nonexistent_id, request)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_db_error_on_commit(self, mock_session, sample_custom_template) -> None:
        """commit 실패 시 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=sample_custom_template)
        mock_session.commit = AsyncMock(
            side_effect=OperationalError("connection refused", {}, None)
        )

        request = TemplateUpdateRequest(name="수정")

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(sample_custom_template.id, request)

        assert exc_info.value.error_code == "TEMPLATE_UPDATE_FAILED"


class TestDeleteTemplate:
    """delete_template 메서드 검증."""

    @pytest.mark.asyncio
    async def test_deletes_custom_template(self, mock_session, sample_custom_template) -> None:
        """커스텀 템플릿을 삭제할 수 있다."""
        mock_session.get = AsyncMock(return_value=sample_custom_template)
        mock_session.delete = AsyncMock()
        mock_session.commit = AsyncMock()

        service = TemplateService(mock_session)
        result = await service.delete_template(sample_custom_template.id)

        assert isinstance(result, TemplateDeleteResponse)
        assert result.deleted_id == sample_custom_template.id
        mock_session.delete.assert_called_once_with(sample_custom_template)

    @pytest.mark.asyncio
    async def test_default_template_immutable(self, mock_session, sample_default_template) -> None:
        """기본 템플릿(is_default=True)은 삭제할 수 없다."""
        mock_session.get = AsyncMock(return_value=sample_default_template)

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.delete_template(sample_default_template.id)

        assert exc_info.value.error_code == "DEFAULT_TEMPLATE_IMMUTABLE"

    @pytest.mark.asyncio
    async def test_not_found_raises_error(self, mock_session) -> None:
        """존재하지 않는 template_id는 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=None)

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.delete_template(uuid4())

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_db_error_on_commit(self, mock_session, sample_custom_template) -> None:
        """commit 실패 시 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=sample_custom_template)
        mock_session.delete = AsyncMock()
        mock_session.commit = AsyncMock(
            side_effect=OperationalError("connection refused", {}, None)
        )

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.delete_template(sample_custom_template.id)

        assert exc_info.value.error_code == "TEMPLATE_DELETE_FAILED"


class TestListTemplatesWithIsDefaultFilter:
    """list_templates is_default 필터 검증."""

    @pytest.mark.asyncio
    async def test_filter_is_default_true(self, mock_session, sample_templates) -> None:
        """is_default=True: 기본 템플릿만 반환."""
        defaults = [t for t in sample_templates if t.is_default]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = defaults
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.list_templates(is_default=True)

        assert len(result) == len(defaults)

    @pytest.mark.asyncio
    async def test_filter_is_default_false(self, mock_session) -> None:
        """is_default=False: 커스텀 템플릿만 반환."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        service = TemplateService(mock_session)
        result = await service.list_templates(is_default=False)

        assert result == []
