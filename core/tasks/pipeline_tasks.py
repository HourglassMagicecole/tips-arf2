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
from core.tasks.task_db_helpers import update_pipeline_result_metadata, update_pipeline_run
from core.tasks.worker_deps import init_pipeline_worker_deps

logger = structlog.get_logger(__name__)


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
            deps = init_pipeline_worker_deps()
            asyncio.run(
                update_pipeline_run(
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

    deps = init_pipeline_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m1 running
    await update_pipeline_run(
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

            # m1_config.items에서 seed_data_path 추출 (M2 Agent /configure에 필요)
            seed_data_paths = [item.seed_data_path for item in batch_items if item.seed_data_path]

            result = {
                "suite_id": str(batch_result.suite_id),
                "artifact_path": batch_result.artifact_path,
                "seed_data_paths": seed_data_paths,
            }

        # 상태: m1 완료
        await update_pipeline_run(
            session_factory,
            pipeline_run_id,
            stage="m1",
            m1_progress=100,
        )

        # H-1: result_metadata에 m1_result 저장 (retry 시 산출물 재사용용)
        await update_pipeline_result_metadata(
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
        await update_pipeline_run(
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
            deps = init_pipeline_worker_deps()
            asyncio.run(
                update_pipeline_run(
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

    deps = init_pipeline_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m2 running
    await update_pipeline_run(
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

        # --- Agent /configure 호출 (AC-6) ---
        # auto_configure_agent 플래그가 True일 때만 /configure 호출.
        # 일반 Agent 엔드포인트(사용자 직접 설정)에는 호출하지 않음.
        auto_configure = m2_config.get("auto_configure_agent", False)
        if agent_endpoint and auto_configure:
            await _configure_test_agent(
                agent_endpoint=agent_endpoint,
                m1_result=m1_result,
                m2_config=m2_config,
                pipeline_run_id=pipeline_run_id,
            )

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
        await update_pipeline_run(
            session_factory,
            pipeline_run_id,
            stage="m2",
            m2_progress=100,
        )

        # H-1: result_metadata에 m2_result 저장 (retry 시 산출물 재사용용)
        await update_pipeline_result_metadata(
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
        await update_pipeline_run(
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
            deps = init_pipeline_worker_deps()
            asyncio.run(
                update_pipeline_run(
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

    deps = init_pipeline_worker_deps()
    session_factory = deps["session_factory"]

    # 상태: m3 running
    await update_pipeline_run(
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
        await update_pipeline_run(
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
        await update_pipeline_run(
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
        deps = init_pipeline_worker_deps()
        asyncio.run(
            update_pipeline_run(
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
            deps = init_pipeline_worker_deps()
            asyncio.run(
                update_pipeline_run(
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
        deps = init_pipeline_worker_deps()
        asyncio.run(
            update_pipeline_run(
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
# _configure_test_agent: M2 실행 전 Agent /configure 호출 (AC-6)
# ==============================================================================


async def _configure_test_agent(
    agent_endpoint: str,
    m1_result: dict,
    m2_config: dict,
    pipeline_run_id: str,
) -> dict:
    """M2 실행 전 test-agent /configure API를 호출하여 Agent를 설정한다.

    M1이 생성한 시드 문서의 S3 경로 + 시스템 프롬프트를 전달한다.

    Args:
        agent_endpoint: Agent 베이스 URL (예: "http://test-agent:8100").
        m1_result: M1 실행 결과 dict (seed_data_paths 포함).
        m2_config: M2 설정 dict (system_prompt, model 등).
        pipeline_run_id: 파이프라인 실행 ID (로깅용).

    Returns:
        Agent /configure 응답 dict.

    Raises:
        PipelineError: Agent /configure 호출 실패 시.
    """
    import httpx

    # M1 결과에서 시드 문서 S3 경로 직접 추출 (m1_config.items의 seed_data_path)
    seed_data_paths = m1_result.get("seed_data_paths", [])

    # m2_config에서 Agent 설정 파라미터 추출
    system_prompt = m2_config.get(
        "system_prompt",
        "당신은 도움이 되는 AI 어시스턴트입니다. 주어진 컨텍스트를 기반으로 정확하게 답변하세요.",
    )
    from core.config import get_settings

    _settings = get_settings()
    model = m2_config.get("agent_model", _settings.m2_agent_llm_model or _settings.default_llm_model)
    embedding_model = m2_config.get("agent_embedding_model", _settings.default_embedding_model)
    chunk_size = m2_config.get("agent_chunk_size", 500)
    chunk_overlap = m2_config.get("agent_chunk_overlap", 50)

    configure_url = f"{agent_endpoint.rstrip('/')}/configure"
    configure_payload = {
        "system_prompt": system_prompt,
        "s3_document_paths": seed_data_paths,
        "model": model,
        "embedding_model": embedding_model,
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
    }

    logger.info(
        "pipeline_m2_configuring_agent",
        pipeline_run_id=pipeline_run_id,
        agent_endpoint=agent_endpoint,
        seed_data_paths=seed_data_paths,
    )

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(configure_url, json=configure_payload)
            response.raise_for_status()
            result = response.json()

        logger.info(
            "pipeline_m2_agent_configured",
            pipeline_run_id=pipeline_run_id,
            document_count=result.get("document_count"),
            chunk_count=result.get("chunk_count"),
        )
        return result

    except httpx.HTTPStatusError as e:
        raise PipelineError(
            message=f"Agent /configure 호출 실패 (HTTP {e.response.status_code}): {e.response.text}",
            error_code="PIPELINE_AGENT_CONFIGURE_FAILED",
            details={
                "agent_endpoint": agent_endpoint,
                "status_code": e.response.status_code,
                "response_body": e.response.text,
            },
        ) from e
    except httpx.RequestError as e:
        raise PipelineError(
            message=f"Agent /configure 연결 실패: {e}",
            error_code="PIPELINE_AGENT_CONFIGURE_CONNECTION_ERROR",
            details={
                "agent_endpoint": agent_endpoint,
                "original_error": str(e),
            },
        ) from e
