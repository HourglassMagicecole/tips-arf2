"""M3 모듈 API 엔드포인트.

파이프라인 구성 및 평가 지표 관련 엔드포인트를 제공한다.

엔드포인트 목록:
    GET  /pipeline/registry                        — 파이프라인 레지스트리 조회 (Story 4.1)
    POST /pipeline/config                          — 파이프라인 구성 생성 (Story 4.2)
    POST /optimization/start                       — 최적화 비동기 시작 (Story 4.3 AC-1, AC-3)
    GET  /optimization/{optimization_run_id}        — 최적화 실행 기록 조회 (Story 4.3 AC-2)
    GET  /optimization/task/{task_id}/status       — Celery task_id로 작업 상태 조회 (Story 4.3 AC-3)

동기/비동기 패턴:
    M3Service 메서드가 동기(def)이므로 엔드포인트도 def로 선언하여
    FastAPI가 threadpool에서 자동 실행하게 한다.
    DB 직접 조회 엔드포인트(GET /optimization/{id})는 async def.
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_m3_service
from core.exceptions import OptimizationError
from core.schemas.response import APIResponse
from core.tasks.celery_app import celery_app
from core.tasks.m3_tasks import run_optimization
from modules.m3.schemas import (
    OptimizationRunResponse,
    OptimizationStartRequest,
    OptimizationStartResponse,
    PipelineConfigRequest,
    PipelineRegistryResponse,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


# ==============================================================================
# 파이프라인 레지스트리 / 구성 (Story 4.1, 4.2)
# ==============================================================================


@router.get("/pipeline/registry")
def get_pipeline_registry() -> APIResponse[PipelineRegistryResponse]:
    """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다."""
    service = get_m3_service()
    result = service.get_pipeline_registry()
    return APIResponse(status="success", data=result)


@router.post("/pipeline/config", status_code=201)
def create_pipeline_config(
    request: PipelineConfigRequest,
) -> APIResponse[dict]:
    """파이프라인 구성을 생성하고 YAML을 S3에 업로드한다."""
    service = get_m3_service()
    s3_path = service.create_pipeline_config(request)
    return APIResponse(
        status="success",
        data={"s3_path": s3_path},
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


# ==============================================================================
# 최적화 엔드포인트 (Story 4.3)
# ==============================================================================


@router.post("/optimization/start", status_code=202)
def start_optimization(
    request: OptimizationStartRequest,
) -> APIResponse[OptimizationStartResponse]:
    """M3 최적화를 비동기로 시작한다.

    Celery 작업을 큐에 제출하고 task_id를 반환한다.

    Args:
        request: 최적화 시작 요청 (config, evaluation_run_id, experiment_id).

    Returns:
        APIResponse[OptimizationStartResponse] (HTTP 202).
    """
    task = run_optimization.delay(
        config_json=request.config.model_dump(mode="json"),
        evaluation_run_id=request.evaluation_run_id,
        experiment_id=request.experiment_id,
    )
    return APIResponse(
        status="success",
        data=OptimizationStartResponse(
            task_id=task.id,
            optimization_status="queued",
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/{optimization_run_id}")
async def get_optimization_run(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[OptimizationRunResponse]:
    """최적화 실행 기록을 조회한다.

    Args:
        optimization_run_id: 조회할 최적화 실행 UUID (str).
        session: DB 세션 (DI).

    Returns:
        APIResponse[OptimizationRunResponse].

    Raises:
        HTTPException(404): 해당 ID의 기록이 없을 때.
    """
    from uuid import UUID

    from core.models.optimization_run import OptimizationRunRecord

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")

    return APIResponse(
        status="success",
        data=OptimizationRunResponse(
            id=str(record.id),
            experiment_id=str(record.experiment_id),
            evaluation_run_id=str(record.evaluation_run_id),
            status=record.status,
            total_trials=record.total_trials,
            best_trial_id=record.best_trial_id,
            improvement_rate=record.improvement_rate,
            best_config=record.best_config,
            weak_points=record.weak_points,
            artifact_path=record.artifact_path,
            started_at=record.started_at,
            completed_at=record.completed_at,
            created_at=record.created_at,
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/task/{task_id}/status")
def get_optimization_status(
    task_id: str,
) -> APIResponse[dict]:
    """Celery task_id로 작업 상태를 조회한다.

    Args:
        task_id: Celery task ID (POST /optimization/start 응답의 task_id).

    Returns:
        APIResponse[dict] — task_id, state, progress, result, error 포함.
    """
    result = celery_app.AsyncResult(task_id)
    progress = None
    task_result = None
    error = None

    if result.state == "PROGRESS":
        progress = result.info
    elif result.state == "SUCCESS":
        task_result = result.result
    elif result.state == "FAILURE":
        exc = result.result
        if isinstance(exc, OptimizationError):
            error = {"code": exc.error_code, "message": exc.message}
        else:
            error = {"code": "UNKNOWN_ERROR", "message": str(exc)}

    return APIResponse(
        status="success",
        data={
            "task_id": task_id,
            "state": result.state,
            "progress": progress,
            "result": task_result,
            "error": error,
        },
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )
