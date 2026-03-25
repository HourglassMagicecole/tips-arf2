"""성능 평가 상태 저장/조회 API.

실험별 + 모듈별 성능 평가 진행 상태를 저장하고 조회한다.
프론트엔드의 Zustand store 상태를 그대로 JSON으로 저장/복원한다.
"""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from core.models.perf_evaluation_state import PerfEvaluationState
from core.schemas.response import APIResponse

router = APIRouter()


class PerfEvalStateRequest(BaseModel):
    """성능 평가 상태 저장 요청."""

    experiment_id: UUID
    module: str  # M1, M2, M3
    state_json: dict


class PerfEvalStateResponse(BaseModel):
    """성능 평가 상태 응답."""

    experiment_id: UUID
    module: str
    state_json: dict
    updated_at: datetime


@router.get("/perf-eval/state/{experiment_id}/{module}")
async def get_perf_eval_state(
    experiment_id: UUID,
    module: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PerfEvalStateResponse | None]:
    """실험별 + 모듈별 성능 평가 상태를 조회한다."""
    stmt = select(PerfEvaluationState).where(
        PerfEvaluationState.experiment_id == experiment_id,
        PerfEvaluationState.module == module,
    )
    result = await session.execute(stmt)
    record = result.scalar_one_or_none()

    if not record:
        return APIResponse(
            status="success",
            data=None,
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )

    return APIResponse(
        status="success",
        data=PerfEvalStateResponse(
            experiment_id=record.experiment_id,
            module=record.module,
            state_json=record.state_json,
            updated_at=record.updated_at,
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("/perf-eval/state")
async def save_perf_eval_state(
    request: PerfEvalStateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PerfEvalStateResponse]:
    """성능 평가 상태를 저장(upsert)한다."""
    stmt = select(PerfEvaluationState).where(
        PerfEvaluationState.experiment_id == request.experiment_id,
        PerfEvaluationState.module == request.module,
    )
    result = await session.execute(stmt)
    record = result.scalar_one_or_none()

    if record:
        record.state_json = request.state_json
    else:
        record = PerfEvaluationState(
            experiment_id=request.experiment_id,
            module=request.module,
            state_json=request.state_json,
        )
        session.add(record)

    await session.commit()
    await session.refresh(record)

    return APIResponse(
        status="success",
        data=PerfEvalStateResponse(
            experiment_id=record.experiment_id,
            module=record.module,
            state_json=record.state_json,
            updated_at=record.updated_at,
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.delete("/perf-eval/state/{experiment_id}/{module}")
async def delete_perf_eval_state(
    experiment_id: UUID,
    module: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[None]:
    """성능 평가 상태를 삭제한다."""
    stmt = select(PerfEvaluationState).where(
        PerfEvaluationState.experiment_id == experiment_id,
        PerfEvaluationState.module == module,
    )
    result = await session.execute(stmt)
    record = result.scalar_one_or_none()

    if record:
        await session.delete(record)
        await session.commit()

    return APIResponse(
        status="success",
        data=None,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
