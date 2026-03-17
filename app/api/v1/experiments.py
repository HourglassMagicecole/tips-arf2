"""간이 실험 관리 API 엔드포인트.

Story 2.7 Task 1.5: GET/POST/DELETE /api/v1/experiments.
기존 Experiment ORM 모델(Story 1.5)을 활용한 최소 CRUD API.
"""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from core.models.evaluation_run import EvaluationRunRecord
from core.models.experiment import Experiment
from core.models.optimization_run import OptimizationRunRecord
from core.models.pipeline_run import PipelineRunRecord
from core.models.test_suite import TestSuiteRecord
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
    result = await session.execute(select(Experiment).order_by(Experiment.created_at.desc()))
    experiments = result.scalars().all()
    experiment_responses = [ExperimentResponse.model_validate(exp) for exp in experiments]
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


@router.delete("/{experiment_id}")
async def delete_experiment(
    experiment_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """실험과 관련된 모든 데이터를 삭제한다.

    삭제 순서 (FK 의존성): evaluation_runs → optimization_runs →
    pipeline_runs → test_suites → experiment.

    Args:
        experiment_id: 삭제할 실험 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[dict]: 삭제된 항목 수.
    """
    experiment = await session.get(Experiment, experiment_id)
    if not experiment:
        raise HTTPException(status_code=404, detail="실험을 찾을 수 없습니다.")

    # FK 자식 테이블 순서대로 삭제 (optimization_runs → evaluation_runs)
    opt_result = await session.execute(
        delete(OptimizationRunRecord).where(OptimizationRunRecord.experiment_id == experiment_id)
    )
    eval_result = await session.execute(
        delete(EvaluationRunRecord).where(EvaluationRunRecord.experiment_id == experiment_id)
    )
    pipe_result = await session.execute(
        delete(PipelineRunRecord).where(PipelineRunRecord.experiment_id == experiment_id)
    )
    suite_result = await session.execute(delete(TestSuiteRecord).where(TestSuiteRecord.experiment_id == experiment_id))
    await session.delete(experiment)
    await session.commit()

    return APIResponse(
        status="success",
        data={
            "deleted_evaluation_runs": eval_result.rowcount,
            "deleted_optimization_runs": opt_result.rowcount,
            "deleted_pipeline_runs": pipe_result.rowcount,
            "deleted_test_suites": suite_result.rowcount,
            "deleted_experiment": 1,
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
