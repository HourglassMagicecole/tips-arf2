"""파이프라인 Celery Canvas chain 래퍼 task.

M1->M2->M3 파이프라인 chain에서 각 단계를 실행하는 래퍼 task를 정의한다.
기존 m1_tasks, m2_tasks, m3_tasks의 Service를 재사용하며,
PipelineRunRecord 상태 갱신 책임을 가진다.

데이터 전달 규칙 (fatal_implications #4):
    - chain에서 이전 task의 결과(dict)가 다음 task의 첫 번째 인자로 자동 전달된다.
    - m1_config/m2_config/m3_config는 설정 dict (소량 데이터)이므로 직접 전달 허용.
    - 대용량 데이터는 S3 경로로만 전달한다.

큐 라우팅 (celery_app.py):
    - pipeline.* -> default 큐

의존성 방향:
    core/tasks/pipeline_tasks.py -> modules/m1/, m2/, m3/ (Worker 런타임 지연 import)
"""

from __future__ import annotations

import asyncio

import structlog
from celery import chain

from core.exceptions import PipelineError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)

_worker_deps: dict | None = None


def _init_pipeline_worker_deps() -> dict:
    """Pipeline Worker 프로세스에서 DI 의존성을 표준화하여 생성한다.

    Returns:
        dict: session_factory, storage_adapter 등 공통 의존성.
    """
    import os

    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker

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
    cost_tracker = LLMCostTracker(session_factory=session_factory)

    return {
        "session_factory": session_factory,
        "storage_adapter": storage_adapter,
        "autorag_adapter": autorag_adapter,
        "cost_tracker": cost_tracker,
    }


def _get_worker_deps() -> dict:
    """Pipeline Worker 의존성을 lazy singleton으로 반환한다.

    최초 호출 시 _init_pipeline_worker_deps()로 생성하고,
    이후 호출에서는 캐시된 인스턴스를 반환한다.
    """
    global _worker_deps
    if _worker_deps is None:
        _worker_deps = _init_pipeline_worker_deps()
    return _worker_deps


async def _update_pipeline_run(
    session_factory,
    pipeline_run_id: str,
    *,
    stage: str | None = None,
    status: str | None = None,
    m1_progress: int | None = None,
    m2_progress: int | None = None,
    m3_progress: int | None = None,
    error_message: str | None = None,
) -> None:
    """PipelineRunRecord를 갱신한다 (Worker 프로세스 내부 헬퍼)."""
    from datetime import UTC, datetime
    from uuid import UUID

    from sqlalchemy import select

    from core.models.pipeline_run import PipelineRunRecord

    async with session_factory() as session:
        stmt = select(PipelineRunRecord).where(PipelineRunRecord.id == UUID(pipeline_run_id))
        result = await session.execute(stmt)
        record = result.scalar_one_or_none()
        if record is None:
            logger.warning("pipeline_run_not_found", pipeline_run_id=pipeline_run_id)
            return

        if stage is not None:
            record.current_stage = stage
        if status is not None:
            record.status = status
            if status == "running" and record.started_at is None:
                record.started_at = datetime.now(UTC)
            elif status in ("completed", "failed"):
                record.completed_at = datetime.now(UTC)
        if m1_progress is not None:
            record.m1_progress = m1_progress
        if m2_progress is not None:
            record.m2_progress = m2_progress
        if m3_progress is not None:
            record.m3_progress = m3_progress
        if error_message is not None:
            record.error_message = error_message

        await session.commit()


# ==============================================================================
# pipeline_run_m1: M1 래퍼 task
# ==============================================================================


@celery_app.task(
    bind=True,
    name="pipeline.run_m1",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def pipeline_run_m1(
    self,
    pipeline_run_id: str,
    m1_config: dict,
) -> dict:
    """Pipeline M1 래퍼 task.

    M1Service를 호출하여 합성데이터를 생성하고,
    PipelineRunRecord 상태를 갱신한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        pipeline_run_id: 파이프라인 실행 ID (str).
        m1_config: M1 모듈 설정 dict.

    Returns:
        dict: {"suite_id": str, "artifact_path": str}
    """
    try:
        result = asyncio.run(_async_pipeline_run_m1(self, pipeline_run_id, m1_config))
        return result
    except PipelineError:
        raise
    except Exception as e:
        logger.error(
            "pipeline_m1_unexpected_error",
            pipeline_run_id=pipeline_run_id,
            error=str(e),
        )
        # best-effort status 갱신
        try:
            deps = _get_worker_deps()
            asyncio.run(
                _update_pipeline_run(
                    deps["session_factory"],
                    pipeline_run_id,
                    status="failed",
                    error_message=f"M1 실패: {e}",
                )
            )
        except Exception:
            logger.warning("failed_to_update_pipeline_on_m1_error")
        raise PipelineError(
            message=f"M1 파이프라인 작업 실패: {e}",
            error_code="PIPELINE_M1_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_pipeline_run_m1(task_self, pipeline_run_id, m1_config):
    """비동기 M1 파이프라인 실행."""
    from uuid import UUID

    from modules.m1.schemas import BatchItemRequest
    from modules.m1.service import M1Service

    deps = _get_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m1 running
    await _update_pipeline_run(
        session_factory,
        pipeline_run_id,
        stage="m1",
        status="running",
        m1_progress=0,
    )

    try:
        async with session_factory() as session:
            service = M1Service(
                session,
                deps["autorag_adapter"],
                deps["cost_tracker"],
                deps["storage_adapter"],
            )

            # m1_config에서 파라미터 추출
            experiment_id = m1_config.get("experiment_id", pipeline_run_id)
            suite_name = m1_config.get("suite_name", f"pipeline-{pipeline_run_id}")
            items_raw = m1_config.get("items", [])

            # items dict → BatchItemRequest 변환
            batch_items = [BatchItemRequest.model_validate(item) for item in items_raw]

            # M1Service.process_batch() 호출
            batch_result = await service.process_batch(
                experiment_id=UUID(str(experiment_id)),
                suite_name=suite_name,
                items=batch_items,
            )

            result = {
                "suite_id": str(batch_result.suite_id),
                "artifact_path": batch_result.artifact_path,
            }

        # 상태: m1 완료
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            stage="m1",
            m1_progress=100,
        )

        # H-1: result_metadata에 m1_result 저장 (retry 시 산출물 재사용용)
        await _update_pipeline_result_metadata(
            session_factory,
            pipeline_run_id,
            "m1_result",
            result,
        )

        logger.info(
            "pipeline_m1_completed",
            pipeline_run_id=pipeline_run_id,
            suite_id=result["suite_id"],
        )
        return result

    except Exception as e:
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            status="failed",
            error_message=f"M1 실패: {e}",
        )
        raise


# ==============================================================================
# pipeline_run_m2: M2 래퍼 task
# ==============================================================================


@celery_app.task(
    bind=True,
    name="pipeline.run_m2",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def pipeline_run_m2(
    self,
    m1_result: dict,
    pipeline_run_id: str,
    m2_config: dict,
) -> dict:
    """Pipeline M2 래퍼 task.

    chain에서 m1_result가 첫 번째 인자로 자동 전달된다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        m1_result: M1 실행 결과 dict (chain 자동 전달).
        pipeline_run_id: 파이프라인 실행 ID (str).
        m2_config: M2 모듈 설정 dict.

    Returns:
        dict: {"evaluation_run_id": str, "artifact_path": str}
    """
    try:
        result = asyncio.run(_async_pipeline_run_m2(self, m1_result, pipeline_run_id, m2_config))
        return result
    except PipelineError:
        raise
    except Exception as e:
        logger.error(
            "pipeline_m2_unexpected_error",
            pipeline_run_id=pipeline_run_id,
            error=str(e),
        )
        try:
            deps = _get_worker_deps()
            asyncio.run(
                _update_pipeline_run(
                    deps["session_factory"],
                    pipeline_run_id,
                    status="failed",
                    error_message=f"M2 실패: {e}",
                )
            )
        except Exception:
            logger.warning("failed_to_update_pipeline_on_m2_error")
        raise PipelineError(
            message=f"M2 파이프라인 작업 실패: {e}",
            error_code="PIPELINE_M2_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_pipeline_run_m2(task_self, m1_result, pipeline_run_id, m2_config):
    """비동기 M2 파이프라인 실행."""
    import json
    from uuid import UUID

    from core.adapters.ragas_adapter import RAGASAdapter
    from modules.m2.evaluator import M2Evaluator
    from modules.m2.service import M2Service

    deps = _get_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m2 running
    await _update_pipeline_run(
        session_factory,
        pipeline_run_id,
        stage="m2",
        m1_progress=100,
        m2_progress=0,
    )

    try:
        suite_id = m1_result.get("suite_id", "")
        metric_names = m2_config.get("metric_names", ["context_precision", "answer_relevancy"])
        agent_endpoint = m2_config.get("agent_endpoint", "")
        experiment_id = m2_config.get("experiment_id", pipeline_run_id)

        ragas_adapter = RAGASAdapter(storage_adapter=deps["storage_adapter"])

        async with session_factory() as session:
            # EvaluationRunRecord 생성
            service = M2Service(session=session, storage_adapter=deps["storage_adapter"])
            eval_run = await service.create_evaluation_run(
                experiment_id=UUID(str(experiment_id)),
                suite_id=UUID(suite_id),
                agent_endpoint=agent_endpoint,
            )
            evaluation_run_id = str(eval_run.id)

            # 상태: running
            await service.update_evaluation_run(
                run_id=eval_run.id,
                status="running",
            )

            # M2Evaluator 평가 실행
            evaluator = M2Evaluator(
                session=session,
                storage_adapter=deps["storage_adapter"],
                ragas_adapter=ragas_adapter,
                cost_tracker=deps["cost_tracker"],
            )
            eval_response = await evaluator.run_evaluation(
                suite_id=UUID(suite_id),
                metric_names=metric_names,
            )

            # 결과 S3 저장
            artifact_path = f"evaluations/{evaluation_run_id}/results.json"
            result_json = json.dumps(
                eval_response.model_dump(mode="json"),
                ensure_ascii=False,
            ).encode("utf-8")
            deps["storage_adapter"].upload(
                deps["storage_adapter"].default_bucket,
                artifact_path,
                result_json,
            )

            # 상태: completed
            aggregate_dict = eval_response.metric_scores.model_dump(mode="json")
            await service.update_evaluation_run(
                run_id=eval_run.id,
                status="completed",
                aggregate_metrics=aggregate_dict,
                total_cases=eval_response.total_cases,
                artifact_path=artifact_path,
            )

        result = {
            "evaluation_run_id": evaluation_run_id,
            "artifact_path": artifact_path,
        }

        # 상태: m2 완료
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            stage="m2",
            m2_progress=100,
        )

        # H-1: result_metadata에 m2_result 저장 (retry 시 산출물 재사용용)
        await _update_pipeline_result_metadata(
            session_factory,
            pipeline_run_id,
            "m2_result",
            result,
        )

        logger.info(
            "pipeline_m2_completed",
            pipeline_run_id=pipeline_run_id,
            suite_id=suite_id,
            evaluation_run_id=evaluation_run_id,
        )
        return result

    except Exception as e:
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            status="failed",
            error_message=f"M2 실패: {e}",
        )
        raise


# ==============================================================================
# pipeline_run_m3: M3 래퍼 task
# ==============================================================================


@celery_app.task(
    bind=True,
    name="pipeline.run_m3",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def pipeline_run_m3(
    self,
    m2_result: dict,
    pipeline_run_id: str,
    m3_config: dict,
) -> dict:
    """Pipeline M3 래퍼 task.

    chain에서 m2_result가 첫 번째 인자로 자동 전달된다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        m2_result: M2 실행 결과 dict (chain 자동 전달).
        pipeline_run_id: 파이프라인 실행 ID (str).
        m3_config: M3 모듈 설정 dict.

    Returns:
        dict: {"optimization_run_id": str, "artifact_path": str, "improvement_rate": float}
    """
    try:
        result = asyncio.run(_async_pipeline_run_m3(self, m2_result, pipeline_run_id, m3_config))
        return result
    except PipelineError:
        raise
    except Exception as e:
        logger.error(
            "pipeline_m3_unexpected_error",
            pipeline_run_id=pipeline_run_id,
            error=str(e),
        )
        try:
            deps = _get_worker_deps()
            asyncio.run(
                _update_pipeline_run(
                    deps["session_factory"],
                    pipeline_run_id,
                    status="failed",
                    error_message=f"M3 실패: {e}",
                )
            )
        except Exception:
            logger.warning("failed_to_update_pipeline_on_m3_error")
        raise PipelineError(
            message=f"M3 파이프라인 작업 실패: {e}",
            error_code="PIPELINE_M3_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_pipeline_run_m3(task_self, m2_result, pipeline_run_id, m3_config):
    """비동기 M3 파이프라인 실행."""
    import json

    from modules.m3.analyzer import M3Analyzer
    from modules.m3.schemas import PipelineConfigRequest
    from modules.m3.service import M3Service

    deps = _get_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m3 running
    await _update_pipeline_run(
        session_factory,
        pipeline_run_id,
        stage="m3",
        m1_progress=100,
        m2_progress=100,
        m3_progress=0,
    )

    try:
        evaluation_run_id = m2_result.get("evaluation_run_id", "")
        experiment_id = m3_config.get("experiment_id", pipeline_run_id)

        # M3Service 인스턴스 생성
        analyzer = M3Analyzer()
        service = M3Service(
            autorag_adapter=deps["autorag_adapter"],
            storage_adapter=deps["storage_adapter"],
            analyzer=analyzer,
        )

        # PipelineConfigRequest 역직렬화
        config_request = PipelineConfigRequest(**m3_config.get("config", {}))

        # M3Service.run_optimization() 호출
        opt_result = service.run_optimization(
            config_request=config_request,
            evaluation_run_id=evaluation_run_id,
            experiment_id=str(experiment_id),
        )

        # 결과 S3 저장
        artifact_path = f"optimizations/{pipeline_run_id}/result.json"
        result_json = json.dumps(
            opt_result.model_dump(mode="json"),
            ensure_ascii=False,
        ).encode("utf-8")
        deps["storage_adapter"].upload(
            deps["storage_adapter"].default_bucket,
            artifact_path,
            result_json,
        )

        result = {
            "optimization_run_id": str(pipeline_run_id),
            "artifact_path": artifact_path,
            "improvement_rate": opt_result.improvement_rate,
        }

        # 상태: m3 완료
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            stage="m3",
            m3_progress=100,
        )

        logger.info(
            "pipeline_m3_completed",
            pipeline_run_id=pipeline_run_id,
            evaluation_run_id=evaluation_run_id,
            improvement_rate=opt_result.improvement_rate,
        )
        return result

    except Exception as e:
        await _update_pipeline_run(
            session_factory,
            pipeline_run_id,
            status="failed",
            error_message=f"M3 실패: {e}",
        )
        raise


# ==============================================================================
# pipeline_finalize: chain 마지막 task
# ==============================================================================


@celery_app.task(
    bind=True,
    name="pipeline.finalize",
)
def pipeline_finalize(
    self,
    m3_result: dict,
    pipeline_run_id: str,
) -> dict:
    """Pipeline chain 마지막 task.

    chain의 마지막에서 PipelineRunRecord status='completed'로 갱신한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        m3_result: M3 실행 결과 dict (chain 자동 전달).
        pipeline_run_id: 파이프라인 실행 ID (str).

    Returns:
        dict: 전체 파이프라인 결과 요약.
    """
    try:
        deps = _get_worker_deps()
        asyncio.run(
            _update_pipeline_run(
                deps["session_factory"],
                pipeline_run_id,
                stage="completed",
                status="completed",
                m1_progress=100,
                m2_progress=100,
                m3_progress=100,
            )
        )

        logger.info(
            "pipeline_finalized",
            pipeline_run_id=pipeline_run_id,
        )

        return {
            "pipeline_run_id": pipeline_run_id,
            "status": "completed",
            "m3_result": m3_result,
        }

    except Exception as e:
        logger.error(
            "pipeline_finalize_error",
            pipeline_run_id=pipeline_run_id,
            error=str(e),
        )
        try:
            deps = _get_worker_deps()
            asyncio.run(
                _update_pipeline_run(
                    deps["session_factory"],
                    pipeline_run_id,
                    status="failed",
                    error_message=f"Finalize 실패: {e}",
                )
            )
        except Exception:
            logger.warning("failed_to_update_pipeline_on_finalize_error")
        raise PipelineError(
            message=f"파이프라인 완료 처리 실패: {e}",
            error_code="PIPELINE_FINALIZE_FAILED",
            details={"original_error": str(e)},
        ) from e


# ==============================================================================
# pipeline_on_error: chain 에러 콜백
# ==============================================================================


@celery_app.task(
    bind=True,
    name="pipeline.on_error",
)
def pipeline_on_error(self, pipeline_run_id: str) -> None:
    """Pipeline chain 에러 콜백.

    chain 내 어떤 task에서든 에러 발생 시 호출되어
    PipelineRunRecord status='failed', error_message를 기록한다.

    .si(pipeline_run_id)로 immutable signature를 사용하여
    Celery errback 시그니처 충돌을 방지한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        pipeline_run_id: 파이프라인 실행 ID (str).
    """
    logger.error(
        "pipeline_chain_error",
        pipeline_run_id=pipeline_run_id,
    )

    try:
        deps = _get_worker_deps()
        asyncio.run(
            _update_pipeline_run(
                deps["session_factory"],
                pipeline_run_id,
                status="failed",
                error_message="Pipeline chain 내부 task 실패",
            )
        )
    except Exception:
        logger.warning(
            "failed_to_update_pipeline_on_chain_error",
            pipeline_run_id=pipeline_run_id,
        )


# ==============================================================================
# build_retry_chain: 재실행용 부분 chain 구성 (Story 5.3)
# ==============================================================================


def build_retry_chain(
    pipeline_run_id: str,
    retry_stage: str,
    stage_configs: dict,
    previous_artifacts: dict,
) -> chain:
    """재시작 단계부터의 Celery chain을 구성한다.

    Args:
        pipeline_run_id: 새 파이프라인 실행 ID (str).
        retry_stage: 재시작 단계 (m1/m2/m3).
        stage_configs: 단계별 설정 dict (m1_config, m2_config, m3_config 포함).
        previous_artifacts: 이전 단계 산출물 dict.

    Returns:
        chain: Celery Canvas chain 객체.

    Raises:
        PipelineError: 유효하지 않은 retry_stage.
    """
    m1_config = stage_configs.get("m1_config", {})
    m2_config = stage_configs.get("m2_config", {})
    m3_config = stage_configs.get("m3_config", {})

    if retry_stage == "m1":
        return chain(
            pipeline_run_m1.s(pipeline_run_id, m1_config),
            pipeline_run_m2.s(pipeline_run_id, m2_config),
            pipeline_run_m3.s(pipeline_run_id, m3_config),
            pipeline_finalize.s(pipeline_run_id),
        )
    elif retry_stage == "m2":
        return chain(
            pipeline_run_m2.s(previous_artifacts, pipeline_run_id, m2_config),
            pipeline_run_m3.s(pipeline_run_id, m3_config),
            pipeline_finalize.s(pipeline_run_id),
        )
    elif retry_stage == "m3":
        return chain(
            pipeline_run_m3.s(previous_artifacts, pipeline_run_id, m3_config),
            pipeline_finalize.s(pipeline_run_id),
        )
    else:
        raise PipelineError(
            message=f"유효하지 않은 재시작 단계: {retry_stage}",
            error_code="PIPELINE_INVALID_RETRY_STAGE",
            details={"retry_stage": retry_stage},
        )


# ==============================================================================
# _update_pipeline_result_metadata: 단계 결과 저장 헬퍼 (Story 5.3 — H-1)
# ==============================================================================


async def _update_pipeline_result_metadata(
    session_factory,
    pipeline_run_id: str,
    key: str,
    value: dict,
) -> None:
    """PipelineRunRecord.result_metadata에 단계 결과를 추가한다.

    기존 result_metadata를 읽고 key-value를 병합한 뒤 저장한다.
    config JSONB는 변경하지 않는다 (H-1).

    Args:
        session_factory: DB 세션 팩토리.
        pipeline_run_id: 파이프라인 실행 ID (str).
        key: 결과 키 (예: "m1_result", "m2_result").
        value: 결과 dict.
    """
    from uuid import UUID

    from sqlalchemy import select

    from core.models.pipeline_run import PipelineRunRecord

    async with session_factory() as session:
        stmt = select(PipelineRunRecord).where(
            PipelineRunRecord.id == UUID(pipeline_run_id)
        )
        result = await session.execute(stmt)
        record = result.scalar_one_or_none()
        if record is None:
            logger.warning(
                "pipeline_run_not_found_for_result_metadata",
                pipeline_run_id=pipeline_run_id,
            )
            return

        metadata = dict(record.result_metadata or {})
        metadata[key] = value
        record.result_metadata = metadata

        await session.commit()
