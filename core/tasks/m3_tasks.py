"""M3 비동기 Celery 작업 — 최적화 실행.

비동기 최적화(run_optimization) Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M3Service.run_optimization()을 호출하는 것만 수행한다.
DB 기록(OptimizationRunRecord 생성/갱신)은 이 모듈의 독립 함수에서 관리한다.

데이터 전달 규칙 (fatal_implications #4):
    - 작업 인자로 config JSON, evaluation_run_id, experiment_id 등 설정값만 전달한다.
    - 대용량 데이터는 Worker가 S3에서 직접 로딩한다.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import structlog

from core.exceptions import OptimizationError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)


# ==============================================================================
# DB CRUD 독립 async 함수 (Task 3)
# ==============================================================================


async def _create_optimization_run(
    session_factory,
    experiment_id: str,
    evaluation_run_id: str,
) -> str:
    """OptimizationRunRecord를 생성한다. 반환: optimization_run_id (str).

    Celery 헬퍼에서만 호출한다. M3Service에서는 호출하지 않는다.
    """
    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        record = OptimizationRunRecord(
            id=uuid4(),
            experiment_id=UUID(experiment_id),
            evaluation_run_id=UUID(evaluation_run_id),
            status="pending",
        )
        session.add(record)
        await session.commit()
        return str(record.id)


async def _update_optimization_run(
    session_factory,
    optimization_run_id: str,
    *,
    status: str | None = None,
    total_trials: int | None = None,
    best_trial_id: int | None = None,
    improvement_rate: float | None = None,
    best_config: dict | None = None,
    weak_points: list | None = None,
    artifact_path: str | None = None,
) -> None:
    """OptimizationRunRecord를 갱신한다.

    Celery 헬퍼에서만 호출한다. M3Service에서는 호출하지 않는다.
    """
    from sqlalchemy import select

    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        stmt = select(OptimizationRunRecord).where(OptimizationRunRecord.id == UUID(optimization_run_id))
        result = await session.execute(stmt)
        record = result.scalar_one()

        if status is not None:
            record.status = status
            if status == "running" and record.started_at is None:
                record.started_at = datetime.now(UTC)
            elif status in ("completed", "failed"):
                record.completed_at = datetime.now(UTC)
        if total_trials is not None:
            record.total_trials = total_trials
        if best_trial_id is not None:
            record.best_trial_id = best_trial_id
        if improvement_rate is not None:
            record.improvement_rate = improvement_rate
        if best_config is not None:
            record.best_config = best_config
        if weak_points is not None:
            record.weak_points = weak_points
        if artifact_path is not None:
            record.artifact_path = artifact_path

        await session.commit()


# ==============================================================================
# Worker DI 초기화 (Task 4)
# ==============================================================================


def _init_m3_worker_deps() -> dict:
    """M3 Worker 프로세스에서 DI 의존성을 표준화하여 생성한다.

    Returns:
        dict: {
            "session_factory": async_sessionmaker,
            "service": M3Service (DB 접근 없음),
            "storage_adapter": StorageAdapter,
            "cost_tracker": LLMCostTracker,
        }
    """
    import os

    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker
    from modules.m3.analyzer import M3Analyzer
    from modules.m3.service import M3Service

    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
    session_factory = get_session_factory()
    storage_adapter = StorageAdapter(
        endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
        access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    autorag_adapter = AutoRAGAdapter(
        storage_adapter=storage_adapter,
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    analyzer = M3Analyzer()
    cost_tracker = LLMCostTracker(session_factory=session_factory)
    service = M3Service(
        autorag_adapter=autorag_adapter,
        storage_adapter=storage_adapter,
        analyzer=analyzer,
    )
    return {
        "session_factory": session_factory,
        "service": service,
        "storage_adapter": storage_adapter,
        "cost_tracker": cost_tracker,
    }


# ==============================================================================
# _M3TaskBase + on_failure (Task 4)
# ==============================================================================


class _M3TaskBase(celery_app.Task):
    """M3 Celery 작업 공통 베이스 — 재시도 소진 시 status='failed' 보상."""

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """작업 최종 실패 시 OptimizationRunRecord status='failed' 갱신.

        optimization_run_id는 task 인자에 포함되지 않으므로,
        _execute_optimization에서 self.update_state(meta=...)로 저장한 값을
        backend에서 읽어온다.
        """
        try:
            meta = self.backend.get_task_meta(self.request.id)
            result_data = meta.get("result") or {}
            optimization_run_id = result_data.get("optimization_run_id") if isinstance(result_data, dict) else None
            if not optimization_run_id:
                logger.warning(
                    "on_failure_no_optimization_run_id",
                    task_id=task_id,
                )
                return
            deps = _init_m3_worker_deps()
            asyncio.run(_update_optimization_run(deps["session_factory"], optimization_run_id, status="failed"))
        except Exception:
            logger.warning(
                "on_failure_status_update_failed",
                task_id=task_id,
            )


# ==============================================================================
# Celery task: run_optimization (Task 4)
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m3.optimize",
    base=_M3TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_optimization(
    self,
    config_json: dict,
    evaluation_run_id: str,
    experiment_id: str,
) -> dict:
    """M3 최적화 실행 Celery 작업.

    Args:
        self: Celery task 인스턴스 (bind=True).
        config_json: PipelineConfigRequest 직렬화 dict.
        evaluation_run_id: 기반 평가 실행 UUID (str).
        experiment_id: 실험 UUID (str).

    Returns:
        dict: 최적화 결과 요약.

    Raises:
        OptimizationError: 최적화 실패 시.
    """
    self.update_state(
        state="PROGRESS",
        meta={"step": "initializing", "completed": 0, "total": 5},
    )
    try:
        result = asyncio.run(_async_execute_optimization(self, config_json, evaluation_run_id, experiment_id))
        return result
    except (ConnectionError, TimeoutError):
        logger.warning(
            "optimization_retryable_error",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except OptimizationError:
        logger.error(
            "optimization_task_failed",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except Exception as e:
        logger.error(
            "optimization_task_unexpected_error",
            evaluation_run_id=evaluation_run_id,
            error=str(e),
        )
        raise OptimizationError(
            message=f"최적화 작업 실패: {e}",
            error_code="ASYNC_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


# PromiseProxy 재바인딩 (테스트에서 celery_app.tasks[name] 접근용)
run_optimization = celery_app.tasks[run_optimization.name]  # type: ignore[assignment]


# ==============================================================================
# _async_execute_optimization 헬퍼 (Task 4)
# ==============================================================================


async def _async_execute_optimization(task_self, config_json, evaluation_run_id, experiment_id):
    """비동기 최적화 실행 로직 (Celery task에서 asyncio.run()으로 단일 호출).

    DB 기록의 유일한 호출자이다. M3Service.run_optimization()은 순수 최적화
    로직만 반환하고, 이 헬퍼가 DB 생성/갱신/보상을 관리한다.
    """
    import json
    import time

    from modules.m3.schemas import PipelineConfigRequest

    # 1. Worker DI 초기화
    deps = _init_m3_worker_deps()
    service = deps["service"]
    session_factory = deps["session_factory"]
    storage_adapter = deps["storage_adapter"]
    task_self.update_state(
        state="PROGRESS",
        meta={"step": "deps_ready", "completed": 1, "total": 5},
    )

    # 2. PipelineConfigRequest 역직렬화
    config_request = PipelineConfigRequest(**config_json)

    # 3. DB: OptimizationRunRecord 생성 (status="running")
    optimization_run_id = await _create_optimization_run(session_factory, experiment_id, evaluation_run_id)
    await _update_optimization_run(session_factory, optimization_run_id, status="running")
    # optimization_run_id를 task meta에 저장 (on_failure 보상에서 참조)
    task_self.update_state(
        state="PROGRESS",
        meta={
            "step": "running",
            "completed": 2,
            "total": 5,
            "optimization_run_id": optimization_run_id,
        },
    )

    try:
        # 4. 최적화 실행 (동기) — 시간 측정
        sys_start = time.perf_counter()
        result = service.run_optimization(
            config_request=config_request,
            evaluation_run_id=evaluation_run_id,
            experiment_id=experiment_id,
        )
        sys_elapsed = time.perf_counter() - sys_start
        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "optimizing",
                "completed": 3,
                "total": 5,
                "optimization_run_id": optimization_run_id,
            },
        )

        # 4b. Trial별 진행 보고 (Story 4.8 — FR-M3-007)
        # AutoRAGAdapter.run_optimization()은 전체 결과를 한 번에 반환하므로
        # result.trials를 파싱하여 trial_metrics 구조를 생성하고 update_state에 포함
        trial_metrics = [
            {
                "trial_id": trial.trial_id,
                "metrics": trial.metrics,
                "status": trial.status,
            }
            for trial in result.trials
        ]
        trials_count = len(result.trials)
        if trials_count != result.total_trials:
            logger.warning(
                "trial_count_mismatch",
                optimization_run_id=optimization_run_id,
                trials_count=trials_count,
                total_trials=result.total_trials,
            )
        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "optimizing",
                "completed": 3,
                "total": 5,
                "optimization_run_id": optimization_run_id,
                "current_trial": trials_count,
                "total_trials": result.total_trials,
                "trial_metrics": trial_metrics,
            },
        )

        # 5. 결과 S3 저장
        artifact_path = f"optimizations/{optimization_run_id}/result.json"
        result_json = json.dumps(result.model_dump(mode="json"), ensure_ascii=False).encode("utf-8")
        storage_adapter.upload(storage_adapter.default_bucket, artifact_path, result_json)
        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "saving",
                "completed": 4,
                "total": 5,
                "optimization_run_id": optimization_run_id,
            },
        )

        # 6. DB 갱신: completed
        await _update_optimization_run(
            session_factory,
            optimization_run_id,
            status="completed",
            total_trials=result.total_trials,
            best_trial_id=result.best_trial_id,
            improvement_rate=result.improvement_rate,
            best_config=result.best_config,
            weak_points=[wp.model_dump() for wp in result.weak_points],
            artifact_path=artifact_path,
        )

        return {
            "optimization_run_id": optimization_run_id,
            "status": "completed",
            "artifact_path": artifact_path,
            "total_trials": result.total_trials,
            "best_trial_id": result.best_trial_id,
            "improvement_rate": result.improvement_rate,
            "system_elapsed_seconds": round(sys_elapsed, 2),
        }

    except OptimizationError:
        # 도메인 에러: 상태 갱신 후 re-raise
        try:
            await _update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise
    except (ConnectionError, TimeoutError):
        # 재시도 가능 에러: 상태 갱신 없이 re-raise
        logger.warning("optimization_retryable_error_inner", optimization_run_id=optimization_run_id)
        raise
    except Exception as e:
        try:
            await _update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise OptimizationError(
            message=f"최적화 작업 실패: {e}",
            error_code="ASYNC_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e
