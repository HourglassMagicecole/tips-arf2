"""M3 비동기 Celery 작업 — 최적화 실행.

비동기 최적화(run_optimization) Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M3Service를 호출하는 것만 수행한다.
DB 기록(OptimizationRunRecord 생성/갱신)은 core.tasks.task_db_helpers의 함수에서 관리한다.

병렬 실행 전략:
    - 조합이 2개 이상이면 Celery chord(group + callback)로 병렬 실행.
    - m3.optimize → self.replace(chord) → m3.run_combination × N → m3.finalize_optimization
    - 조합이 1개면 chord 오버헤드 없이 직접 실행.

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
    task_self=None,
    optimization_run_id: str | None = None,
) -> OptimizationResult:
    """AutoRAG Trial 결과를 M2 방식으로 다시 평가해 결과를 갱신한다.

    빈 메트릭 리스트가 전달되면 평가 없이 결과 사본을 반환한다.
    호출자(_async_execute_optimization)에서 빈 메트릭은 사전 검증하므로
    이 경로는 방어적 처리이다.

    task_self와 optimization_run_id가 전달되면 Trial별 진행 상태를
    Celery update_state로 보고한다.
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

    import time

    total_trials = len(result.trials)
    reevaluated_trials: list[TrialResult] = []
    async with session_factory() as session:
        evaluator = evaluator_factory(session)
        for idx, trial in enumerate(result.trials):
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

            # Trial별 RAGAS 평가 시작 상태 보고
            if task_self is not None:
                task_self.update_state(
                    state="PROGRESS",
                    meta={
                        "step": "ragas_evaluating",
                        "optimization_run_id": optimization_run_id,
                        "ragas_current_trial": idx,
                        "ragas_total_trials": total_trials,
                    },
                )

            ragas_start = time.perf_counter()
            batch = autorag_adapter.extract_trial_evaluation_batch(trial.project_dir, trial.local_trial_id)
            evaluation_response = await evaluator.run_evaluation_with_outputs(
                test_cases=batch.test_cases,
                metric_names=objective_metrics,
                actual_outputs=batch.actual_outputs,
                retrieved_contexts=batch.retrieved_contexts,
            )
            ragas_elapsed = time.perf_counter() - ragas_start
            metric_scores = evaluation_response.metric_scores.model_dump(exclude_none=True)
            reevaluated_trials.append(
                trial.model_copy(
                    update={
                        "metrics": metric_scores,
                        "ragas_duration_seconds": round(ragas_elapsed, 1),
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
# Celery task: run_combination (단일 조합 실행)
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m3.run_combination",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_combination(
    self,
    combo_config_json: dict,
    combo_index: int,
) -> dict:
    """단일 조합 AutoRAG 최적화 실행 Celery 작업.

    chord의 group 내에서 병렬 실행된다. 결과를 JSON-serializable dict로 반환한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        combo_config_json: PipelineConfigRequest 직렬화 dict (단일 조합).
        combo_index: 조합 인덱스 (로깅용).

    Returns:
        dict: {"trials": [...], "combo_result": {...}} — OptimizationResult 직렬화.
              실패 시 {"trials": [], "combo_result": None, "error": str}.
    """
    import time as _time

    from core.tasks.timing import get_task_runtime_seconds
    from modules.m3.schemas import PipelineConfigRequest

    self.update_state(
        state="PROGRESS",
        meta={"step": "running_combination", "combo_index": combo_index},
    )

    try:
        deps = init_m3_worker_deps()
        service = deps["service"]
        combo_request = PipelineConfigRequest(**combo_config_json)

        autorag_start = _time.perf_counter()
        combo_result = service.run_single_combination(combo_request)
        autorag_elapsed = _time.perf_counter() - autorag_start

        # hotfix_20260415_m3_duration: trial.duration_seconds = Celery task runtime 전체.
        # signal 기반이므로 Celery 로그 "succeeded in Xs"와 ±1ms 내 일치.
        # 의미: "Trial 전체 실행 시간 (Celery task received~succeeded 구간)".
        _task_id = getattr(getattr(self, "request", None), "id", None)
        _task_runtime_s = get_task_runtime_seconds(_task_id)

        # signal 발화 시: Celery runtime 전체로 duration_seconds 교체.
        # signal 미발화 시(동기/테스트): AutoRAG adapter가 파싱한 원래 duration_seconds 유지.
        if _task_runtime_s is not None:
            updated_trials = [
                t.model_copy(update={"duration_seconds": round(_task_runtime_s, 1)}) for t in combo_result.trials
            ]
            combo_result = combo_result.model_copy(update={"trials": updated_trials})

        logger.info(
            "combination_completed",
            combo_index=combo_index,
            trial_count=len(combo_result.trials),
            autorag_elapsed=round(autorag_elapsed, 1),
            task_elapsed=round(_task_runtime_s or 0.0, 1),
        )

        return {
            "trials": [t.model_dump(mode="json") for t in combo_result.trials],
            "combo_result": combo_result.model_dump(mode="json"),
            "error": None,
            "task_elapsed_seconds": round(
                _task_runtime_s if _task_runtime_s is not None else (_time.perf_counter() - autorag_start),
                1,
            ),
        }

    except OptimizationError as e:
        logger.warning(
            "combination_execution_failed",
            combo_index=combo_index,
            error_code=e.error_code,
            error_message=e.message,
        )
        return {
            "trials": [],
            "combo_result": None,
            "error": f"{e.error_code}: {e.message}",
        }
    except Exception as e:
        logger.warning(
            "combination_execution_unexpected_error",
            combo_index=combo_index,
            error=str(e),
        )
        return {
            "trials": [],
            "combo_result": None,
            "error": str(e),
        }


# PromiseProxy 재바인딩 (테스트에서 celery_app.tasks[name] 접근용)
run_combination = celery_app.tasks[run_combination.name]  # type: ignore[assignment]


# ==============================================================================
# Celery task: finalize_optimization (chord 콜백)
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m3.finalize_optimization",
    base=_M3TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def finalize_optimization(
    self,
    combination_results: list[dict],
    optimization_run_id: str,
    config_json: dict,
    evaluation_run_id: str | None,
    experiment_id: str,
    objective_metrics: list[str] | None = None,
) -> dict:
    """chord 콜백: 병렬 조합 결과를 병합하고 M2 재평가 + DB/S3 저장.

    group(run_combination × N)의 결과 리스트가 첫 번째 인자로 전달된다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        combination_results: run_combination 결과 dict 리스트 (chord가 자동 전달).
        optimization_run_id: 최적화 실행 ID (setup에서 생성).
        config_json: 원본 PipelineConfigRequest 직렬화 dict.
        evaluation_run_id: 기반 평가 실행 UUID (str) 또는 None.
        experiment_id: 실험 UUID (str).
        objective_metrics: 목표 메트릭 목록 (list[str] | None).

    Returns:
        dict: 최적화 결과 요약.

    Raises:
        OptimizationError: 모든 조합 실패 또는 후처리 실패 시.
    """
    # optimization_run_id를 task meta에 저장 (on_failure 보상에서 참조)
    self.update_state(
        state="PROGRESS",
        meta={
            "step": "finalizing",
            "optimization_run_id": optimization_run_id,
        },
    )

    try:
        result = asyncio.run(
            _async_finalize_optimization(
                self,
                combination_results,
                optimization_run_id,
                config_json,
                evaluation_run_id,
                experiment_id,
                objective_metrics=objective_metrics,
            )
        )
        return result
    except (ConnectionError, TimeoutError):
        logger.warning(
            "finalize_retryable_error",
            optimization_run_id=optimization_run_id,
        )
        raise
    except OptimizationError:
        logger.error(
            "finalize_optimization_failed",
            optimization_run_id=optimization_run_id,
        )
        raise
    except Exception as e:
        logger.error(
            "finalize_optimization_unexpected_error",
            optimization_run_id=optimization_run_id,
            error=str(e),
        )
        raise OptimizationError(
            message=f"최적화 완료 처리 실패: {e}",
            error_code="FINALIZE_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


# PromiseProxy 재바인딩
finalize_optimization = celery_app.tasks[finalize_optimization.name]  # type: ignore[assignment]


async def _async_finalize_optimization(
    task_self,
    combination_results: list[dict],
    optimization_run_id: str,
    config_json: dict,
    evaluation_run_id: str | None,
    experiment_id: str,
    objective_metrics: list[str] | None = None,
) -> dict:
    """chord 콜백의 비동기 실행 로직.

    조합 결과를 병합하고, M2 재평가, best trial 선정, S3/DB 저장을 수행한다.
    """
    import json
    import time

    from modules.m3.schemas import PipelineConfigRequest
    from modules.m3.service import M3Service

    # 1. Worker DI 초기화
    deps = init_m3_worker_deps()
    service = deps["service"]
    session_factory = deps["session_factory"]
    storage_adapter = deps["storage_adapter"]

    request_config = PipelineConfigRequest(**config_json)

    try:
        sys_start = time.perf_counter()

        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "merging_results",
                "optimization_run_id": optimization_run_id,
            },
        )

        # 2. 조합 결과에서 성공한 것만 OptimizationResult로 복원
        successful_results: list[OptimizationResult] = []
        for combo_dict in combination_results:
            if combo_dict.get("combo_result") is not None:
                successful_results.append(OptimizationResult(**combo_dict["combo_result"]))

        # 3. trial 병합
        all_trials, first_result = M3Service.merge_combination_results(successful_results)

        if not all_trials:
            raise OptimizationError(
                message="모든 모듈 조합 실행이 실패했습니다.",
                error_code="ALL_COMBINATIONS_FAILED",
                details={"combination_count": len(combination_results)},
            )

        objective_metric_names = service._resolve_objective_metric_names(config_json.get("metrics"))
        best_trial = service._select_best_trial(
            all_trials,
            objective_metric_names=objective_metric_names,
            fallback_best_trial_id=0,
        )

        result = OptimizationResult(
            evaluation_id=first_result.evaluation_id if first_result else uuid4(),
            best_config=best_trial.config,
            improvement_rate=0.0,
            trials=all_trials,
            weak_points=first_result.weak_points if first_result else [],
            suggested_testcases=first_result.suggested_testcases if first_result else [],
            total_trials=len(all_trials),
            best_trial_id=best_trial.trial_id,
            candidate_comparisons=first_result.candidate_comparisons if first_result else [],
        )

        # 4. M2 재평가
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
            task_self=task_self,
            optimization_run_id=optimization_run_id,
        )

        # 5. best Trial 선정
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

        # 6. improvement 계산
        baseline_metrics = None
        selected_metrics = objective_metrics if objective_metrics else ragas_metrics
        if evaluation_run_id and selected_metrics:
            baseline_metrics = await get_evaluation_run_aggregate_metrics(session_factory, evaluation_run_id)

        if result.best_trial_id is not None:
            best_trial = next((t for t in result.trials if t.trial_id == result.best_trial_id), None)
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
                    "improvement_best_metric": improvement_summary.get("improvement_best_metric"),
                    "per_metric_improvements": improvement_summary.get("per_metric_improvements", []),
                    "baseline_score": improvement_summary["baseline_score"],
                    "optimized_score": improvement_summary["optimized_score"],
                    "improvement_metric_names": improvement_summary["improvement_metric_names"],
                }
            )

        sys_elapsed = time.perf_counter() - sys_start

        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "saving",
                "optimization_run_id": optimization_run_id,
                "total_trials": result.total_trials,
            },
        )

        # 7. S3 저장
        artifact_path = f"optimizations/{optimization_run_id}/result.json"
        result_json = json.dumps(result.model_dump(mode="json"), ensure_ascii=False).encode("utf-8")
        storage_adapter.upload(storage_adapter.default_bucket, artifact_path, result_json)

        # 8. DB 갱신: completed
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
        try:
            await update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise
    except (ConnectionError, TimeoutError):
        logger.warning("finalize_retryable_error_inner", optimization_run_id=optimization_run_id)
        raise
    except Exception as e:
        try:
            await update_optimization_run(session_factory, optimization_run_id, status="failed")
        except Exception:
            logger.warning("failed_to_update_run_status", optimization_run_id=optimization_run_id)
        raise OptimizationError(
            message=f"최적화 완료 처리 실패: {e}",
            error_code="FINALIZE_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


# ==============================================================================
# Celery task: run_optimization (오케스트레이터)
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

    조합이 2개 이상이면 chord(group(run_combination × N), finalize)로
    병렬 실행한다. 1개면 직접 실행한다.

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
            _async_setup_and_maybe_dispatch(
                self,
                config_json,
                evaluation_run_id,
                experiment_id,
                objective_metrics=objective_metrics,
            )
        )
        # chord 병렬 실행 경로: async에서 chord 데이터를 반환하고,
        # self.replace()는 여기서 호출한다 (Ignore 예외가 Celery에 직접 전파되도록).
        if isinstance(result, dict) and result.get("_chord_dispatch"):
            from celery import chord, group

            combo_group = group(
                run_combination.s(combo_json, idx) for idx, combo_json in enumerate(result["combo_configs"])
            )
            callback = finalize_optimization.s(
                optimization_run_id=result["optimization_run_id"],
                config_json=config_json,
                evaluation_run_id=evaluation_run_id,
                experiment_id=experiment_id,
                objective_metrics=objective_metrics,
            )
            raise self.replace(chord(combo_group, callback))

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
    except BaseException as e:
        # celery.exceptions.Ignore (self.replace()가 발생시킴) 등
        # Celery 내부 예외는 그대로 전파해야 한다.
        from celery.exceptions import Ignore, Reject, Retry

        if isinstance(e, (Ignore, Reject, Retry, KeyboardInterrupt, SystemExit)):
            raise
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
# _async_execute_optimization 헬퍼 (오케스트레이터)
# ==============================================================================


async def _async_setup_and_maybe_dispatch(
    task_self,
    config_json,
    evaluation_run_id,
    experiment_id,
    objective_metrics=None,
):
    """비동기 최적화 설정 + 실행 로직.

    조합이 2개 이상이면 chord dispatch 데이터를 반환한다 (실제 self.replace()는
    호출자인 run_optimization에서 수행 — Ignore 예외가 Celery에 직접 전파되도록).
    조합이 1개면 직접 실행하고 결과를 반환한다.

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

    # 4. 조합 목록 빌드
    run_config = PipelineConfigRequest(**run_config_json)
    combination_requests = service.build_combination_requests(run_config)

    # 5. 조합이 2개 이상이면 chord dispatch 데이터를 반환
    #    (self.replace()는 호출자에서 실행 — asyncio 밖에서 Ignore가 전파되어야 함)
    if len(combination_requests) >= 2:
        logger.info(
            "dispatching_parallel_combinations",
            optimization_run_id=optimization_run_id,
            combination_count=len(combination_requests),
        )
        return {
            "_chord_dispatch": True,
            "optimization_run_id": optimization_run_id,
            "combo_configs": [combo.model_dump(mode="json") for combo in combination_requests],
        }

    # 6. 조합이 1개면 기존처럼 직접 실행 (chord 오버헤드 없음)
    try:
        sys_start = time.perf_counter()
        task_self.update_state(
            state="PROGRESS",
            meta={
                "step": "autorag_running",
                "optimization_run_id": optimization_run_id,
            },
        )
        autorag_start = time.perf_counter()
        result = service.run_optimization(
            config_request=run_config,
            evaluation_run_id=evaluation_run_id,
            experiment_id=experiment_id,
        )
        autorag_elapsed = time.perf_counter() - autorag_start

        # AutoRAG 내부 duration_seconds를 실제 subprocess 소요 시간으로 교체
        updated_trials = [t.model_copy(update={"duration_seconds": round(autorag_elapsed, 1)}) for t in result.trials]
        result = result.model_copy(update={"trials": updated_trials})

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
            task_self=task_self,
            optimization_run_id=optimization_run_id,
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
                    "improvement_best_metric": improvement_summary.get("improvement_best_metric"),
                    "per_metric_improvements": improvement_summary.get("per_metric_improvements", []),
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


# ==============================================================================
# LLM 트랙 (PLAN_m3-kolas-stage3.md Task E)
#
# 조합은 chain(직렬)으로 돈다 — 조합들이 test-agent 하나의 전역 설정을 공유하므로
# 병렬(chord)로 돌리면 설정을 서로 덮어쓴다. 3분 시계는 조합 task의
# received~succeeded (PLAN_m3-kolas-redesign.md §6).
# ==============================================================================


def _select_best_llm_trial(trials: list[dict]) -> dict | None:
    """완료된 조합 중 통과 최다를 고른다. 동률이면 낮은 combo_index — 재현 가능해야 한다."""
    # 기본 조합(운영 구성 그대로)은 제외 — 기본이 1등이면 "개선된 조합 없음"이 정직한 결과다 (PLAN §13)
    completed = [
        t
        for t in trials
        if t.get("status") == "completed"
        and t.get("pass_count") is not None
        and not (t.get("combo_config") or {}).get("baseline")
    ]
    if not completed:
        return None
    return max(completed, key=lambda t: (t["pass_count"], -t["combo_index"]))


_AGENT_BASELINE_KEYS = (
    "system_prompt",
    "model",
    "reasoning_effort",
    "verbosity",
    "security_mode",
    # 검색 설정 (PLAN §13). 옛 test-agent는 안 돌려주므로 None으로 남는다
    "top_k",
    "chunk_size",
    "chunk_overlap",
    "chunk_count",
    "embedding_model",
    "document_paths",
)


def snapshot_agent_baseline(agent_client) -> dict:
    """판 시작 전 test-agent 운영 구성(/status)을 박제한다 — 판이 조합마다 갈아끼우므로
    끝난 뒤 이 값으로 되돌려야 평가 대상이 오염된 채 남지 않는다."""
    status = agent_client.status()
    return {k: status.get(k) for k in _AGENT_BASELINE_KEYS}


def restore_agent_baseline(agent_client, baseline: dict | None) -> bool:
    """finalize에서 호출 — 박제된 기준 구성으로 test-agent를 되돌린다. 없으면 건너뛴다."""
    from modules.m3.llm_track_runner import retrieval_configure_kwargs

    if not baseline or not baseline.get("system_prompt"):
        return False
    agent_client.configure(
        baseline["system_prompt"],
        security_mode=baseline.get("security_mode"),
        model=baseline.get("model"),
        reasoning_effort=baseline.get("reasoning_effort") or "",
        verbosity=baseline.get("verbosity") or "",
        # 마지막 조합이 chunk_size를 바꿨으면 재인덱싱까지 되돌린다
        **retrieval_configure_kwargs(agent_client, top_k=baseline.get("top_k"), chunk_size=baseline.get("chunk_size")),
    )
    return True


def _build_llm_chain(optimization_run_id: str, combos_json: list[dict]):
    """조합 직렬 체인 + finalize. 전부 si(불변 서명) — 이전 결과가 인자로 흘러들지 않게."""
    from celery import chain

    signatures = [
        run_llm_combination.si(optimization_run_id, combo_json, combo_json["combo_index"]) for combo_json in combos_json
    ]
    return chain(*signatures, finalize_llm.si(optimization_run_id))


@celery_app.task(
    bind=True,
    name="m3.llm_optimize",
    base=_M3TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def llm_optimize(self, config_json: dict, experiment_id: str) -> dict:
    """LLM 트랙 판 시작 — 검증, 시험 조건 박제, 조합 직렬 체인 발행."""
    from core.adapters.kolas_judge import KOLAS_GRADER_EFFORT, KOLAS_GRADER_MODEL
    from core.tasks.task_db_helpers import (
        create_llm_optimization_run,
        load_kolas_scenarios_flat,
    )
    from modules.m3.llm_track import LLMTrackConfig, expand_combinations, validate_config

    deps = init_m3_worker_deps()
    config = LLMTrackConfig(**config_json)
    validate_config(config, grader_model=KOLAS_GRADER_MODEL)
    # 판이 test-agent를 갈아끼우기 전에 운영 구성을 박제 — finalize가 이 값으로 복원하고,
    # 기본 조합(baseline_repeats)이 이 구성 그대로 판의 맨 앞에 선다 (PLAN §13)
    agent_baseline = snapshot_agent_baseline(deps["test_agent_client_factory"]())
    combos = expand_combinations(config, baseline=agent_baseline)

    # DB 작업은 task당 asyncio.run 1회로 묶는다 — 풀 커넥션이 이전 루프에 묶여
    # 두 번째 run에서 RuntimeError가 난다 (2026-09-01 스모크 실측)
    async def _setup() -> tuple[str, int]:
        scenarios = await load_kolas_scenarios_flat(deps["session_factory"], config.dataset_id)
        if not scenarios:
            raise OptimizationError(
                message=f"데이터셋에 시나리오가 없습니다: {config.dataset_id}",
                error_code="KOLAS_LLM_NO_SCENARIOS",
                details={"dataset_id": config.dataset_id},
            )
        # 시험 조건 박제 — 탐색 공간 + 채점기 + 데이터 출처. 이후 불변 (PLAN §8)
        frozen_config = {
            **config.model_dump(),
            "grader": {"model": KOLAS_GRADER_MODEL, "reasoning_effort": KOLAS_GRADER_EFFORT},
            "scenario_count": len(scenarios),
            "combo_count": len(combos),
            "agent_baseline": agent_baseline,
        }
        run_id = await create_llm_optimization_run(
            deps["session_factory"],
            experiment_id=experiment_id,
            category=config.category,
            config_json=frozen_config,
        )
        await update_optimization_run(
            deps["session_factory"],
            run_id,
            status="running",
            total_trials=len(combos),
        )
        return run_id, len(scenarios)

    optimization_run_id, scenario_count = asyncio.run(_setup())
    self.update_state(
        state="PROGRESS",
        meta={"step": "llm_chain_dispatch", "optimization_run_id": optimization_run_id, "combos": len(combos)},
    )

    logger.info(
        "m3_llm_optimize_dispatch",
        optimization_run_id=optimization_run_id,
        category=config.category,
        combos=len(combos),
        scenarios=scenario_count,
    )
    raise self.replace(_build_llm_chain(optimization_run_id, [c.model_dump() for c in combos]))


@celery_app.task(
    bind=True,
    name="m3.run_llm_combination",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_llm_combination(self, optimization_run_id: str, combo_json: dict, combo_index: int) -> dict:
    """조합 1건 시험 — 적용→수집→채점→저장. 이 task의 시간이 3분 시계다.

    조합 하나의 실패는 체인을 끊지 않는다 — 실패 행을 남기고 다음 조합으로 넘어간다.
    판 전체가 조합 하나 때문에 버려지면 탐색이 처음부터 다시다.
    """
    from core.tasks.task_db_helpers import (
        get_optimization_run_config,
        load_kolas_scenarios_flat,
        save_llm_trial,
    )
    from core.tasks.timing import get_task_runtime_seconds
    from modules.m3.llm_track import LLMCandidate
    from modules.m3.llm_track_runner import run_candidate

    self.update_state(
        state="PROGRESS",
        meta={"step": "llm_combination", "optimization_run_id": optimization_run_id, "combo_index": combo_index},
    )
    deps = init_m3_worker_deps()
    candidate = LLMCandidate(**combo_json)
    task_id = getattr(getattr(self, "request", None), "id", None)

    # DB 작업은 task당 asyncio.run 1회 — run_candidate(동기·스레드풀)는 to_thread로 감싼다
    async def _run() -> dict:
        try:
            frozen = await get_optimization_run_config(deps["session_factory"], optimization_run_id)
            scenarios = await load_kolas_scenarios_flat(deps["session_factory"], frozen["dataset_id"])
            result = await asyncio.to_thread(
                run_candidate,
                candidate,
                scenarios,
                agent_client=deps["test_agent_client_factory"](),
                judge_factory=deps["kolas_judge_factory"],
                resolve_assertion=deps["resolve_assertion"],
                security_mode=frozen.get("security_mode"),
                optimization_run_id=optimization_run_id,
            )
            duration = get_task_runtime_seconds(task_id)
            await save_llm_trial(
                deps["session_factory"],
                optimization_run_id,
                combo_index=combo_index,
                combo_config=combo_json,
                status="completed",
                pass_count=result.pass_count,
                fail_count=result.fail_count,
                duration_seconds=duration,
                verdicts=result.verdicts,
            )
            return {"combo_index": combo_index, "pass_count": result.pass_count, "fail_count": result.fail_count}
        except OptimizationError as e:
            logger.warning(
                "m3_llm_combination_failed",
                optimization_run_id=optimization_run_id,
                combo_index=combo_index,
                error_code=e.error_code,
            )
            await save_llm_trial(
                deps["session_factory"],
                optimization_run_id,
                combo_index=combo_index,
                combo_config=combo_json,
                status="failed",
                error_message=f"{e.error_code}: {e.message}",
                duration_seconds=get_task_runtime_seconds(task_id),
            )
            return {"combo_index": combo_index, "error": e.error_code}

    return asyncio.run(_run())


@celery_app.task(
    bind=True,
    name="m3.finalize_llm",
    base=_M3TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def finalize_llm(self, optimization_run_id: str) -> dict:
    """판 마감 — best 선발, 속도 판정, OptimizationRun 갱신."""
    from core.tasks.task_db_helpers import load_llm_trials, update_optimization_run_kolas
    from modules.m3.kolas_metrics import summarize_speed

    deps = init_m3_worker_deps()

    # DB 작업은 task당 asyncio.run 1회 (풀 커넥션의 루프 귀속 문제)
    async def _finalize() -> tuple[dict | None, dict | None, list[dict], dict | None]:
        from uuid import UUID

        from core.models.optimization_run import OptimizationRunRecord

        async with deps["session_factory"]() as session:
            run = await session.get(OptimizationRunRecord, UUID(optimization_run_id))
            baseline = ((run.config_json or {}) if run else {}).get("agent_baseline")

        trials = await load_llm_trials(deps["session_factory"], optimization_run_id)
        best = _select_best_llm_trial(trials)
        if best is None:
            await update_optimization_run(deps["session_factory"], optimization_run_id, status="failed")
            return None, None, trials, baseline

        durations = [t["duration_seconds"] for t in trials if t.get("duration_seconds") is not None]
        speed = summarize_speed(durations) if durations else None
        await update_optimization_run(
            deps["session_factory"],
            optimization_run_id,
            status="completed",
            best_trial_id=best["combo_index"],
            best_config=best["combo_config"],
            total_trials=len(trials),
        )
        if speed is not None:
            await update_optimization_run_kolas(
                deps["session_factory"],
                optimization_run_id,
                avg_trial_seconds=speed["avg_trial_seconds"],
                meets_speed_target=speed["meets_speed_target"],
            )
        return best, speed, trials, baseline

    best, speed, _trials, baseline = asyncio.run(_finalize())

    # 평가 대상 복원 — 마지막 조합의 변형이 test-agent에 남지 않도록. 실패해도 판 결과는 유지하되 크게 남긴다
    try:
        restored = restore_agent_baseline(deps["test_agent_client_factory"](), baseline)
        logger.info("m3_agent_baseline_restored", optimization_run_id=optimization_run_id, restored=restored)
    except Exception as e:  # noqa: BLE001
        logger.error("m3_agent_baseline_restore_failed", optimization_run_id=optimization_run_id, error=str(e))

    if best is None:
        return {"optimization_run_id": optimization_run_id, "status": "failed", "reason": "no_completed_trials"}

    logger.info(
        "m3_finalize_llm_success",
        optimization_run_id=optimization_run_id,
        best_combo=best["combo_index"],
        best_pass=best["pass_count"],
        avg_trial_seconds=(speed or {}).get("avg_trial_seconds"),
    )
    return {
        "optimization_run_id": optimization_run_id,
        "status": "completed",
        "best_combo_index": best["combo_index"],
        "best_pass_count": best["pass_count"],
        "avg_trial_seconds": (speed or {}).get("avg_trial_seconds"),
        "meets_speed_target": (speed or {}).get("meets_speed_target"),
    }


# ==============================================================================
# RAG 판 (PLAN_m3-kolas-stage4.md Task C)
#
# 조합마다 AutoRAG를 실행해 생성 답변을 뽑고 terra(judge_answers)로 채점한다.
# 조합은 chain 직렬 — 같은 project_dir(run 스코프)을 공유하므로 병렬이면 충돌한다.
# 마감은 m3.finalize_llm 재사용 (트랙 무관: trials→best(pass_count)→속도 판정).
# ==============================================================================


def build_rerun_chain(optimization_run_id: str, track: str, failed_trials: list[dict]):
    """실패 조합만 같은 combo_config·combo_index로 다시 돌리고 finalize로 best·속도를 다시 낸다 (SPEC_m1-judge-refusal §M3).

    채점기 거부(cyber_policy)는 조합 실패로 남는다 — 필터가 풀린 뒤 이 체인으로 그 조합만 다시 돈다.
    고정 계획 해시는 그대로다(조합 구성이 바뀌지 않는다). 실행 태스크는 트랙별 조합 태스크를 그대로 쓴다.
    """
    from celery import chain

    run_task = run_rag_combination if track == "rag" else run_llm_combination
    signatures = [
        run_task.si(optimization_run_id, t["combo_config"], t["combo_index"])
        for t in sorted(failed_trials, key=lambda t: t["combo_index"])
    ]
    return chain(*signatures, finalize_llm.si(optimization_run_id))


def _build_rag_chain(optimization_run_id: str, combos_json: list[dict]):
    """RAG 조합 직렬 체인 + finalize. 전부 si(불변 서명)."""
    from celery import chain

    signatures = [
        run_rag_combination.si(optimization_run_id, combo_json, index) for index, combo_json in enumerate(combos_json)
    ]
    return chain(*signatures, finalize_llm.si(optimization_run_id))


@celery_app.task(
    bind=True,
    name="m3.rag_optimize",
    base=_M3TaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def rag_optimize(self, config_json: dict, experiment_id: str) -> dict:
    """RAG 판 시작 — KOLAS 데이터 준비·업로드, 시험 조건 박제, 조합 직렬 체인 발행."""
    from uuid import uuid4 as _uuid4

    from core.adapters.kolas_judge import KOLAS_GRADER_EFFORT, KOLAS_GRADER_MODEL
    from core.tasks.task_db_helpers import (
        create_llm_optimization_run,
        load_kolas_scenarios_flat,
    )
    from modules.m3.rag_plan_suggester import baseline_combo, expand_parameter_grid
    from modules.m3.rag_track_data import assign_chunk_combos, build_corpus_rows, build_qa_rows
    from modules.m3.schemas import PipelineConfigRequest

    deps = init_m3_worker_deps()
    # 파라미터 값 목록은 값마다 조합 하나 — 전부 KOLAS 채점기가 판정한다 (PLAN §14, AutoRAG 노드 내 선택에 맡기지 않음)
    pipeline = expand_parameter_grid(PipelineConfigRequest(**config_json["pipeline"]))
    dataset_id = str(config_json["dataset_id"])
    documents_dir = str(config_json.get("documents_dir") or "/app/seed-data/kolas/documents")
    # 검색 손잡이(SPEC_m3-fixed-plans §1): 청크 크기마다 corpus를 따로 만들고, 기준 구성을 N번 반복한다
    chunk_sizes = sorted({int(x) for x in (config_json.get("chunk_sizes") or [500])})
    chunk_overlap = int(config_json.get("chunk_overlap") or 50)
    baseline_repeats = int(config_json.get("baseline_repeats") or 0)

    async def _setup() -> tuple[str, list[dict]]:
        scenarios = await load_kolas_scenarios_flat(deps["session_factory"], dataset_id)
        if not scenarios:
            raise OptimizationError(
                message=f"데이터셋에 시나리오가 없습니다: {dataset_id}",
                error_code="KOLAS_RAG_NO_SCENARIOS",
                details={"dataset_id": dataset_id},
            )

        documents = {path.name: path.read_text(encoding="utf-8") for path in sorted(Path(documents_dir).glob("*.md"))}
        if not documents:
            raise OptimizationError(
                message=f"corpus 문서가 없습니다: {documents_dir}",
                error_code="KOLAS_RAG_NO_CORPUS",
                details={"documents_dir": documents_dir},
            )
        prefix = f"kolas/m3-rag/{_uuid4().hex}"
        chunk_data: dict[int, tuple[str, str, int]] = {}
        for size in chunk_sizes:
            corpus_rows = build_corpus_rows(documents, chunk_size=size, chunk_overlap=chunk_overlap)
            qa_rows = build_qa_rows(scenarios, corpus_rows)
            qa_key, corpus_key = await asyncio.to_thread(
                deps["autorag_adapter"].upload_kolas_rag_data, qa_rows, corpus_rows, prefix=f"{prefix}/c{size}"
            )
            chunk_data[size] = (qa_key, corpus_key, len(corpus_rows))
        first_qa, first_corpus, _ = chunk_data[chunk_sizes[0]]
        prepared = pipeline.model_copy(update={"qa_data_path": first_qa, "corpus_data_path": first_corpus})
        base = None
        if baseline_repeats > 0:
            gen = next((m for n in prepared.nodes if n.node_type == "generator" for m in n.modules), None)
            base = baseline_combo(prepared, str((gen.parameters if gen else {}).get("llm") or "gpt-5.6-luna"))
        combos = assign_chunk_combos(
            deps["service"].build_combination_requests(prepared), chunk_data, baseline_repeats, base
        )

        frozen_config = {
            "track": "rag",
            "dataset_id": dataset_id,
            "source_measurement_id": config_json.get("source_measurement_id"),
            "documents_dir": documents_dir,
            "pipeline": prepared.model_dump(mode="json"),
            "data": {
                str(size): {"qa": qa, "corpus": corpus, "chunk_count": n}
                for size, (qa, corpus, n) in chunk_data.items()
            },
            "chunk_sizes": chunk_sizes,
            "chunk_overlap": chunk_overlap,
            "baseline_repeats": baseline_repeats,
            "fixed_plan": config_json.get("fixed_plan"),
            "grader": {"model": KOLAS_GRADER_MODEL, "reasoning_effort": KOLAS_GRADER_EFFORT},
            "scenario_count": len(scenarios),
            "combo_count": len(combos),
        }
        run_id = await create_llm_optimization_run(
            deps["session_factory"],
            experiment_id=experiment_id,
            category="RAG",
            config_json=frozen_config,
            track="rag",
        )
        await update_optimization_run(deps["session_factory"], run_id, status="running", total_trials=len(combos))

        # project_dir을 run 스코프로 — 다른 run과 산출물이 섞이지 않게
        scoped = [combo.model_copy(update={"project_dir": str(Path(combo.project_dir) / run_id)}) for combo in combos]
        return run_id, [combo.model_dump(mode="json") for combo in scoped]

    optimization_run_id, combos_json = asyncio.run(_setup())
    self.update_state(
        state="PROGRESS",
        meta={"step": "rag_chain_dispatch", "optimization_run_id": optimization_run_id, "combos": len(combos_json)},
    )
    logger.info(
        "m3_rag_optimize_dispatch",
        optimization_run_id=optimization_run_id,
        combos=len(combos_json),
    )
    raise self.replace(_build_rag_chain(optimization_run_id, combos_json))


@celery_app.task(
    bind=True,
    name="m3.run_rag_combination",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_rag_combination(self, optimization_run_id: str, combo_json: dict, combo_index: int) -> dict:
    """RAG 조합 1건 시험 — AutoRAG 실행→답변 추출→terra 채점→저장. 이 task가 3분 시계.

    조합 하나의 실패는 체인을 끊지 않는다 (LLM 트랙과 동일).
    """
    from core.tasks.task_db_helpers import (
        get_optimization_run_config,
        load_kolas_scenarios_flat,
        save_llm_trial,
    )
    from core.tasks.timing import get_task_runtime_seconds
    from modules.m3.llm_track_runner import judge_answers
    from modules.m3.schemas import PipelineConfigRequest

    self.update_state(
        state="PROGRESS",
        meta={"step": "rag_combination", "optimization_run_id": optimization_run_id, "combo_index": combo_index},
    )
    deps = init_m3_worker_deps()
    task_id = getattr(getattr(self, "request", None), "id", None)

    async def _run() -> dict:
        try:
            frozen = await get_optimization_run_config(deps["session_factory"], optimization_run_id)
            # 시나리오는 scenario_id 정렬 = qa 행 순서 (rag_track_data 규칙) — 답변과 순서로 잇는다
            scenarios = await load_kolas_scenarios_flat(deps["session_factory"], frozen["dataset_id"])
            combo = PipelineConfigRequest(**combo_json)

            combo_result = await asyncio.to_thread(deps["service"].run_single_combination, combo)
            trials = list(combo_result.trials or [])
            if not trials:
                raise OptimizationError(
                    message="AutoRAG 실행이 Trial을 만들지 못했습니다",
                    error_code="KOLAS_RAG_NO_TRIAL",
                    details={"combo_index": combo_index},
                )
            trial = trials[0]
            batch = await asyncio.to_thread(
                deps["autorag_adapter"].extract_trial_evaluation_batch,
                trial.project_dir,
                trial.local_trial_id,
            )
            pass_count, fail_count, verdicts = await asyncio.to_thread(
                judge_answers,
                scenarios,
                batch.actual_outputs,
                judge_factory=deps["kolas_judge_factory"],
                resolve_assertion=deps["resolve_assertion"],
                run_label=f"{optimization_run_id}#combo{combo_index}",
            )
            duration = get_task_runtime_seconds(task_id)
            await save_llm_trial(
                deps["session_factory"],
                optimization_run_id,
                combo_index=combo_index,
                combo_config=combo_json,
                status="completed",
                pass_count=pass_count,
                fail_count=fail_count,
                duration_seconds=duration,
                verdicts=verdicts,
            )
            return {"combo_index": combo_index, "pass_count": pass_count, "fail_count": fail_count}
        except OptimizationError as e:
            logger.warning(
                "m3_rag_combination_failed",
                optimization_run_id=optimization_run_id,
                combo_index=combo_index,
                error_code=e.error_code,
            )
            await save_llm_trial(
                deps["session_factory"],
                optimization_run_id,
                combo_index=combo_index,
                combo_config=combo_json,
                status="failed",
                error_message=f"{e.error_code}: {e.message}",
                duration_seconds=get_task_runtime_seconds(task_id),
            )
            return {"combo_index": combo_index, "error": e.error_code}

    return asyncio.run(_run())
