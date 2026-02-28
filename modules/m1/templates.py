"""TemplateService — 템플릿 관리 비즈니스 로직.

Agent 유형별 기본 템플릿 조회를 제공한다.
category 필드 값은 TestType Enum과 1:1 대응한다:
  "testing" ↔ TestType.TESTING
  "training" ↔ TestType.TRAINING
  "security" ↔ TestType.SECURITY
"""

from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import DataGenerationError
from core.models.template import Template
from core.schemas.test_case import TestType
from modules.m1.schemas import TemplateResponse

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

    async def list_templates(self, agent_type: str | None = None) -> list[TemplateResponse]:
        """전체 또는 agent_type별 필터링된 템플릿 목록을 반환한다.

        Args:
            agent_type: Agent 유형 필터. None이면 전체 반환.

        Returns:
            TemplateResponse 리스트.

        Raises:
            DataGenerationError: DB 조회 실패 시.
        """
        stmt = select(Template)
        if agent_type is not None:
            stmt = stmt.where(Template.agent_type == agent_type)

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
