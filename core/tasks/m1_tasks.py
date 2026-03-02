"""M1 Celery 작업: 배치 생성, 피드백 기반 자동 생성.

비동기 배치 테스트케이스 생성과 피드백 기반 자동 생성을 위한 Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M1Service 메서드를 호출하는 것만 수행한다.

데이터 전달 규칙 (fatal_implications #4):
    - Celery task 인자로 S3 파일 경로(str)만 전달한다.
    - 대용량 데이터를 직접 전달하지 않는다.
    - 생성 결과(TestSuite)는 S3 경로로만 전달한다.
"""

import asyncio
import json as _json
import os

import structlog

from core.exceptions import DataGenerationError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)


def _get_worker_deps() -> dict:
    """Celery Worker 의존성을 생성한다.

    Worker 독립 프로세스에서 DI 없이 직접 어댑터/세션 팩토리를 생성한다.

    Returns:
        dict: storage_adapter, autorag_adapter, cost_tracker, session_factory, settings.
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.adapters.storage_adapter import StorageAdapter
    from core.config import get_settings
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker

    settings = get_settings()

    # Worker 프로세스에서 DB 미초기화 대비 — 멱등 호출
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
        "storage_adapter": storage_adapter,
        "autorag_adapter": autorag_adapter,
        "cost_tracker": cost_tracker,
        "session_factory": session_factory,
        "settings": settings,
    }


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


# ==============================================================================
# 피드백 기반 자동 생성 Celery task (Story 5.2)
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m1.generate_from_feedback",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_feedback_generation(
    self,
    feedback_artifact_path: str,
    experiment_id: str,
    template_id: str,
    seed_data_path: str,
    base_num_questions: int = 20,
) -> dict:
    """피드백 기반 자동 생성 Celery 작업.

    S3에서 피드백 JSON을 다운로드하고, FeedbackGenerationRequest를 구성하여
    M1Service.generate_from_feedback()을 호출한다.

    데이터 전달 규칙 (fatal_implications #4):
        - S3 경로만 인자로 전달한다. (feedback_artifact_path, seed_data_path)
        - 대용량 데이터를 직접 전달하지 않는다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        feedback_artifact_path: S3에 저장된 피드백 JSON 경로.
        experiment_id: 실험 ID (str, UUID 직렬화).
        template_id: 템플릿 ID (str, UUID 직렬화).
        seed_data_path: 시드 데이터 S3 경로.
        base_num_questions: 기본 생성 건수 (기본값: 20).

    Returns:
        dict: FeedbackGenerationResponse를 dict로 변환한 결과
            (suite_id, artifact_path, total_generated).

    Raises:
        DataGenerationError: S3 다운로드 실패(FEEDBACK_DATA_NOT_FOUND) 또는 생성 실패.
    """
    deps = _get_worker_deps()
    storage_adapter = deps["storage_adapter"]

    # 1. S3에서 피드백 JSON 다운로드
    try:
        feedback_bytes = storage_adapter.download(
            storage_adapter.default_bucket,
            feedback_artifact_path,
        )
        feedback_data = _json.loads(feedback_bytes)
    except Exception as e:
        raise DataGenerationError(
            message=f"피드백 데이터 S3 다운로드 실패: {e}",
            error_code="FEEDBACK_DATA_NOT_FOUND",
            details={
                "original_error": str(e),
                "feedback_artifact_path": feedback_artifact_path,
            },
        ) from e

    # 2. asyncio.run()으로 비동기 생성 실행
    try:
        result = asyncio.run(
            _async_feedback_generate(
                deps=deps,
                feedback_data=feedback_data,
                experiment_id=experiment_id,
                template_id=template_id,
                seed_data_path=seed_data_path,
                base_num_questions=base_num_questions,
            )
        )
        return result
    except DataGenerationError:
        raise
    except Exception as e:
        logger.error(
            "feedback_generation_task_failed",
            feedback_artifact_path=feedback_artifact_path,
            error=str(e),
        )
        raise DataGenerationError(
            message=f"피드백 기반 생성 실패: {e}",
            error_code="FEEDBACK_GENERATION_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_feedback_generate(
    deps: dict,
    feedback_data: dict,
    experiment_id: str,
    template_id: str,
    seed_data_path: str,
    base_num_questions: int,
) -> dict:
    """비동기 피드백 기반 생성 실행.

    Celery Worker에서 asyncio.run()으로 호출된다.

    Args:
        deps: Worker 의존성 dict (_get_worker_deps 반환값).
        feedback_data: S3에서 다운로드한 피드백 JSON dict.
        experiment_id: 실험 ID (str).
        template_id: 템플릿 ID (str).
        seed_data_path: 시드 데이터 S3 경로.
        base_num_questions: 기본 생성 건수.

    Returns:
        dict: FeedbackGenerationResponse를 dict로 변환한 결과.
    """
    from uuid import UUID

    from modules.m1.schemas import FeedbackGenerationRequest
    from modules.m1.service import M1Service

    # FeedbackGenerationRequest 구성
    request = FeedbackGenerationRequest(
        optimization_run_id=UUID(feedback_data["optimization_run_id"]),
        weak_points=feedback_data.get("weak_points", []),
        suggested_testcases=feedback_data.get("suggested_testcases", []),
        experiment_id=UUID(experiment_id),
        template_id=UUID(template_id),
        seed_data_path=seed_data_path,
        base_num_questions=base_num_questions,
    )

    session_factory = deps["session_factory"]
    async with session_factory() as session:
        service = M1Service(
            session=session,
            autorag_adapter=deps["autorag_adapter"],
            cost_tracker=deps["cost_tracker"],
            storage_adapter=deps["storage_adapter"],
        )

        result = await service.generate_from_feedback(request)
        return result.model_dump(mode="json")
