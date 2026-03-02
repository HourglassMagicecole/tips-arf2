"""파이프라인 API 엔드포인트.

POST /api/v1/pipeline/trigger — 전체 파이프라인 실행 트리거
GET /api/v1/pipeline/status/{pipeline_run_id} — 파이프라인 상태 조회
GET /api/v1/pipeline/runs — 최근 파이프라인 실행 목록 조회

PipelineService를 요청별로 생성한다 (session DI 주입).
"""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_storage_adapter
from core.schemas.pipeline import (
    PipelineRetryRequest,
    PipelineRetryResponse,
    PipelineStatusResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)
from core.schemas.response import APIResponse
from modules.pipeline.service import PipelineService

router = APIRouter()


@router.post("/trigger")
async def trigger_pipeline(
    request: PipelineTriggerRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PipelineTriggerResponse]:
    """전체 파이프라인 실행을 트리거한다.

    Args:
        request: 파이프라인 트리거 요청 (experiment_id 필수, 설정 optional).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[PipelineTriggerResponse]: 실행 ID와 상태.
    """
    service = PipelineService(session=session)
    result = await service.trigger_pipeline(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/status/{pipeline_run_id}")
async def get_pipeline_status(
    pipeline_run_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PipelineStatusResponse]:
    """파이프라인 실행 상태를 조회한다.

    Args:
        pipeline_run_id: 파이프라인 실행 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[PipelineStatusResponse]: 파이프라인 상태.
    """
    service = PipelineService(session=session)
    result = await service.get_pipeline_status(pipeline_run_id)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/runs")
async def list_pipeline_runs(
    limit: int = 20,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[PipelineStatusResponse]]:
    """최근 파이프라인 실행 목록을 조회한다.

    Args:
        limit: 최대 조회 수 (기본 20).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[list[PipelineStatusResponse]]: 최신순 정렬된 실행 목록.
    """
    service = PipelineService(session=session)
    runs = await service.list_pipeline_runs(limit=limit)
    return APIResponse(
        status="success",
        data=runs,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/{pipeline_run_id}/retry")
async def retry_pipeline(
    pipeline_run_id: UUID,
    request: PipelineRetryRequest | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PipelineRetryResponse]:
    """실패한 파이프라인을 재실행한다.

    Args:
        pipeline_run_id: 원본 파이프라인 실행 UUID.
        request: 재실행 요청 (config_override 포함 가능). Body가 없으면 None.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[PipelineRetryResponse]: 새 실행 ID와 재시작 정보.
    """
    service = PipelineService(session=session, storage_adapter=get_storage_adapter())
    result = await service.retry_pipeline(pipeline_run_id, request=request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
