"""PipelineService — 파이프라인 오케스트레이션 비즈니스 로직.

DB CRUD(PipelineRunRecord)와 Celery Canvas chain 구성/dispatch를 담당한다.
의존성: AsyncSession만 (DI 주입).
Celery chain 구성은 core/tasks/pipeline_tasks.py의 task를 사용한다.

의존성 방향:
  modules/pipeline/service.py -> core/models/, core/schemas/, core/tasks/ (dispatch only)
  modules/pipeline/ -> modules/m1/, m2/, m3/ 직접 import 금지
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import structlog
from celery import chain
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import PipelineError
from core.models.pipeline_run import PipelineRunRecord
from core.schemas.pipeline import (
    PipelineStatusResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)

logger = structlog.get_logger(__name__)


class PipelineService:
    """파이프라인 오케스트레이션 서비스.

    PipelineRunRecord의 생성/조회/갱신과 Celery Canvas chain dispatch를 담당한다.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_pipeline_run(self, request: PipelineTriggerRequest) -> PipelineRunRecord:
        """PipelineRunRecord를 DB에 생성한다.

        Args:
            request: 파이프라인 트리거 요청.

        Returns:
            PipelineRunRecord: 생성된 record.
        """
        record = PipelineRunRecord(
            id=uuid4(),
            experiment_id=request.experiment_id,
            status="pending",
            m1_progress=0,
            m2_progress=0,
            m3_progress=0,
            config={
                "m1_config": request.m1_config,
                "m2_config": request.m2_config,
                "m3_config": request.m3_config,
            },
        )
        self.session.add(record)
        await self.session.commit()
        await self.session.refresh(record)
        return record

    async def trigger_pipeline(self, request: PipelineTriggerRequest) -> PipelineTriggerResponse:
        """파이프라인 실행을 트리거한다.

        PipelineRunRecord를 DB에 생성하고, Celery Canvas chain을 dispatch한다.

        Args:
            request: 파이프라인 트리거 요청.

        Returns:
            PipelineTriggerResponse: 실행 ID와 상태.

        Raises:
            PipelineError: chain dispatch 실패 시.
        """
        # 1. PipelineRunRecord 생성
        record = await self.create_pipeline_run(request)
        pipeline_run_id = str(record.id)

        try:
            # 2. 지연 import: Celery task (Worker 프로세스 의존성 회피)
            from core.tasks.pipeline_tasks import (
                pipeline_finalize,
                pipeline_on_error,
                pipeline_run_m1,
                pipeline_run_m2,
                pipeline_run_m3,
            )

            # 3. errback 시그니처: chain 중간 task 실패 시에도 호출 보장
            error_callback = pipeline_on_error.si(pipeline_run_id)

            # 4. Celery Canvas chain 구성 (ADR-004)
            workflow = chain(
                pipeline_run_m1.s(pipeline_run_id, request.m1_config),
                pipeline_run_m2.s(pipeline_run_id, request.m2_config),
                pipeline_run_m3.s(pipeline_run_id, request.m3_config),
                pipeline_finalize.s(pipeline_run_id),
            )

            # 5. chain dispatch + link_error 에러 콜백
            workflow.apply_async(link_error=error_callback)

            logger.info(
                "pipeline_triggered",
                pipeline_run_id=pipeline_run_id,
                experiment_id=str(request.experiment_id),
            )

        except Exception as e:
            # chain dispatch 실패 시 record status를 failed로 갱신
            record.status = "failed"
            record.error_message = f"chain dispatch 실패: {e}"
            await self.session.commit()
            raise PipelineError(
                message=f"파이프라인 트리거 실패: {e}",
                error_code="PIPELINE_TRIGGER_FAILED",
                details={"original_error": str(e)},
            ) from e

        return PipelineTriggerResponse(
            pipeline_run_id=record.id,
            status=record.status,
        )

    async def get_pipeline_status(self, pipeline_run_id: UUID) -> PipelineStatusResponse:
        """파이프라인 실행 상태를 조회한다.

        Args:
            pipeline_run_id: 파이프라인 실행 UUID.

        Returns:
            PipelineStatusResponse: 파이프라인 상태.

        Raises:
            PipelineError: 미존재 시 PIPELINE_NOT_FOUND.
        """
        stmt = select(PipelineRunRecord).where(PipelineRunRecord.id == pipeline_run_id)
        result = await self.session.execute(stmt)
        record = result.scalar_one_or_none()

        if record is None:
            raise PipelineError(
                message=f"파이프라인 실행을 찾을 수 없습니다: {pipeline_run_id}",
                error_code="PIPELINE_NOT_FOUND",
                details={"pipeline_run_id": str(pipeline_run_id)},
            )

        return self._record_to_status_response(record)

    async def list_pipeline_runs(self, limit: int = 20) -> list[PipelineStatusResponse]:
        """최근 파이프라인 실행 목록을 조회한다.

        Args:
            limit: 최대 조회 수 (기본 20).

        Returns:
            list[PipelineStatusResponse]: 최신순 정렬된 실행 목록.
        """
        stmt = select(PipelineRunRecord).order_by(PipelineRunRecord.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        records = result.scalars().all()

        return [self._record_to_status_response(r) for r in records]

    async def update_pipeline_stage(
        self,
        pipeline_run_id: UUID,
        stage: str,
        progress: int,
        status: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """파이프라인 단계/진행률/상태를 갱신한다.

        Args:
            pipeline_run_id: 파이프라인 실행 UUID.
            stage: 현재 단계 (m1/m2/m3/completed).
            progress: 해당 단계 진행률 (0~100).
            status: 파이프라인 상태 (running/completed/failed). None이면 변경 없음.
            error_message: 에러 메시지. None이면 변경 없음.
        """
        record = await self.session.get(PipelineRunRecord, pipeline_run_id)

        if record is None:
            logger.warning(
                "pipeline_run_not_found_for_update",
                pipeline_run_id=str(pipeline_run_id),
            )
            return

        record.current_stage = stage

        # stage에 따라 해당 progress 필드 갱신
        if stage in ("m1", "m1_running"):
            record.m1_progress = progress
        elif stage in ("m2", "m2_running"):
            record.m1_progress = 100  # m2 진입 시 m1은 완료
            record.m2_progress = progress
        elif stage in ("m3", "m3_running"):
            record.m1_progress = 100
            record.m2_progress = 100  # m3 진입 시 m2도 완료
            record.m3_progress = progress
        elif stage == "completed":
            record.m1_progress = 100
            record.m2_progress = 100
            record.m3_progress = 100

        if status is not None:
            record.status = status
            if status == "running" and record.started_at is None:
                record.started_at = datetime.now(UTC)
            elif status in ("completed", "failed"):
                record.completed_at = datetime.now(UTC)

        if error_message is not None:
            record.error_message = error_message

        await self.session.commit()

    def _record_to_status_response(self, record: PipelineRunRecord) -> PipelineStatusResponse:
        """PipelineRunRecord를 PipelineStatusResponse로 변환한다."""
        # 각 단계별 status 추론
        m1_status = self._infer_stage_status(record, "m1")
        m2_status = self._infer_stage_status(record, "m2")
        m3_status = self._infer_stage_status(record, "m3")

        return PipelineStatusResponse(
            pipeline_run_id=record.id,
            experiment_id=record.experiment_id,
            status=record.status,
            current_stage=record.current_stage,
            m1_progress=record.m1_progress,
            m2_progress=record.m2_progress,
            m3_progress=record.m3_progress,
            m1_status=m1_status,
            m2_status=m2_status,
            m3_status=m3_status,
            started_at=record.started_at,
            completed_at=record.completed_at,
            estimated_completion_at=None,  # 추후 구현 가능
            error_message=record.error_message,
        )

    def _infer_stage_status(self, record: PipelineRunRecord, stage: str) -> str:
        """record에서 해당 stage의 상태를 추론한다."""
        progress_attr = f"{stage}_progress"
        progress = getattr(record, progress_attr, 0)

        if record.status == "failed" and record.current_stage == stage:
            return "failed"
        if progress >= 100:
            return "completed"
        if record.current_stage == stage and progress > 0:
            return "running"
        if record.current_stage == stage and record.status == "running":
            return "running"
        return "pending"
