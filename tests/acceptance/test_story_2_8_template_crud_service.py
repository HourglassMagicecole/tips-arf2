"""Story 2.8 인수 테스트 (파일 1/4) — AC-1, AC-2, AC-3: TemplateService CRUD.

AC-1: 커스텀 템플릿 생성 (Create) — TemplateService.create_template()
AC-2: 커스텀 템플릿 수정 (Update) — TemplateService.update_template()
AC-3: 커스텀 템플릿 삭제 (Delete) — TemplateService.delete_template()

Mock usage: AsyncSession (외부 PostgreSQL DB) mock 허용.
Internal modules: Template ORM, TemplateResponse, DataGenerationError 실제 객체 사용.

모든 테스트는 RED phase — Story 2.8 구현 전까지 실패한다.
"""

import inspect
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from core.exceptions import DataGenerationError
from core.models.template import Template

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
def sample_custom_template():
    """테스트용 커스텀 Template ORM 인스턴스 (is_default=False)."""
    template = Template(
        id=uuid4(),
        name="나의 커스텀 템플릿",
        agent_type="커스텀Agent",
        category="testing",
        prompt_template="커스텀 프롬프트 내용입니다.",
        parameters={"custom_param": "value"},
        is_default=False,
    )
    template.created_at = datetime.now(timezone.utc)
    template.updated_at = datetime.now(timezone.utc)
    return template


@pytest.fixture
def sample_default_template():
    """테스트용 기본 Template ORM 인스턴스 (is_default=True)."""
    template = Template(
        id=uuid4(),
        name="기본 역량진단 템플릿",
        agent_type="역량진단",
        category="testing",
        prompt_template="기본 프롬프트 내용입니다.",
        parameters={"default_qa_count": 50},
        is_default=True,
    )
    template.created_at = datetime.now(timezone.utc)
    template.updated_at = datetime.now(timezone.utc)
    return template


# ==============================================================================
# AC-1: 커스텀 템플릿 생성 (Create)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1CreateTemplateService:
    """AC-1: TemplateService.create_template() 메서드 검증."""

    def test_create_template_method_exists(self) -> None:
        """AC-1: TemplateService에 create_template 메서드가 존재한다."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "create_template"), (
            "TemplateService must have create_template method"
        )

    def test_create_template_is_async(self) -> None:
        """AC-1: create_template 메서드가 async이다."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.create_template), (
            "create_template must be an async method"
        )

    def test_create_template_accepts_request(self) -> None:
        """AC-1: create_template이 TemplateCreateRequest를 받는다."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.create_template)
        params = list(sig.parameters.keys())
        assert "request" in params, (
            "create_template must accept 'request' parameter"
        )

    @pytest.mark.asyncio
    async def test_create_template_returns_template_response(
        self, mock_db_session, sample_custom_template
    ) -> None:
        """AC-1: 정상 생성 시 TemplateResponse가 반환된다.

        Given 유효한 TemplateCreateRequest가 주어졌을 때
        When create_template을 호출하면
        Then TemplateResponse가 반환된다.
        """
        from modules.m1.schemas import TemplateCreateRequest
        from modules.m1.templates import TemplateService

        request = TemplateCreateRequest(
            name="새 커스텀 템플릿",
            agent_type="커스텀Agent",
            category="testing",
            prompt_template="테스트 프롬프트입니다.",
            parameters={"param1": "value1"},
        )

        # DB add + commit 성공 mock
        mock_db_session.commit = AsyncMock()
        mock_db_session.refresh = AsyncMock()

        service = TemplateService(mock_db_session)
        result = await service.create_template(request)

        from modules.m1.schemas import TemplateResponse

        assert isinstance(result, TemplateResponse)

    @pytest.mark.asyncio
    async def test_create_template_sets_is_default_false(
        self, mock_db_session
    ) -> None:
        """AC-1: 생성된 템플릿의 is_default는 항상 False이다.

        Given TemplateCreateRequest가 주어졌을 때
        When create_template을 호출하면
        Then is_default=False로 저장된다.
        """
        from modules.m1.schemas import TemplateCreateRequest
        from modules.m1.templates import TemplateService

        request = TemplateCreateRequest(
            name="테스트 템플릿",
            agent_type="커스텀Agent",
            category="training",
            prompt_template="프롬프트 내용",
        )

        mock_db_session.commit = AsyncMock()
        mock_db_session.refresh = AsyncMock()

        service = TemplateService(mock_db_session)
        result = await service.create_template(request)

        assert result.is_default is False

    @pytest.mark.asyncio
    async def test_create_template_has_id_and_created_at(
        self, mock_db_session
    ) -> None:
        """AC-1: 생성된 TemplateResponse에 id, created_at이 포함된다."""
        from modules.m1.schemas import TemplateCreateRequest
        from modules.m1.templates import TemplateService

        request = TemplateCreateRequest(
            name="ID 확인 템플릿",
            agent_type="테스트Agent",
            category="security",
            prompt_template="보안 프롬프트",
        )

        mock_db_session.commit = AsyncMock()
        mock_db_session.refresh = AsyncMock()

        service = TemplateService(mock_db_session)
        result = await service.create_template(request)

        assert result.id is not None
        assert result.created_at is not None

    @pytest.mark.asyncio
    async def test_create_template_db_error_raises_data_generation_error(
        self, mock_db_session
    ) -> None:
        """AC-1: DB 에러 시 DataGenerationError가 발생한다."""
        from sqlalchemy.exc import SQLAlchemyError

        from modules.m1.schemas import TemplateCreateRequest
        from modules.m1.templates import TemplateService

        request = TemplateCreateRequest(
            name="DB 에러 템플릿",
            agent_type="Agent",
            category="testing",
            prompt_template="프롬프트",
        )

        mock_db_session.commit = AsyncMock(
            side_effect=SQLAlchemyError("DB commit failed")
        )

        service = TemplateService(mock_db_session)
        with pytest.raises(DataGenerationError):
            await service.create_template(request)


# ==============================================================================
# AC-2: 커스텀 템플릿 수정 (Update)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2UpdateTemplateService:
    """AC-2: TemplateService.update_template() 메서드 검증."""

    def test_update_template_method_exists(self) -> None:
        """AC-2: TemplateService에 update_template 메서드가 존재한다."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "update_template"), (
            "TemplateService must have update_template method"
        )

    def test_update_template_is_async(self) -> None:
        """AC-2: update_template 메서드가 async이다."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.update_template), (
            "update_template must be an async method"
        )

    def test_update_template_accepts_template_id_and_request(self) -> None:
        """AC-2: update_template이 template_id와 request를 받는다."""
        from modules.m1.templates import TemplateService

        sig = inspect.signature(TemplateService.update_template)
        params = list(sig.parameters.keys())
        assert "template_id" in params, (
            "update_template must accept 'template_id' parameter"
        )
        assert "request" in params, (
            "update_template must accept 'request' parameter"
        )

    @pytest.mark.asyncio
    async def test_update_custom_template_returns_updated_response(
        self, mock_db_session, sample_custom_template
    ) -> None:
        """AC-2: 커스텀 템플릿 수정 시 수정된 TemplateResponse가 반환된다.

        Given 커스텀 템플릿(is_default=False)이 존재할 때
        When update_template을 호출하면
        Then 수정된 TemplateResponse가 반환된다.
        """
        from modules.m1.schemas import TemplateUpdateRequest
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=sample_custom_template)
        mock_db_session.commit = AsyncMock()
        mock_db_session.refresh = AsyncMock()

        request = TemplateUpdateRequest(name="수정된 이름")

        service = TemplateService(mock_db_session)
        result = await service.update_template(
            sample_custom_template.id, request
        )

        from modules.m1.schemas import TemplateResponse

        assert isinstance(result, TemplateResponse)
        assert result.name == "수정된 이름"

    @pytest.mark.asyncio
    async def test_update_default_template_raises_immutable_error(
        self, mock_db_session, sample_default_template
    ) -> None:
        """AC-2: 기본 템플릿(is_default=True) 수정 시 에러가 발생한다.

        Given 기본 템플릿(is_default=True)이 존재할 때
        When update_template을 호출하면
        Then DataGenerationError(DEFAULT_TEMPLATE_IMMUTABLE)가 발생한다.
        """
        from modules.m1.schemas import TemplateUpdateRequest
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=sample_default_template)

        request = TemplateUpdateRequest(name="수정 시도")

        service = TemplateService(mock_db_session)
        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(
                sample_default_template.id, request
            )

        assert exc_info.value.error_code == "DEFAULT_TEMPLATE_IMMUTABLE"

    @pytest.mark.asyncio
    async def test_update_nonexistent_template_raises_not_found(
        self, mock_db_session
    ) -> None:
        """AC-2: 존재하지 않는 template_id로 수정 시 에러가 발생한다.

        Given 존재하지 않는 template_id일 때
        When update_template을 호출하면
        Then DataGenerationError(TEMPLATE_NOT_FOUND)가 발생한다.
        """
        from modules.m1.schemas import TemplateUpdateRequest
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=None)

        request = TemplateUpdateRequest(name="없는 템플릿 수정")
        fake_id = uuid4()

        service = TemplateService(mock_db_session)
        with pytest.raises(DataGenerationError) as exc_info:
            await service.update_template(fake_id, request)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_update_template_partial_fields(
        self, mock_db_session, sample_custom_template
    ) -> None:
        """AC-2: None이 아닌 필드만 업데이트된다 (부분 수정).

        Given 커스텀 템플릿이 존재하고 name만 전달할 때
        When update_template을 호출하면
        Then name만 변경되고 나머지 필드는 유지된다.
        """
        from modules.m1.schemas import TemplateUpdateRequest
        from modules.m1.templates import TemplateService

        original_category = sample_custom_template.category
        mock_db_session.get = AsyncMock(return_value=sample_custom_template)
        mock_db_session.commit = AsyncMock()
        mock_db_session.refresh = AsyncMock()

        request = TemplateUpdateRequest(name="부분 수정된 이름")

        service = TemplateService(mock_db_session)
        result = await service.update_template(
            sample_custom_template.id, request
        )

        assert result.name == "부분 수정된 이름"
        assert result.category == original_category


# ==============================================================================
# AC-3: 커스텀 템플릿 삭제 (Delete)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3DeleteTemplateService:
    """AC-3: TemplateService.delete_template() 메서드 검증."""

    def test_delete_template_method_exists(self) -> None:
        """AC-3: TemplateService에 delete_template 메서드가 존재한다."""
        from modules.m1.templates import TemplateService

        assert hasattr(TemplateService, "delete_template"), (
            "TemplateService must have delete_template method"
        )

    def test_delete_template_is_async(self) -> None:
        """AC-3: delete_template 메서드가 async이다."""
        from modules.m1.templates import TemplateService

        assert inspect.iscoroutinefunction(TemplateService.delete_template), (
            "delete_template must be an async method"
        )

    @pytest.mark.asyncio
    async def test_delete_custom_template_returns_delete_response(
        self, mock_db_session, sample_custom_template
    ) -> None:
        """AC-3: 커스텀 템플릿 삭제 시 TemplateDeleteResponse가 반환된다.

        Given 커스텀 템플릿(is_default=False)이 존재할 때
        When delete_template을 호출하면
        Then TemplateDeleteResponse가 반환된다.
        """
        from modules.m1.schemas import TemplateDeleteResponse
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=sample_custom_template)
        mock_db_session.delete = AsyncMock()
        mock_db_session.commit = AsyncMock()

        service = TemplateService(mock_db_session)
        result = await service.delete_template(sample_custom_template.id)

        assert isinstance(result, TemplateDeleteResponse)
        assert result.deleted_id == sample_custom_template.id

    @pytest.mark.asyncio
    async def test_delete_default_template_raises_immutable_error(
        self, mock_db_session, sample_default_template
    ) -> None:
        """AC-3: 기본 템플릿(is_default=True) 삭제 시 에러가 발생한다.

        Given 기본 템플릿(is_default=True)이 존재할 때
        When delete_template을 호출하면
        Then DataGenerationError(DEFAULT_TEMPLATE_IMMUTABLE)가 발생한다.
        """
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=sample_default_template)

        service = TemplateService(mock_db_session)
        with pytest.raises(DataGenerationError) as exc_info:
            await service.delete_template(sample_default_template.id)

        assert exc_info.value.error_code == "DEFAULT_TEMPLATE_IMMUTABLE"

    @pytest.mark.asyncio
    async def test_delete_nonexistent_template_raises_not_found(
        self, mock_db_session
    ) -> None:
        """AC-3: 존재하지 않는 template_id로 삭제 시 에러가 발생한다.

        Given 존재하지 않는 template_id일 때
        When delete_template을 호출하면
        Then DataGenerationError(TEMPLATE_NOT_FOUND)가 발생한다.
        """
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=None)
        fake_id = uuid4()

        service = TemplateService(mock_db_session)
        with pytest.raises(DataGenerationError) as exc_info:
            await service.delete_template(fake_id)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_delete_template_calls_session_delete(
        self, mock_db_session, sample_custom_template
    ) -> None:
        """AC-3: 삭제 시 session.delete()와 session.commit()이 호출된다."""
        from modules.m1.templates import TemplateService

        mock_db_session.get = AsyncMock(return_value=sample_custom_template)
        mock_db_session.delete = AsyncMock()
        mock_db_session.commit = AsyncMock()

        service = TemplateService(mock_db_session)
        await service.delete_template(sample_custom_template.id)

        mock_db_session.delete.assert_called_once()
        mock_db_session.commit.assert_called_once()
