"""간이 실험 관리 API 엔드포인트.

Story 2.7 Task 1.5: GET/POST /api/v1/experiments.
기존 Experiment ORM 모델(Story 1.5)을 활용한 최소 CRUD API.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from core.models.experiment import Experiment
from core.schemas.experiment import (
    ExperimentCreateRequest,
    ExperimentListResponse,
    ExperimentResponse,
)
from core.schemas.response import APIResponse

router = APIRouter()


@router.get("")
async def list_experiments(
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ExperimentListResponse]:
    """실험 목록을 조회한다.

    Args:
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[ExperimentListResponse]: 실험 목록.
    """
    result = await session.execute(
        select(Experiment).order_by(Experiment.created_at.desc())
    )
    experiments = result.scalars().all()
    experiment_responses = [
        ExperimentResponse.model_validate(exp) for exp in experiments
    ]
    return APIResponse(
        status="success",
        data=ExperimentListResponse(
            experiments=experiment_responses,
            total=len(experiment_responses),
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("")
async def create_experiment(
    request: ExperimentCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ExperimentResponse]:
    """실험을 생성한다.

    Args:
        request: 생성 요청 (name 필수).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[ExperimentResponse]: 생성된 실험.
    """
    experiment = Experiment(name=request.name)
    session.add(experiment)
    await session.commit()
    await session.refresh(experiment)
    return APIResponse(
        status="success",
        data=ExperimentResponse.model_validate(experiment),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
