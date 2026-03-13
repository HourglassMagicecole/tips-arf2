"""M3 비동기 Celery 작업 — 최적화 실행.

비동기 최적화(run_optimization) Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M3Service.run_optimization()을 호출하는 것만 수행한다.
DB 기록(OptimizationRunRecord 생성/갱신)은 core.tasks.task_db_helpers의 함수에서 관리한다.

데이터 전달 규칙 (fatal_implications #4):
    - 작업 인자로 config JSON, evaluation_run_id, experiment_id 등 설정값만 전달한다.
    - 대용량 데이터는 Worker가 S3에서 직접 로딩한다.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import structlog

from core.exceptions import OptimizationError
from core.schemas.evaluation_result import EvaluationResult, MetricScores
from core.schemas.optimization_result import OptimizationResult, TrialResult
from core.tasks.celery_app import celery_app
from core.tasks.task_db_helpers import (
    create_optimization_run,
    get_evaluation_run_aggregate_metrics,
    update_optimization_run,
)
from core.tasks.worker_deps import init_m3_worker_deps

logger = structlog.get_logger(__name__)


def _build_run_scoped_config_json(config_json: dict, optimization_run_id: str) -> dict:
    """최적화 실행마다 고유한 project_dir를 사용하도록 config를 복제한다."""
    scoped_config = dict(config_json)
    project_dir = str(scoped_config.get("project_dir", "")).strip()
    if project_dir:
        scoped_config["project_dir"] = str(Path(project_dir) / optimization_run_id)
    return scoped_config


def _average_metric_score(metrics: dict[str, float], metric_names: list[str]) -> float:
    """지정한 메트릭 집합 평균 점수를 계산한다."""
    if not metric_names:
        return 0.0
    scores = [float(metrics[name]) for name in metric_names if name in metrics]
    if not scores:
        return 0.0
    return sum(scores) / len(scores)


def _select_best_trial(trials: list[TrialResult], objective_metrics: list[str]) -> TrialResult | None:
    """목표 메트릭 평균이 가장 높은 Trial을 선택한다."""
    if not trials:
        return None
    return max(trials, key=lambda trial: _average_metric_score(trial.metrics, objective_metrics))


def _rebuild_feedback_from_best_trial(deps: dict, best_trial: TrialResult) -> tuple[list, list]:
    """재평가 후 선택된 Trial 메트릭으로 feedback 데이터를 다시 생성한다."""
    service = deps["service"]
    evaluation_result = EvaluationResult(
        testcase_id=uuid4(),
        actual_output="",
        metrics=MetricScores(**best_trial.metrics),
        pass_status=True,
        latency_ms=0.0,
    )
    return service.analyze_targets([evaluation_result])


async def _reevaluate_trials_with_m2(
    *,
    deps: dict,
    result: OptimizationResult,
    objective_metrics: list[str],
) -> OptimizationResult:
    """AutoRAG Trial 결과를 M2 방식으로 다시 평가해 결과를 갱신한다.

    빈 메트릭 리스트가 전달되면 평가 없이 결과 사본을 반환한다.
    호출자(_async_execute_optimization)에서 빈 메트릭은 사전 검증하므로
    이 경로는 방어적 처리이다.
    """
    if len(objective_metrics) == 0:
        # 방어적 처리: 빈 메트릭이면 평가 수행 불가, 결과 사본 반환
        return result.model_copy()

    session_factory = deps["session_factory"]
    autorag_adapter = deps["autorag_adapter"]
    evaluator_factory = deps.get("m2_evaluator_factory")
    if evaluator_factory is None:
        raise OptimizationError(
            message="M2 재평가 의존성이 초기화되지 않았습니다.",
            error_code="M2_EVALUATOR_FACTORY_MISSING",
            details={"objective_metrics": objective_metrics},
        )

    reevaluated_trials: list[TrialResult] = []
    async with session_factory() as session:
        evaluator = evaluator_factory(session)
        for trial in result.trials:
            if not trial.project_dir or trial.local_trial_id is None:
                raise OptimizationError(
                    message="M2 재평가에 필요한 Trial 경로 정보가 없습니다.",
                    error_code="TRIAL_REEVALUATION_PATH_MISSING",
                    details={
                        "trial_id": trial.trial_id,
                        "project_dir": trial.project_dir,
                        "local_trial_id": trial.local_trial_id,
                    },
                )

            batch = autorag_adapter.extract_trial_evaluation_batch(trial.project_dir, trial.local_trial_id)
            evaluation_response = await evaluator.run_evaluation_with_outputs(
                test_cases=batch.test_cases,
                metric_names=objective_metrics,
                actual_outputs=batch.actual_outputs,
                retrieved_contexts=batch.retrieved_contexts,
            )
            metric_scores = evaluation_response.metric_scores.model_dump(exclude_none=True)
            reevaluated_trials.append(
                trial.model_copy(
                    update={
                        "metrics": metric_scores,
                    }
                )
            )

    best_trial = _select_best_trial(reevaluated_trials, objective_metrics)
    if best_trial is None:
        raise OptimizationError(
            message="M2 재평가 후 유효한 Trial 결과가 없습니다.",
            error_code="NO_REEVALUATED_TRIALS",
            details={"objective_metrics": objective_metrics},
        )
    weak_points, suggested_testcases = _rebuild_feedback_from_best_trial(deps, best_trial)

    return result.model_copy(
        update={
            "trials": reevaluated_trials,
            "best_trial_id": best_trial.trial_id,
            "best_config": best_trial.config,
            # trial별 재선정 뒤에는 기존 AutoRAG node 비교 정보가 다른 best 조합과 어긋날 수 있어 비운다.
            "candidate_comparisons": [],
            "weak_points": weak_points,
            "suggested_testcases": suggested_testcases,
        }
    )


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
            deps = init_m3_worker_deps()
            asyncio.run(update_optimization_run(deps["session_factory"], optimization_run_id, status="failed"))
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
    evaluation_run_id: str | None,
    experiment_id: str,
    objective_metrics: list[str] | None = None,
) -> dict:
    """M3 최적화 실행 Celery 작업.

    Args:
        self: Celery task 인스턴스 (bind=True).
        config_json: PipelineConfigRequest 직렬화 dict.
        evaluation_run_id: 기반 평가 실행 UUID (str) 또는 None.
        experiment_id: 실험 UUID (str).
        objective_metrics: 목표 메트릭 목록 (list[str] | None).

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
        result = asyncio.run(
            _async_execute_optimization(
                self,
                config_json,
                evaluation_run_id,
                experiment_id,
                objective_metrics=objective_metrics,
            )
        )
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


async def _async_execute_optimization(
    task_self,
    config_json,
    evaluation_run_id,
    experiment_id,
    objective_metrics=None,
):
    """비동기 최적화 실행 로직 (Celery task에서 asyncio.run()으로 단일 호출).

    DB 기록의 유일한 호출자이다. M3Service.run_optimization()은 순수 최적화
    로직만 반환하고, 이 헬퍼가 DB 생성/갱신/보상을 관리한다.
    """
    import json
    import time

    from modules.m3.schemas import PipelineConfigRequest

    # 1. Worker DI 초기화
    deps = init_m3_worker_deps()
    service = deps["service"]
    session_factory = deps["session_factory"]
    storage_adapter = deps["storage_adapter"]
    task_self.update_state(
        state="PROGRESS",
        meta={"step": "deps_ready", "completed": 1, "total": 5},
    )

    # 2. PipelineConfigRequest 역직렬화
    request_config = PipelineConfigRequest(**config_json)
    service.validate_optimization_request(request_config, objective_metrics)

    # 3. DB: OptimizationRunRecord 생성 (status="running")
    optimization_run_id = await create_optimization_run(session_factory, experiment_id, evaluation_run_id)
    await update_optimization_run(session_factory, optimization_run_id, status="running")
    run_config_json = _build_run_scoped_config_json(config_json, optimization_run_id)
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
            config_request=PipelineConfigRequest(**run_config_json),
            evaluation_run_id=evaluation_run_id,
            experiment_id=experiment_id,
        )
        # RAGAS 평가는 항상 수행 (objective_metric 유무 무관)
        ragas_metrics = config_json.get("metrics", [])
        if not ragas_metrics:
            raise OptimizationError(
                message="RAGAS 평가 메트릭이 비어있습니다. config의 metrics를 확인해주세요.",
                error_code="EMPTY_RAGAS_METRICS",
                details={"config_metrics": ragas_metrics},
            )
        result = await _reevaluate_trials_with_m2(
            deps=deps,
            result=result,
            objective_metrics=ragas_metrics,
        )
        # best Trial 선정: objective_metrics 지정 시 해당 메트릭들, 미지정 시 전체 메트릭 평균
        if objective_metrics:
            best_trial_candidate = _select_best_trial(result.trials, objective_metrics)
        else:
            best_trial_candidate = _select_best_trial(result.trials, ragas_metrics)
        if best_trial_candidate is not None:
            result = result.model_copy(
                update={
                    "best_trial_id": best_trial_candidate.trial_id,
                    "best_config": best_trial_candidate.config,
                }
            )

        baseline_metrics = None
        selected_metrics = objective_metrics if objective_metrics else ragas_metrics
        if evaluation_run_id and selected_metrics:
            baseline_metrics = await get_evaluation_run_aggregate_metrics(session_factory, evaluation_run_id)

        if result.best_trial_id is not None:
            best_trial = next((trial for trial in result.trials if trial.trial_id == result.best_trial_id), None)
        else:
            best_trial = None
        if best_trial is not None:
            improvement_summary = service.calculate_improvement_summary(
                best_trial_metrics=best_trial.metrics,
                selected_metrics=selected_metrics or request_config.metrics,
                baseline_metrics=baseline_metrics,
                all_trials=result.trials if baseline_metrics is None else None,
                fallback_improvement_rate=result.improvement_rate,
            )
            result = result.model_copy(
                update={
                    "improvement_rate": improvement_summary["improvement_rate"],
                    "improvement_basis": improvement_summary["improvement_basis"],
                    "baseline_score": improvement_summary["baseline_score"],
                    "optimized_score": improvement_summary["optimized_score"],
                    "improvement_metric_names": improvement_summary["improvement_metric_names"],
                }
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
        await update_optimization_run(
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
            await update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise
    except (ConnectionError, TimeoutError):
        # 재시도 가능 에러: 상태 갱신 없이 re-raise
        logger.warning("optimization_retryable_error_inner", optimization_run_id=optimization_run_id)
        raise
    except Exception as e:
        try:
            await update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise OptimizationError(
            message=f"최적화 작업 실패: {e}",
            error_code="ASYNC_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e
