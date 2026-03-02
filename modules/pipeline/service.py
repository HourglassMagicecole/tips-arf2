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

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import PipelineError
from core.models.pipeline_run import PipelineRunRecord
from core.schemas.pipeline import (
    PipelineRetryRequest,
    PipelineRetryResponse,
    PipelineStatusResponse,
    PipelineTriggerRequest,
    PipelineTriggerResponse,
)

logger = structlog.get_logger(__name__)


class PipelineService:
    """파이프라인 오케스트레이션 서비스.

    PipelineRunRecord의 생성/조회/갱신과 Celery Canvas chain dispatch를 담당한다.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter | None = None,
    ) -> None:
        self.session = session
        self.storage_adapter = storage_adapter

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

    async def retry_pipeline(
        self,
        pipeline_run_id: UUID,
        request: PipelineRetryRequest | None = None,
    ) -> PipelineRetryResponse:
        """실패한 파이프라인을 재실행한다.

        원본 run의 실패 단계를 결정하고, 이전 단계 산출물을 추출한 뒤,
        새 PipelineRunRecord를 생성하고 부분 Celery chain을 dispatch한다.

        Args:
            pipeline_run_id: 원본 파이프라인 실행 UUID.
            request: 재실행 요청 (config_override 포함 가능).

        Returns:
            PipelineRetryResponse: 새 실행 ID와 재시작 정보.

        Raises:
            PipelineError: 원본 미존재, 재실행 불가, config 없음, dispatch 실패 시.
        """
        # 1. 원본 run 조회
        stmt = select(PipelineRunRecord).where(PipelineRunRecord.id == pipeline_run_id)
        result = await self.session.execute(stmt)
        record = result.scalar_one_or_none()

        if record is None:
            raise PipelineError(
                message=f"파이프라인 실행을 찾을 수 없습니다: {pipeline_run_id}",
                error_code="PIPELINE_NOT_FOUND",
                details={"pipeline_run_id": str(pipeline_run_id)},
            )

        # 2. 재시작 단계 결정
        retry_stage = self._determine_retry_stage(record)

        # 3. config 확인
        if record.config is None:
            raise PipelineError(
                message=f"원본 파이프라인의 설정을 찾을 수 없습니다: {pipeline_run_id}",
                error_code="PIPELINE_CONFIG_NOT_FOUND",
                details={"pipeline_run_id": str(pipeline_run_id)},
            )

        # 4. 이전 단계 산출물 추출
        previous_artifacts = self._extract_stage_artifacts(record, retry_stage)

        # 5. config 구성 (config_override 병합 — M-4: retry_from_stage 이후만)
        stage_configs = dict(record.config)
        if request and request.config_override:
            stages_order = ["m1", "m2", "m3"]
            retry_idx = stages_order.index(retry_stage)
            for i, stage_name in enumerate(stages_order):
                config_key = f"{stage_name}_config"
                if i >= retry_idx and config_key in request.config_override:
                    # shallow merge
                    merged = dict(stage_configs.get(config_key, {}))
                    merged.update(request.config_override[config_key])
                    stage_configs[config_key] = merged

        # 6. 새 PipelineRunRecord 생성
        new_run_id = uuid4()
        m1_progress = 100 if retry_stage in ("m2", "m3") else 0
        m2_progress = 100 if retry_stage == "m3" else 0

        new_record = PipelineRunRecord(
            id=new_run_id,
            experiment_id=record.experiment_id,
            status="pending",
            m1_progress=m1_progress,
            m2_progress=m2_progress,
            m3_progress=0,
            config=stage_configs,
            retry_from_run_id=record.id,
            retry_from_stage=retry_stage,
        )
        self.session.add(new_record)
        await self.session.commit()
        await self.session.refresh(new_record)

        # 7. Celery chain 구성 + dispatch
        try:
            from core.tasks.pipeline_tasks import (
                build_retry_chain,
                pipeline_on_error,
            )

            error_callback = pipeline_on_error.si(str(new_run_id))
            workflow = build_retry_chain(
                pipeline_run_id=str(new_run_id),
                retry_stage=retry_stage,
                stage_configs=stage_configs,
                previous_artifacts=previous_artifacts,
            )
            workflow.apply_async(link_error=error_callback)

            logger.info(
                "pipeline_retry_triggered",
                pipeline_run_id=str(new_run_id),
                original_run_id=str(record.id),
                retry_from_stage=retry_stage,
            )

        except Exception as e:
            new_record.status = "failed"
            new_record.error_message = f"retry chain dispatch 실패: {e}"
            await self.session.commit()
            raise PipelineError(
                message=f"파이프라인 재실행 트리거 실패: {e}",
                error_code="PIPELINE_RETRY_TRIGGER_FAILED",
                details={"original_error": str(e)},
            ) from e

        return PipelineRetryResponse(
            new_pipeline_run_id=new_run_id,
            retry_from_stage=retry_stage,
            status="pending",
            original_run_id=record.id,
        )

    def _determine_retry_stage(self, record: PipelineRunRecord) -> str:
        """원본 run에서 재시작할 단계를 결정한다.

        Args:
            record: 원본 PipelineRunRecord.

        Returns:
            str: 재시작 단계 (m1/m2/m3).

        Raises:
            PipelineError: 재실행 불가 시 PIPELINE_NOT_RETRYABLE.
        """
        if record.status != "failed":
            raise PipelineError(
                message="실패 상태가 아닌 파이프라인은 재실행할 수 없습니다.",
                error_code="PIPELINE_NOT_RETRYABLE",
                details={"status": record.status},
            )

        if record.current_stage not in ("m1", "m2", "m3"):
            raise PipelineError(
                message="재시작 지점을 결정할 수 없는 파이프라인입니다.",
                error_code="PIPELINE_NOT_RETRYABLE",
                details={"current_stage": record.current_stage},
            )

        return record.current_stage

    def _extract_stage_artifacts(
        self, record: PipelineRunRecord, retry_stage: str
    ) -> dict:
        """원본 run에서 이전 단계의 산출물 정보를 추출한다.

        Args:
            record: 원본 PipelineRunRecord.
            retry_stage: 재시작 단계.

        Returns:
            dict: 이전 단계 산출물 (비어있으면 m1 재시작).

        Raises:
            PipelineError: 필요한 산출물이 없을 때.
        """
        if retry_stage == "m1":
            return {}

        metadata = record.result_metadata or {}

        if retry_stage == "m2":
            m1_result = metadata.get("m1_result")
            if not m1_result:
                raise PipelineError(
                    message="M1 결과를 찾을 수 없어 M2부터 재실행할 수 없습니다.",
                    error_code="PIPELINE_ARTIFACTS_NOT_FOUND",
                    details={"retry_stage": retry_stage, "missing": "m1_result"},
                )
            self._verify_artifact_paths(m1_result)
            return m1_result

        if retry_stage == "m3":
            m2_result = metadata.get("m2_result")
            if not m2_result:
                raise PipelineError(
                    message="M2 결과를 찾을 수 없어 M3부터 재실행할 수 없습니다.",
                    error_code="PIPELINE_ARTIFACTS_NOT_FOUND",
                    details={"retry_stage": retry_stage, "missing": "m2_result"},
                )
            self._verify_artifact_paths(m2_result)
            return m2_result

        return {}

    def _verify_artifact_paths(self, stage_result: dict) -> None:
        """산출물의 S3 경로가 실제 존재하는지 검증한다.

        storage_adapter가 None이면 검증을 건너뛴다 (graceful degradation).

        Args:
            stage_result: 단계 산출물 딕셔너리 (artifact_path 키 포함 가능).

        Raises:
            PipelineError: S3 경로가 존재하지 않을 때.
        """
        if self.storage_adapter is None:
            return

        artifact_path = stage_result.get("artifact_path")
        if not artifact_path:
            return

        bucket = self.storage_adapter.default_bucket
        if not self.storage_adapter.exists(bucket, artifact_path):
            raise PipelineError(
                message=f"산출물 S3 경로가 존재하지 않습니다: {artifact_path}",
                error_code="PIPELINE_ARTIFACTS_NOT_FOUND",
                details={"artifact_path": artifact_path, "bucket": bucket},
            )

    def _record_to_status_response(self, record: PipelineRunRecord) -> PipelineStatusResponse:
        """PipelineRunRecord를 PipelineStatusResponse로 변환한다."""
        # 각 단계별 status 추론
        m1_status = self._infer_stage_status(record, "m1")
        m2_status = self._infer_stage_status(record, "m2")
        m3_status = self._infer_stage_status(record, "m3")

        # Story 5.3: retry 관련 필드 추론
        is_retryable = (
            record.status == "failed"
            and record.current_stage in ("m1", "m2", "m3")
        )
        failed_stage = (
            record.current_stage
            if record.status == "failed" and record.current_stage in ("m1", "m2", "m3")
            else None
        )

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
            is_retryable=is_retryable,
            failed_stage=failed_stage,
            retry_from_run_id=record.retry_from_run_id,
            retry_from_stage=record.retry_from_stage,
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
