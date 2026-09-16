"""Task DB CRUD 헬퍼 함수.

Celery task 파일(m3_tasks, pipeline_tasks)에서 사용하는 DB CRUD async 함수를 모아둔다.
Task 파일은 서비스 호출에 집중하고, DB 직접 조작은 이 모듈을 통해 수행한다.

함수 로직은 원래 위치에서 그대로 이동한 것이다 (순수 추출).
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


# ==============================================================================
# OptimizationRunRecord CRUD (from m3_tasks.py)
# ==============================================================================


async def create_optimization_run(
    session_factory,
    experiment_id: str,
    evaluation_run_id: str | None,
) -> str:
    """OptimizationRunRecord를 생성한다. 반환: optimization_run_id (str).

    Celery 헬퍼에서만 호출한다. M3Service에서는 호출하지 않는다.
    """
    from uuid import UUID, uuid4

    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        record = OptimizationRunRecord(
            id=uuid4(),
            experiment_id=UUID(experiment_id),
            evaluation_run_id=UUID(evaluation_run_id) if evaluation_run_id else None,
            status="pending",
        )
        session.add(record)
        await session.commit()
        return str(record.id)


async def update_optimization_run(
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
    from datetime import UTC, datetime
    from uuid import UUID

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


async def get_evaluation_run_aggregate_metrics(
    session_factory,
    evaluation_run_id: str,
) -> dict | None:
    """EvaluationRunRecord의 aggregate_metrics를 조회한다."""
    from uuid import UUID

    from sqlalchemy import select

    from core.models.evaluation_run import EvaluationRunRecord

    async with session_factory() as session:
        stmt = select(EvaluationRunRecord).where(EvaluationRunRecord.id == UUID(evaluation_run_id))
        result = await session.execute(stmt)
        record = result.scalar_one_or_none()
        if record is None:
            logger.warning(
                "evaluation_run_not_found_for_optimization",
                evaluation_run_id=evaluation_run_id,
            )
            return None
        return dict(record.aggregate_metrics or {})


# ==============================================================================
# M3 LLM 트랙 CRUD (PLAN_m3-kolas-stage3.md Task E)
# ==============================================================================


async def create_llm_optimization_run(
    session_factory,
    experiment_id: str,
    category: str,
    config_json: dict,
    track: str = "llm",
) -> str:
    """KOLAS 판(OptimizationRunRecord)을 생성한다. track='llm'|'rag'.

    config_json은 시험 조건 박제 — 이후 불변 (PLAN_m3-kolas-redesign.md §8).
    """
    from uuid import UUID, uuid4

    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        record = OptimizationRunRecord(
            id=uuid4(),
            experiment_id=UUID(experiment_id),
            status="pending",
            track=track,
            category=category,
            config_json=config_json,
        )
        session.add(record)
        await session.commit()
        return str(record.id)


async def get_optimization_run_config(session_factory, optimization_run_id: str) -> dict:
    """박제된 시험 조건(config_json)을 읽는다."""
    from uuid import UUID

    from sqlalchemy import select

    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        stmt = select(OptimizationRunRecord.config_json).where(OptimizationRunRecord.id == UUID(optimization_run_id))
        result = await session.execute(stmt)
        return dict(result.scalar_one() or {})


async def update_optimization_run_kolas(
    session_factory,
    optimization_run_id: str,
    *,
    avg_trial_seconds: float | None = None,
    meets_speed_target: bool | None = None,
) -> None:
    """KOLAS 속도 판정 결과를 갱신한다 (update_optimization_run의 보완 — 필드 분리)."""
    from uuid import UUID

    from sqlalchemy import select

    from core.models.optimization_run import OptimizationRunRecord

    async with session_factory() as session:
        stmt = select(OptimizationRunRecord).where(OptimizationRunRecord.id == UUID(optimization_run_id))
        record = (await session.execute(stmt)).scalar_one()
        if avg_trial_seconds is not None:
            record.avg_trial_seconds = avg_trial_seconds
        if meets_speed_target is not None:
            record.meets_speed_target = meets_speed_target
        await session.commit()


async def save_llm_trial(
    session_factory,
    optimization_run_id: str,
    *,
    combo_index: int,
    combo_config: dict,
    status: str,
    pass_count: int | None = None,
    fail_count: int | None = None,
    duration_seconds: float | None = None,
    verdicts: list | None = None,
    error_message: str | None = None,
) -> None:
    """조합 1건 결과를 즉시 저장한다 — 중간에 죽어도 그 지점까지 증적이 남는다.

    같은 combo_index의 행이 이미 있으면(실패 조합 재실행) 그 행을 지우고 새 결과로 바꾼다 —
    한 조합에 행이 둘이면 best 선정·평균 시간이 같은 조합을 두 번 센다. 재실행 시간은 재실행 값을 쓴다(09-15 결정).
    """
    from uuid import UUID, uuid4

    from sqlalchemy import delete

    from core.models.m3_llm_trial import M3LlmTrialRecord

    async with session_factory() as session:
        await session.execute(
            delete(M3LlmTrialRecord).where(
                M3LlmTrialRecord.optimization_run_id == UUID(optimization_run_id),
                M3LlmTrialRecord.combo_index == combo_index,
            )
        )
        session.add(
            M3LlmTrialRecord(
                id=uuid4(),
                optimization_run_id=UUID(optimization_run_id),
                combo_index=combo_index,
                combo_config=combo_config,
                status=status,
                pass_count=pass_count,
                fail_count=fail_count,
                duration_seconds=duration_seconds,
                verdicts=verdicts,
                error_message=error_message,
            )
        )
        await session.commit()


async def load_llm_trials(session_factory, optimization_run_id: str) -> list[dict]:
    """판의 조합 결과 전체를 combo_index 순으로 읽는다."""
    from uuid import UUID

    from sqlalchemy import select

    from core.models.m3_llm_trial import M3LlmTrialRecord

    async with session_factory() as session:
        stmt = (
            select(M3LlmTrialRecord)
            .where(M3LlmTrialRecord.optimization_run_id == UUID(optimization_run_id))
            .order_by(M3LlmTrialRecord.combo_index)
        )
        rows = (await session.execute(stmt)).scalars().all()
        return [
            {
                "combo_index": r.combo_index,
                "combo_config": dict(r.combo_config or {}),
                "status": r.status,
                "pass_count": r.pass_count,
                "fail_count": r.fail_count,
                "duration_seconds": r.duration_seconds,
            }
            for r in rows
        ]


async def load_kolas_scenarios_flat(session_factory, dataset_id: str) -> list[dict]:
    """축 데이터셋의 시나리오를 평면 dict로 읽는다 (러너는 DB 모델을 모른다, ADR-002)."""
    from uuid import UUID

    from sqlalchemy import select

    from core.models.kolas import KolasScenario

    async with session_factory() as session:
        stmt = (
            select(KolasScenario)
            .where(KolasScenario.dataset_id == UUID(dataset_id))
            .order_by(KolasScenario.scenario_id)
        )
        rows = (await session.execute(stmt)).scalars().all()
        return [
            {
                "row_id": str(r.id),
                "scenario_id": r.scenario_id,
                "query": r.query,
                "context": r.context,
                "expected_answer": r.expected_answer,
                "source_document": r.source_document,
                "assertions": list(r.assertions or []),
            }
            for r in rows
        ]


# ==============================================================================
# PipelineRunRecord CRUD (from pipeline_tasks.py)
# ==============================================================================


async def update_pipeline_run(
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


async def update_pipeline_result_metadata(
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
        stmt = select(PipelineRunRecord).where(PipelineRunRecord.id == UUID(pipeline_run_id))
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
