"""M1 배치 생성 Celery 작업.

비동기 배치 테스트케이스 생성을 위한 Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M1Service.process_batch()를 호출하는 것만 수행한다.

데이터 전달 규칙 (fatal_implications #4):
    - items(list[dict])는 요청 설정 데이터(최대 20개, ~2KB)이며
      대용량 데이터에 해당하지 않는다.
    - 생성 결과(TestSuite)는 S3 경로로만 전달한다.
"""

import asyncio

import structlog

from core.exceptions import DataGenerationError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    bind=True,
    name="m1.batch_generate",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_batch_generation(
    self,
    experiment_id: str,
    suite_name: str,
    items: list[dict],
) -> dict:
    """배치 생성 Celery 작업.

    M1Service.process_batch()를 호출하고 진행률을 추적한다.
    Celery Worker는 동기 환경이므로 asyncio.run()으로 async 코드를 실행한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        experiment_id: 실험 ID (str, UUID 직렬화).
        suite_name: TestSuite 이름.
        items: 배치 항목 설정 데이터 (list[dict], 최대 20개).

    Returns:
        dict: BatchResultResponse를 dict로 변환한 결과.

    Raises:
        DataGenerationError: 전체 배치 실패 시.
    """
    total = len(items)
    self.update_state(state="PROGRESS", meta={"completed": 0, "total": total})

    try:
        result = asyncio.run(_async_batch_generate(self, experiment_id, suite_name, items))
        return result
    except DataGenerationError as e:
        logger.error(
            "batch_generation_failed",
            experiment_id=experiment_id,
            error=str(e),
        )
        raise
    except Exception as e:
        logger.error(
            "batch_generation_unexpected_error",
            experiment_id=experiment_id,
            error=str(e),
        )
        raise DataGenerationError(
            message=f"배치 생성 실패: {e}",
            error_code="BATCH_GENERATION_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_batch_generate(
    task_self,
    experiment_id: str,
    suite_name: str,
    items: list[dict],
) -> dict:
    """비동기 배치 생성 실행.

    Celery Worker에서 asyncio.run()으로 호출된다.

    Args:
        task_self: Celery task 인스턴스 (진행률 업데이트용).
        experiment_id: 실험 ID.
        suite_name: TestSuite 이름.
        items: 배치 항목 설정 데이터.

    Returns:
        dict: BatchResultResponse를 dict로 변환한 결과.
    """
    import os
    from uuid import UUID

    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker
    from modules.m1.schemas import BatchItemRequest
    from modules.m1.service import M1Service

    # Worker 프로세스에서 DB 미초기화 대비 — 멱등 호출
    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))

    # DI: Worker 독립 프로세스에서 직접 생성
    session_factory = get_session_factory()
    async with session_factory() as session:
        # 어댑터 생성 (Worker에서는 DI 없이 직접)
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

        service = M1Service(session, autorag_adapter, cost_tracker, storage_adapter)

        # items dict → BatchItemRequest 변환
        batch_items = [BatchItemRequest.model_validate(item) for item in items]

        # progress_callback 정의
        def progress_callback(completed: int, total: int) -> None:
            task_self.update_state(
                state="PROGRESS",
                meta={"completed": completed, "total": total},
            )

        # process_batch 호출
        result = await service.process_batch(
            experiment_id=UUID(experiment_id),
            suite_name=suite_name,
            items=batch_items,
            progress_callback=progress_callback,
        )

        return result.model_dump(mode="json")
