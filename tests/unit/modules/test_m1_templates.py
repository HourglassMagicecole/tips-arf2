"""TemplateService 단위 테스트.

list_templates, get_template을 검증한다.

Mock 사용: AsyncSession (외부 PostgreSQL DB 접근 mock 허용).
내부 모듈 (Template, TemplateResponse, DataGenerationError) — 실제 객체 사용.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from core.exceptions import ARFBaseError, DataGenerationError
from core.models.template import Template
from modules.m1.schemas import TemplateCreateRequest, TemplateDeleteResponse, TemplateResponse, TemplateUpdateRequest
from modules.m1.templates import TemplateService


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
        agent_type="역량진단",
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

        assert len(result) == 2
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

        assert len(result) == 1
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
        assert result.agent_type == sample_template.agent_type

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
        agent_type="커스텀Agent",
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
        agent_type="역량진단",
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
            agent_type="커스텀Agent",
            parameters={"p": "v"},
        )

        service = TemplateService(mock_session)
        result = await service.create_template(request)

        assert isinstance(result, TemplateResponse)
        assert result.is_default is False
        assert result.agent_type == "커스텀Agent"

    @pytest.mark.asyncio
    async def test_creates_with_id_and_timestamps(self, mock_session) -> None:
        """생성된 템플릿에 id, created_at, updated_at이 설정된다."""
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        request = TemplateCreateRequest(
            agent_type="테스트",
        )

        service = TemplateService(mock_session)
        result = await service.create_template(request)

        assert result.id is not None
        assert result.created_at is not None
        assert result.updated_at is not None

    @pytest.mark.asyncio
    async def test_db_error_raises_data_generation_error(self, mock_session) -> None:
        """DB commit 실패 시 DataGenerationError가 발생한다."""
        mock_session.commit = AsyncMock(side_effect=OperationalError("connection refused", {}, None))

        request = TemplateCreateRequest(
            agent_type="테스트",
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
            agent_type="테스트",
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

        request = TemplateUpdateRequest(parameters={"updated": True})

        service = TemplateService(mock_session)
        result = await service.update_template(sample_custom_template.id, request)

        assert result.parameters == {"updated": True}
        # 다른 필드는 원래 값 유지
        assert result.agent_type == sample_custom_template.agent_type

    @pytest.mark.asyncio
    async def test_default_template_immutable(self, mock_session, sample_default_template) -> None:
        """기본 템플릿(is_default=True)은 수정할 수 없다."""
        mock_session.get = AsyncMock(return_value=sample_default_template)

        request = TemplateUpdateRequest(parameters={"test": True})

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(sample_default_template.id, request)

        assert exc_info.value.error_code == "DEFAULT_TEMPLATE_IMMUTABLE"

    @pytest.mark.asyncio
    async def test_not_found_raises_error(self, mock_session) -> None:
        """존재하지 않는 template_id는 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=None)

        request = TemplateUpdateRequest(parameters={"test": True})
        nonexistent_id = uuid4()

        service = TemplateService(mock_session)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(nonexistent_id, request)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_db_error_on_commit(self, mock_session, sample_custom_template) -> None:
        """commit 실패 시 DataGenerationError가 발생한다."""
        mock_session.get = AsyncMock(return_value=sample_custom_template)
        mock_session.commit = AsyncMock(side_effect=OperationalError("connection refused", {}, None))

        request = TemplateUpdateRequest(parameters={"test": True})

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
        mock_session.commit = AsyncMock(side_effect=OperationalError("connection refused", {}, None))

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
