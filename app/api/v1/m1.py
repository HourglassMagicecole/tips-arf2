"""M1 모듈 API 엔드포인트.

템플릿 목록 조회 및 단일 조회 API를 제공한다.
TemplateService는 요청별 AsyncSession에서 직접 생성한다.
"""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from core.schemas.response import APIResponse
from modules.m1.schemas import TemplateListResponse, TemplateResponse
from modules.m1.templates import TemplateService

router = APIRouter()


@router.get("/templates")
async def list_templates(
    agent_type: str | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateListResponse]:
    """템플릿 목록을 조회한다.

    Args:
        agent_type: Agent 유형 필터 (선택). 예: "역량진단", "상담", "학습멘토".
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateListResponse]: 템플릿 목록.
    """
    service = TemplateService(session)
    templates = await service.list_templates(agent_type=agent_type)
    return APIResponse(
        status="success",
        data=TemplateListResponse(templates=templates, total=len(templates)),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/templates/{template_id}")
async def get_template(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateResponse]:
    """특정 템플릿을 조회한다.

    Args:
        template_id: 템플릿 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateResponse]: 단일 템플릿.

    Raises:
        DataGenerationError: 존재하지 않는 template_id → 400 에러.
    """
    service = TemplateService(session)
    template = await service.get_template(template_id)
    return APIResponse(
        status="success",
        data=template,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
