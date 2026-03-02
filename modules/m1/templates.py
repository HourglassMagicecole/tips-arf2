"""TemplateService — 템플릿 관리 비즈니스 로직.

Agent 유형별 기본 템플릿 조회를 제공한다.
category 필드 값은 TestType Enum과 1:1 대응한다:
  "testing" ↔ TestType.TESTING
  "training" ↔ TestType.TRAINING
  "security" ↔ TestType.SECURITY
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import DataGenerationError
from core.models.template import Template
from core.schemas.test_case import TestType
from modules.m1.schemas import TemplateCreateRequest, TemplateDeleteResponse, TemplateResponse, TemplateUpdateRequest

logger = structlog.get_logger(__name__)

# category ↔ TestType 매핑 상수 (검증 및 참조용)
CATEGORY_TESTTYPE_MAP: dict[str, TestType] = {
    "testing": TestType.TESTING,
    "training": TestType.TRAINING,
    "security": TestType.SECURITY,
}


class TemplateService:
    """템플릿 관리 서비스.

    AsyncSession을 생성자에서 직접 주입받는다.
    API 핸들러에서 요청별로 TemplateService(session)을 생성한다.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._logger = logger.bind(service="TemplateService")

    async def list_templates(
        self,
        agent_type: str | None = None,
        is_default: bool | None = None,
    ) -> list[TemplateResponse]:
        """전체 또는 agent_type/is_default별 필터링된 템플릿 목록을 반환한다.

        Args:
            agent_type: Agent 유형 필터. None이면 전체 반환.
            is_default: 기본/커스텀 필터. None이면 전체 반환, True이면 기본만, False이면 커스텀만.

        Returns:
            TemplateResponse 리스트.

        Raises:
            DataGenerationError: DB 조회 실패 시.
        """
        stmt = select(Template)
        if agent_type is not None:
            stmt = stmt.where(Template.agent_type == agent_type)
        if is_default is not None:
            stmt = stmt.where(Template.is_default == is_default)

        try:
            result = await self._session.execute(stmt)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 목록 조회 실패: {e}",
                error_code="TEMPLATE_LIST_FAILED",
                details={"original_error": str(e), "agent_type": agent_type},
            ) from e

        templates = result.scalars().all()

        response = [TemplateResponse.model_validate(t) for t in templates]

        self._logger.info(
            "templates_listed",
            agent_type=agent_type,
            is_default=is_default,
            count=len(response),
        )
        return response

    async def get_template(self, template_id: UUID) -> TemplateResponse:
        """특정 템플릿을 조회한다.

        Args:
            template_id: 조회할 템플릿 ID.

        Returns:
            TemplateResponse.

        Raises:
            DataGenerationError: 존재하지 않는 template_id 또는 DB 조회 실패.
        """
        try:
            template = await self._session.get(Template, template_id)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 조회 실패: {e}",
                error_code="TEMPLATE_GET_FAILED",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

        if template is None:
            raise DataGenerationError(
                message=f"템플릿을 찾을 수 없습니다: {template_id}",
                error_code="TEMPLATE_NOT_FOUND",
                details={"template_id": str(template_id)},
            )

        response = TemplateResponse.model_validate(template)

        self._logger.info(
            "template_retrieved",
            template_id=str(template_id),
        )
        return response

    async def create_template(self, request: TemplateCreateRequest) -> TemplateResponse:
        """커스텀 템플릿을 생성한다.

        is_default=False를 강제 설정한다.

        Args:
            request: 생성 요청 (name, agent_type, category, prompt_template, parameters).

        Returns:
            TemplateResponse.

        Raises:
            DataGenerationError: DB 저장 실패 시.
        """
        now = datetime.now(timezone.utc)
        template = Template(
            id=uuid4(),
            name=request.name,
            agent_type=request.agent_type,
            category=request.category,
            prompt_template=request.prompt_template,
            parameters=request.parameters,
            is_default=False,
            created_at=now,
            updated_at=now,
        )

        self._session.add(template)
        try:
            await self._session.commit()
            await self._session.refresh(template)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 생성 실패: {e}",
                error_code="TEMPLATE_CREATE_FAILED",
                details={"original_error": str(e), "name": request.name},
            ) from e

        response = TemplateResponse.model_validate(template)
        self._logger.info(
            "template_created",
            template_id=str(response.id),
            name=request.name,
        )
        return response

    async def update_template(self, template_id: UUID, request: TemplateUpdateRequest) -> TemplateResponse:
        """커스텀 템플릿을 수정한다.

        기본 템플릿(is_default=True)은 수정할 수 없다.
        None이 아닌 필드만 업데이트된다.

        Args:
            template_id: 수정할 템플릿 ID.
            request: 수정 요청 (name, agent_type, category, prompt_template, parameters 중 1개 이상).

        Returns:
            TemplateResponse.

        Raises:
            DataGenerationError: 미존재, 기본 템플릿 수정 시도, DB 오류.
        """
        try:
            template = await self._session.get(Template, template_id)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 조회 실패: {e}",
                error_code="TEMPLATE_GET_FAILED",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

        if template is None:
            raise DataGenerationError(
                message=f"템플릿을 찾을 수 없습니다: {template_id}",
                error_code="TEMPLATE_NOT_FOUND",
                details={"template_id": str(template_id)},
            )

        if template.is_default:
            raise DataGenerationError(
                message="기본 템플릿은 수정할 수 없습니다",
                error_code="DEFAULT_TEMPLATE_IMMUTABLE",
                details={"template_id": str(template_id)},
            )

        # None이 아닌 필드만 업데이트
        if request.name is not None:
            template.name = request.name
        if request.agent_type is not None:
            template.agent_type = request.agent_type
        if request.category is not None:
            template.category = request.category
        if request.prompt_template is not None:
            template.prompt_template = request.prompt_template
        if request.parameters is not None:
            template.parameters = request.parameters

        template.updated_at = datetime.now(timezone.utc)

        try:
            await self._session.commit()
            await self._session.refresh(template)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 수정 실패: {e}",
                error_code="TEMPLATE_UPDATE_FAILED",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

        response = TemplateResponse.model_validate(template)
        self._logger.info(
            "template_updated",
            template_id=str(template_id),
        )
        return response

    async def delete_template(self, template_id: UUID) -> TemplateDeleteResponse:
        """커스텀 템플릿을 삭제한다.

        기본 템플릿(is_default=True)은 삭제할 수 없다.

        Args:
            template_id: 삭제할 템플릿 ID.

        Returns:
            TemplateDeleteResponse.

        Raises:
            DataGenerationError: 미존재, 기본 템플릿 삭제 시도, DB 오류.
        """
        try:
            template = await self._session.get(Template, template_id)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 조회 실패: {e}",
                error_code="TEMPLATE_GET_FAILED",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

        if template is None:
            raise DataGenerationError(
                message=f"템플릿을 찾을 수 없습니다: {template_id}",
                error_code="TEMPLATE_NOT_FOUND",
                details={"template_id": str(template_id)},
            )

        if template.is_default:
            raise DataGenerationError(
                message="기본 템플릿은 삭제할 수 없습니다",
                error_code="DEFAULT_TEMPLATE_IMMUTABLE",
                details={"template_id": str(template_id)},
            )

        try:
            await self._session.delete(template)
            await self._session.commit()
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 삭제 실패: {e}",
                error_code="TEMPLATE_DELETE_FAILED",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

        self._logger.info(
            "template_deleted",
            template_id=str(template_id),
        )
        return TemplateDeleteResponse(
            message=f"템플릿이 삭제되었습니다: {template_id}",
            deleted_id=template_id,
        )

    async def get_templates_by_category(self, category: str) -> list[TemplateResponse]:
        """카테고리별 템플릿 목록을 반환한다.

        유효하지 않은 카테고리도 빈 리스트로 정상 반환한다 (에러 아님).

        Args:
            category: 카테고리 필터 ("testing", "training", "security").

        Returns:
            TemplateResponse 리스트.

        Raises:
            DataGenerationError: DB 조회 실패 시.
        """
        stmt = select(Template).where(Template.category == category)

        try:
            result = await self._session.execute(stmt)
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"카테고리별 템플릿 조회 실패: {e}",
                error_code="TEMPLATE_CATEGORY_LIST_FAILED",
                details={"original_error": str(e), "category": category},
            ) from e

        templates = result.scalars().all()

        response = [TemplateResponse.model_validate(t) for t in templates]

        self._logger.info(
            "templates_by_category_listed",
            category=category,
            count=len(response),
        )
        return response
