"""M2 비동기 Celery 작업 — 메트릭 평가 및 RED팀 테스트.

비동기 메트릭 평가(run_evaluation)와 RED팀 테스트(run_redteam) Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M2Evaluator/M2RedTeamRunner/M2Service를 호출하는 것만 수행한다.

데이터 전달 규칙 (fatal_implications #4):
    - 작업 인자로 UUID, 메트릭 이름, URL 등 설정값만 전달한다.
    - TestSuite 데이터는 Worker가 DB+S3에서 직접 로딩한다.

AI-T1: init_m2_worker_deps() 헬퍼 함수로 Worker DI 초기화를 표준화한다.
AI-C3: 작업 실패 시 EvaluationRunRecord status="failed" 갱신 보상 로직을 표준화한다.
"""

import asyncio
import os

import structlog

from core.exceptions import (
    EvaluationError,
    PromptfooExecutionError,
    PromptfooTimeoutError,
    RedTeamError,
)
from core.tasks.celery_app import celery_app
from core.tasks.worker_deps import init_m2_worker_deps

logger = structlog.get_logger(__name__)

# ==============================================================================
# hotfix_20260811_zombie_task: 좀비 태스크 방어
#
# task_acks_late=True이므로 워커가 태스크 실행 도중 강제 종료되면 그 메시지는
# 브로커에 미확인(unacked) 상태로 남는다. kombu redis transport는 기본
# visibility_timeout(3600초)이 지나면 이를 큐로 되돌려 다른 워커에 재배달한다.
# 그 사이 사용자가 실험을 삭제하면(experiments DELETE → test_suites/
# evaluation_runs 연쇄 삭제) 1시간 뒤 되살아난 태스크가 이미 없는 레코드를
# 조회하다 SUITE_NOT_FOUND로 실패한다.
#
# 대응 (2단):
#   A. 제출 후 이 시간이 지난 태스크는 실행 직전 Celery가 폐기한다(expires).
#      visibility_timeout(3600s)보다 짧아야 재배달분이 확실히 폐기된다.
#   B. 그래도 새어나온 경우, 태스크 진입 시 evaluation_run 행이 없으면
#      에러 없이 status="skipped"로 종료한다(_skip_if_run_deleted).
# ==============================================================================
TASK_EXPIRES_SECONDS = int(os.getenv("M2_TASK_EXPIRES_SECONDS", "1800"))


class _M2TaskBase(celery_app.Task):
    """M2 Celery 작업 공통 베이스 — 재시도 소진 시 status='failed' 보상."""

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """작업 최종 실패 시 EvaluationRunRecord status='failed' 갱신."""
        # args[1]이 evaluation_run_id (run_evaluation, run_redteam 모두 두 번째 인자)
        evaluation_run_id = args[1] if len(args) > 1 else kwargs.get("evaluation_run_id")
        if not evaluation_run_id:
            return
        try:
            from uuid import UUID

            from core.tasks.worker_deps import get_worker_event_loop
            from modules.m2.service import M2Service

            session_factory, storage_adapter, *_ = init_m2_worker_deps()

            async def _update_failed():
                async with session_factory() as session:
                    service = M2Service(session=session, storage_adapter=storage_adapter)
                    await service.update_evaluation_run(run_id=UUID(evaluation_run_id), status="failed")

            # hotfix_20260811_on_failure_loop:
            # asyncio.run()은 새 이벤트 루프를 만들어 worker 공유 루프에 묶인
            # asyncpg 커넥션과 충돌한다(max_tasks_per_child > 1인 worker-eval에서 발생).
            # 충돌 시 UPDATE가 실패하면서 트랜잭션이 idle in transaction으로 남고,
            # 같은 행을 건드리는 후속 task가 락 대기에 빠진다.
            loop = get_worker_event_loop()
            loop.run_until_complete(_update_failed())
        except Exception:
            logger.warning("on_failure_status_update_failed", evaluation_run_id=evaluation_run_id)


async def _is_evaluation_run_deleted(session, evaluation_run_id: str) -> bool:
    """EvaluationRunRecord가 이미 삭제되었는지 확인한다.

    실험 삭제(DELETE /experiments/{id})는 evaluation_runs → test_suites 순으로
    연쇄 삭제하므로, run 행이 없다는 것은 평가 대상 자체가 사라졌다는 뜻이다.

    Args:
        session: 활성 AsyncSession.
        evaluation_run_id: 평가 실행 기록 UUID (str).

    Returns:
        행이 없으면 True.
    """
    from uuid import UUID

    from core.models.evaluation_run import EvaluationRunRecord

    record = await session.get(EvaluationRunRecord, UUID(evaluation_run_id))
    return record is None


@celery_app.task(
    bind=True,
    name="m2.evaluate",
    base=_M2TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
    expires=TASK_EXPIRES_SECONDS,
)
def run_evaluation(
    self,
    suite_id: str,
    evaluation_run_id: str,
    metric_names: list[str],
    agent_endpoint: str,
    actual_responses: list[str] | None = None,
    retrieved_contexts: list[list[str]] | None = None,
) -> dict:
    """RAGAS 기반 메트릭 평가 Celery 작업.

    Worker 내부에서 M2Evaluator.run_evaluation()을 호출하고,
    결과를 S3에 저장하며, EvaluationRunRecord를 갱신한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        suite_id: 평가 대상 TestSuite UUID (str).
        evaluation_run_id: 평가 실행 기록 UUID (str).
        metric_names: 평가할 메트릭 이름 목록.
        agent_endpoint: 평가 대상 Agent URL.
        actual_responses: 전문가 평가에서 수집한 Agent 응답. 주어지면 Agent 재호출 건너뜀.
        retrieved_contexts: Agent가 검색한 context 목록 (케이스별).

    Returns:
        dict: 평가 결과 요약.

    Raises:
        EvaluationError: 평가 실패 시.
    """
    self.update_state(
        state="PROGRESS",
        meta={"step": "initializing", "completed": 0, "total": 5},
    )

    try:
        from core.tasks.worker_deps import get_worker_event_loop

        loop = get_worker_event_loop()
        result = loop.run_until_complete(
            _async_run_evaluation(
                self,
                suite_id,
                evaluation_run_id,
                metric_names,
                agent_endpoint,
                actual_responses=actual_responses,
                retrieved_contexts=retrieved_contexts,
            )
        )
        return result
    except (ConnectionError, TimeoutError):
        # Celery autoretry_for가 처리하도록 그대로 re-raise
        logger.warning(
            "evaluation_retryable_error",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except EvaluationError:
        logger.error(
            "evaluation_task_failed",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except Exception as e:
        logger.error(
            "evaluation_task_unexpected_error",
            evaluation_run_id=evaluation_run_id,
            error=str(e),
        )
        raise EvaluationError(
            message=f"평가 작업 실패: {e}",
            error_code="ASYNC_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _drain_status_task(status_task, evaluation_run_id: str) -> None:
    """백그라운드 status 갱신 task를 정리한다 (완료 대기 또는 취소).

    이 task는 별도 세션으로 evaluation_runs 행을 UPDATE하므로, 정리하지 않으면
    트랜잭션이 열린 채 남아 같은 행을 건드리는 후속 UPDATE가 락 대기에 빠진다.
    여러 번 호출해도 안전하다 (이미 완료된 task는 즉시 반환).
    """
    if status_task is None:
        return

    import asyncio
    import contextlib

    if status_task.done():
        # 예외가 있으면 회수해 "exception was never retrieved" 경고를 막는다
        with contextlib.suppress(Exception):
            status_task.exception()
        return

    try:
        # 정상 완료를 잠깐 기다리고, 지연되면 취소한다
        await asyncio.wait_for(asyncio.shield(status_task), timeout=5.0)
    except (TimeoutError, asyncio.TimeoutError):
        status_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await status_task
        logger.warning("status_task_cancelled", evaluation_run_id=evaluation_run_id)
    except Exception:
        logger.warning("status_task_failed", evaluation_run_id=evaluation_run_id)


async def _async_run_evaluation(
    task_self,
    suite_id: str,
    evaluation_run_id: str,
    metric_names: list[str],
    agent_endpoint: str,
    actual_responses: list[str] | None = None,
    retrieved_contexts: list[list[str]] | None = None,
) -> dict:
    """비동기 평가 실행 (asyncio.run()으로 호출됨).

    Args:
        task_self: Celery task 인스턴스 (진행률 업데이트용).
        suite_id: TestSuite UUID (str).
        evaluation_run_id: 평가 실행 기록 UUID (str).
        metric_names: 평가할 메트릭 이름 목록.
        agent_endpoint: 평가 대상 Agent URL.

    Returns:
        dict: 평가 결과 요약.
    """
    from uuid import UUID

    from modules.m2.evaluator import M2Evaluator
    from modules.m2.service import M2Service

    # 1. Worker DI 초기화
    try:
        session_factory, storage_adapter, ragas_adapter, _promptfoo_adapter, cost_tracker = init_m2_worker_deps()
    except Exception as init_err:
        # init_m2_worker_deps 실패 시 best-effort status="failed" 갱신
        logger.error("worker_init_failed", evaluation_run_id=evaluation_run_id, error=str(init_err))
        try:
            import os

            from core.database import get_session_factory, init_db

            init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
            fallback_factory = get_session_factory()
            async with fallback_factory() as fallback_session:
                from core.adapters.storage_adapter import StorageAdapter

                fallback_storage = StorageAdapter(
                    endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
                    access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
                    secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
                    default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
                )
                fallback_service = M2Service(session=fallback_session, storage_adapter=fallback_storage)
                await fallback_service.update_evaluation_run(run_id=UUID(evaluation_run_id), status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status_on_init_failure", evaluation_run_id=evaluation_run_id)
        raise EvaluationError(
            message=f"Worker 초기화 실패: {init_err}",
            error_code="WORKER_INIT_FAILED",
            details={"original_error": str(init_err)},
        ) from init_err

    import asyncio

    status_task: asyncio.Task | None = None

    async with session_factory() as session:
        # 2. 좀비 태스크 방어(hotfix_20260811_zombie_task B):
        #    실험이 삭제되어 evaluation_run 행이 없으면 갱신할 상태도, 평가할
        #    TestSuite도 없다. 에러로 실패시키지 않고 조용히 폐기한다.
        if await _is_evaluation_run_deleted(session, evaluation_run_id):
            logger.info(
                "evaluation_run_deleted_task_skipped",
                evaluation_run_id=evaluation_run_id,
                suite_id=suite_id,
                task="m2.evaluate",
            )
            return {
                "evaluation_run_id": evaluation_run_id,
                "status": "skipped",
                "reason": "evaluation_run_deleted",
            }

        try:
            # 3. 상태 갱신(running)을 별도 세션에서 비동기로 실행
            async def _update_status_background():
                try:
                    async with session_factory() as status_session:
                        status_service = M2Service(session=status_session, storage_adapter=storage_adapter)
                        await status_service.update_evaluation_run(
                            run_id=UUID(evaluation_run_id),
                            status="running",
                        )
                except Exception:
                    logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)

            status_task = asyncio.create_task(_update_status_background())

            service = M2Service(session=session, storage_adapter=storage_adapter)

            async def _report_eval_progress(step: str, completed: int, total: int) -> None:
                task_self.update_state(
                    state="PROGRESS",
                    meta={"step": step, "completed": completed, "total": total},
                )

            # 4. 평가 실행 (status 갱신과 동시에 진행)
            evaluator = M2Evaluator(
                session=session,
                storage_adapter=storage_adapter,
                ragas_adapter=ragas_adapter,
                cost_tracker=cost_tracker,
            )
            eval_response = await evaluator.run_evaluation_with_agent(
                suite_id=UUID(suite_id),
                metric_names=metric_names,
                agent_url=agent_endpoint,
                progress_callback=_report_eval_progress,
                actual_responses=actual_responses,
                actual_retrieved_contexts=retrieved_contexts,
            )
            # status 갱신 완료 대기 (이미 완료되었을 가능성 높음)
            await status_task

            # 5. system_time_ms 재계산: Celery task_prerun~현재 runtime - LLM 시간.
            #    signal 기반이므로 Celery 로그 "succeeded in Xs"와 ±1ms 내 일치.
            from core.tasks.timing import compute_system_time, get_task_runtime_seconds

            _task_id = getattr(getattr(task_self, "request", None), "id", None)
            _task_runtime_s = get_task_runtime_seconds(_task_id)
            _llm_time_s = (eval_response.llm_time_ms or 0.0) / 1000.0
            _system_time_s = compute_system_time(_task_runtime_s, _llm_time_s)
            if _system_time_s is not None:
                eval_response.system_time_ms = _system_time_s * 1000
            # else: fallback — service(M2Evaluator)가 계산한 값 유지

            # 6. 결과 S3 저장
            import json

            artifact_path = f"evaluations/{evaluation_run_id}/results.json"
            response_dump = eval_response.model_dump(mode="json")
            total_progress_units = eval_response.total_cases + 2
            task_self.update_state(
                state="PROGRESS",
                meta={"step": "saving", "completed": total_progress_units, "total": total_progress_units},
            )
            result_json = json.dumps(response_dump, ensure_ascii=False).encode("utf-8")
            storage_adapter.upload(
                storage_adapter.default_bucket,
                artifact_path,
                result_json,
            )

            # 7. 상태 갱신: completed
            aggregate_dict = eval_response.metric_scores.model_dump(mode="json")
            passed_cases = sum(1 for item in response_dump.get("results", []) if item.get("pass_status"))
            await service.update_evaluation_run(
                run_id=UUID(evaluation_run_id),
                status="completed",
                aggregate_metrics=aggregate_dict,
                total_cases=eval_response.total_cases,
                passed_cases=passed_cases,
                artifact_path=artifact_path,
            )

            return {
                "evaluation_run_id": evaluation_run_id,
                "status": "completed",
                "artifact_path": artifact_path,
                "total_cases": eval_response.total_cases,
                "passed_cases": passed_cases,
                "evaluation_result": response_dump,
            }

        except EvaluationError:
            # 도메인 에러: 상태 갱신 후 re-raise
            await _drain_status_task(status_task, evaluation_run_id)
            try:
                await service.update_evaluation_run(
                    run_id=UUID(evaluation_run_id),
                    status="failed",
                )
            except Exception:
                logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)
            raise
        except (ConnectionError, TimeoutError):
            # 재시도 가능 에러: 상태 갱신 없이 re-raise (Celery autoretry가 재시도)
            logger.warning("evaluation_retryable_error_inner", evaluation_run_id=evaluation_run_id)
            raise
        except Exception as e:
            # 예상치 못한 에러: 상태 갱신 후 EvaluationError 래핑
            await _drain_status_task(status_task, evaluation_run_id)
            try:
                await service.update_evaluation_run(
                    run_id=UUID(evaluation_run_id),
                    status="failed",
                )
            except Exception:
                logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)
            raise EvaluationError(
                message=f"평가 작업 실패: {e}",
                error_code="ASYNC_TASK_FAILED",
                details={"original_error": str(e)},
            ) from e
        finally:
            # hotfix_20260811_status_task_leak:
            # 평가가 실패하면 `await status_task`(정상 경로)에 도달하지 못해,
            # 별도 세션에서 evaluation_runs 행을 UPDATE 중이던 트랜잭션이
            # 정리되지 않은 채 남는다. 그 상태에서 except 블록이 메인 세션으로
            # 같은 행을 UPDATE하면 락 경합으로 task가 무한 대기한다
            # (pg_stat_activity: idle in transaction ↔ Lock/transactionid).
            await _drain_status_task(status_task, evaluation_run_id)


@celery_app.task(
    bind=True,
    name="m2.redteam",
    base=_M2TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
    expires=TASK_EXPIRES_SECONDS,
)
def run_redteam(
    self,
    target_url: str,
    evaluation_run_id: str,
    categories: list[str],
    num_tests: int = 1,
    api_key: str | None = None,
    target_label: str = "test-agent",
    timeout: int = 3600,
    plugin_num_tests: dict | None = None,
    strategies: list[str] | None = None,
) -> dict:
    """Promptfoo 기반 RED팀 테스트 Celery 작업.

    Worker 내부에서 M2RedTeamRunner.run_redteam()을 호출하고,
    결과를 S3에 저장하며, EvaluationRunRecord를 갱신한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        target_url: RED팀 대상 Agent URL.
        evaluation_run_id: 평가 실행 기록 UUID (str).
        categories: RED팀 테스트 카테고리 목록.
        num_tests: 카테고리당 테스트 수.
        api_key: Agent API 키 (선택).
        target_label: Agent 식별 레이블.
        timeout: 실행 타임아웃 초.

    Returns:
        dict: RED팀 테스트 결과 요약.

    Raises:
        RedTeamError: RED팀 테스트 실패 시.
    """
    self.update_state(
        state="PROGRESS",
        meta={"step": "initializing", "completed": 0, "total": 4},
    )

    try:
        result = asyncio.run(
            _async_run_redteam(
                self,
                target_url,
                evaluation_run_id,
                categories,
                num_tests,
                api_key,
                target_label,
                timeout,
                plugin_num_tests,
                strategies,
            )
        )
        return result
    except (ConnectionError, TimeoutError):
        # Celery autoretry_for가 처리하도록 그대로 re-raise
        logger.warning(
            "redteam_retryable_error",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except (RedTeamError, EvaluationError):
        logger.error(
            "redteam_task_failed",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except (PromptfooExecutionError, PromptfooTimeoutError):
        # Promptfoo 전용 에러: 래핑 없이 원래 예외 유지 re-raise
        logger.error(
            "redteam_promptfoo_error",
            evaluation_run_id=evaluation_run_id,
        )
        raise
    except Exception as e:
        logger.error(
            "redteam_task_unexpected_error",
            evaluation_run_id=evaluation_run_id,
            error=str(e),
        )
        raise RedTeamError(
            message=f"RED팀 작업 실패: {e}",
            error_code="ASYNC_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_run_redteam(
    task_self,
    target_url: str,
    evaluation_run_id: str,
    categories: list[str],
    num_tests: int,
    api_key: str | None,
    target_label: str,
    timeout: int,
    plugin_num_tests: dict | None = None,
    strategies: list[str] | None = None,
) -> dict:
    """비동기 RED팀 테스트 실행 (asyncio.run()으로 호출됨).

    Args:
        task_self: Celery task 인스턴스 (진행률 업데이트용).
        target_url: 대상 Agent URL.
        evaluation_run_id: 평가 실행 기록 UUID (str).
        categories: RED팀 테스트 카테고리 목록.
        num_tests: 카테고리당 테스트 수.
        api_key: Agent API 키 (선택).
        target_label: Agent 식별 레이블.
        timeout: 실행 타임아웃 초.

    Returns:
        dict: RED팀 테스트 결과 요약.
    """
    from uuid import UUID

    from modules.m2.redteam import M2RedTeamRunner
    from modules.m2.schemas import RedTeamRequest
    from modules.m2.service import M2Service

    # 1. Worker DI 초기화
    try:
        session_factory, storage_adapter, _ragas_adapter, promptfoo_adapter, _cost_tracker = init_m2_worker_deps()
    except Exception as init_err:
        # init_m2_worker_deps 실패 시 best-effort status="failed" 갱신
        logger.error("worker_init_failed", evaluation_run_id=evaluation_run_id, error=str(init_err))
        try:
            import os

            from core.database import get_session_factory, init_db

            init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
            fallback_factory = get_session_factory()
            async with fallback_factory() as fallback_session:
                from core.adapters.storage_adapter import StorageAdapter

                fallback_storage = StorageAdapter(
                    endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
                    access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
                    secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
                    default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
                )
                fallback_service = M2Service(session=fallback_session, storage_adapter=fallback_storage)
                await fallback_service.update_evaluation_run(run_id=UUID(evaluation_run_id), status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status_on_init_failure", evaluation_run_id=evaluation_run_id)
        raise RedTeamError(
            message=f"Worker 초기화 실패: {init_err}",
            error_code="WORKER_INIT_FAILED",
            details={"original_error": str(init_err)},
        ) from init_err

    task_self.update_state(
        state="PROGRESS",
        meta={"step": "deps_ready", "completed": 1, "total": 5},
    )

    async with session_factory() as session:
        # 2. 좀비 태스크 방어(hotfix_20260811_zombie_task B):
        #    실험이 삭제되어 evaluation_run 행이 없으면 결과를 기록할 곳이 없다.
        #    에러로 실패시키지 않고 조용히 폐기한다.
        if await _is_evaluation_run_deleted(session, evaluation_run_id):
            logger.info(
                "evaluation_run_deleted_task_skipped",
                evaluation_run_id=evaluation_run_id,
                task="m2.redteam",
            )
            return {
                "evaluation_run_id": evaluation_run_id,
                "status": "skipped",
                "reason": "evaluation_run_deleted",
            }

        try:
            # 3. 상태 갱신: running
            service = M2Service(session=session, storage_adapter=storage_adapter)
            await service.update_evaluation_run(
                run_id=UUID(evaluation_run_id),
                status="running",
            )

            async def _report_redteam_progress(step: str, completed: int, total: int) -> None:
                task_self.update_state(
                    state="PROGRESS",
                    meta={"step": step, "completed": completed, "total": total},
                )

            # 4. RED팀 테스트 실행
            runner = M2RedTeamRunner(
                session=session,
                storage_adapter=storage_adapter,
                promptfoo_adapter=promptfoo_adapter,
            )
            request = RedTeamRequest(
                target_url=target_url,
                api_key=api_key,
                target_label=target_label,
                categories=categories,
                num_tests=num_tests,
                plugin_num_tests=plugin_num_tests or {},
                strategies=strategies,
                timeout=timeout,
            )

            redteam_response = await runner.run_redteam_with_progress(
                request,
                progress_callback=_report_redteam_progress,
            )

            # 5. 결과 S3 저장
            import json

            artifact_path = f"evaluations/{evaluation_run_id}/redteam_results.json"
            task_self.update_state(
                state="PROGRESS",
                meta={"step": "saving", "completed": 4, "total": 5},
            )
            result_json = json.dumps(
                redteam_response.model_dump(mode="json"),
                ensure_ascii=False,
            ).encode("utf-8")
            storage_adapter.upload(
                storage_adapter.default_bucket,
                artifact_path,
                result_json,
            )

            # 6. 상태 갱신: completed
            await service.update_evaluation_run(
                run_id=UUID(evaluation_run_id),
                status="completed",
                security_findings_count=redteam_response.failed_tests,
                artifact_path=artifact_path,
            )

            # findings/category_summary를 task result에 포함하여
            # 프론트엔드에서 S3 재조회 없이 바로 표시할 수 있도록 한다.
            # findings는 수십 건 수준이므로 Celery result에 포함해도 안전하다.
            response_dump = redteam_response.model_dump(mode="json")
            return {
                "evaluation_run_id": evaluation_run_id,
                "status": "completed",
                "artifact_path": artifact_path,
                "total_tests": redteam_response.total_tests,
                "passed_tests": redteam_response.passed_tests,
                "failed_tests": redteam_response.failed_tests,
                "execution_time_ms": response_dump.get("execution_time_ms", 0.0),
                "system_time_ms": response_dump.get("system_time_ms", 0.0),
                "promptfoo_time_ms": response_dump.get("promptfoo_time_ms", 0.0),
                "generate_time_ms": response_dump.get("generate_time_ms", 0.0),
                "evaluate_time_ms": response_dump.get("evaluate_time_ms", 0.0),
                "findings": response_dump.get("findings", []),
                "category_summary": response_dump.get("category_summary", []),
            }

        except (RedTeamError, EvaluationError):
            # 도메인 에러: 상태 갱신 후 re-raise
            try:
                await service.update_evaluation_run(
                    run_id=UUID(evaluation_run_id),
                    status="failed",
                )
            except Exception:
                logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)
            raise
        except (PromptfooExecutionError, PromptfooTimeoutError):
            # Promptfoo 전용 에러: 상태 갱신 후 원래 예외 유지 re-raise
            try:
                await service.update_evaluation_run(
                    run_id=UUID(evaluation_run_id),
                    status="failed",
                )
            except Exception:
                logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)
            raise
        except (ConnectionError, TimeoutError):
            # 재시도 가능 에러: 상태 갱신 없이 re-raise (Celery autoretry가 재시도)
            logger.warning("redteam_retryable_error_inner", evaluation_run_id=evaluation_run_id)
            raise
        except Exception as e:
            # 예상치 못한 에러: 상태 갱신 후 RedTeamError 래핑
            try:
                await service.update_evaluation_run(
                    run_id=UUID(evaluation_run_id),
                    status="failed",
                )
            except Exception:
                logger.warning("failed_to_update_run_status", evaluation_run_id=evaluation_run_id)
            raise RedTeamError(
                message=f"RED팀 작업 실패: {e}",
                error_code="ASYNC_TASK_FAILED",
                details={"original_error": str(e)},
            ) from e


# PromiseProxy → 실제 task 객체로 resolve.
# Celery의 @app.task 데코레이터는 PromiseProxy를 반환하는데,
# celery_app.tasks[name]과 `is` 비교가 필요한 경우를 위해
# 모듈 레벨에서 실제 task 인스턴스로 재바인딩한다.
run_evaluation = celery_app.tasks[run_evaluation.name]  # type: ignore[assignment]
run_redteam = celery_app.tasks[run_redteam.name]  # type: ignore[assignment]
