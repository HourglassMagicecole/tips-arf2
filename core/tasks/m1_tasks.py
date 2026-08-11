"""M1 Celery 작업: 배치 생성, 피드백 기반 자동 생성, 벤치마크.

비동기 배치 테스트케이스 생성, 피드백 기반 자동 생성, 벤치마크 정확도 측정을 위한
Celery 작업을 정의한다.
비즈니스 로직은 포함하지 않고, M1Service/M1Validator 메서드를 호출하는 것만 수행한다.

데이터 전달 규칙 (fatal_implications #4):
    - Celery task 인자로 S3 파일 경로(str)만 전달한다.
    - 대용량 데이터를 직접 전달하지 않는다.
    - 생성 결과(TestSuite)는 S3 경로로만 전달한다.
    - 예외: 벤치마크 task는 test_cases/gold_labels를 직접 전달한다 (소량 데이터).
"""

import asyncio
import json as _json

import structlog

from core.exceptions import DataGenerationError
from core.tasks.celery_app import celery_app
from core.tasks.worker_deps import init_m1_worker_deps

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
    deps = init_m1_worker_deps()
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
        deps: Worker 의존성 dict (init_m1_worker_deps 반환값).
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


# ==============================================================================
# 테스트케이스 생성 Celery task (비동기)
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m1.generate",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_generate(
    self,
    request_data: dict,
) -> dict:
    """테스트케이스 생성 Celery 작업.

    M1Service.generate_test_cases()를 호출하여 합성 테스트케이스를 생성한다.
    Celery Worker는 동기 환경이므로 공유 이벤트 루프로 async 코드를 실행한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        request_data: GenerationRequest를 dict로 직렬화한 데이터.

    Returns:
        dict: GenerationResponse를 dict로 변환한 결과.

    Raises:
        DataGenerationError: 생성 실패 시.
    """
    self.update_state(
        state="PROGRESS",
        meta={"step": "initializing", "completed": 0, "total": 1},
    )

    try:
        from core.tasks.worker_deps import get_worker_event_loop

        loop = get_worker_event_loop()
        result = loop.run_until_complete(_async_run_generate(self, request_data))
        return result
    except DataGenerationError:
        logger.error("generate_task_failed")
        raise
    except Exception as e:
        logger.error("generate_task_unexpected_error", error=str(e))
        raise DataGenerationError(
            message=f"테스트케이스 생성 작업 실패: {e}",
            error_code="GENERATE_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_run_generate(
    task_self,
    request_data: dict,
) -> dict:
    """비동기 테스트케이스 생성 실행 (공유 이벤트 루프에서 호출됨).

    Args:
        task_self: Celery task 인스턴스 (진행률 업데이트용).
        request_data: GenerationRequest dict 데이터.

    Returns:
        dict: GenerationResponse를 dict로 변환한 결과.
    """
    from core.tasks.timing import compute_system_time, get_task_runtime_seconds
    from core.tasks.worker_deps import init_m1_worker_deps
    from modules.m1.schemas import GenerationRequest
    from modules.m1.service import M1Service

    # 1. Worker DI 초기화
    deps = init_m1_worker_deps()

    task_self.update_state(
        state="PROGRESS",
        meta={"step": "generating", "completed": 0, "total": 1},
    )

    # 2. dict → Pydantic 모델 변환
    request = GenerationRequest.model_validate(request_data)

    # 3. 생성 실행
    session_factory = deps["session_factory"]
    async with session_factory() as session:
        service = M1Service(
            session=session,
            autorag_adapter=deps["autorag_adapter"],
            cost_tracker=deps["cost_tracker"],
            storage_adapter=deps["storage_adapter"],
        )
        result = await service.generate_test_cases(request)

    # 4. system_time 재계산: Celery task_prerun~현재 runtime - LLM 시간.
    #    signal 기반이므로 Celery 로그 "succeeded in Xs" 값과 ±1ms 내 일치.
    #    signal이 발화하지 않은 환경(동기 실행/테스트)에서는 fallback으로
    #    service 레이어가 계산한 generation_time_seconds를 그대로 사용한다.
    _task_id = getattr(getattr(task_self, "request", None), "id", None)
    _task_runtime_s = get_task_runtime_seconds(_task_id)
    _llm_time_s = result.llm_time_seconds or 0.0
    _system_time_s = compute_system_time(_task_runtime_s, _llm_time_s)
    if _system_time_s is not None:
        result.generation_time_seconds = round(_system_time_s, 3)
    # else: fallback — service에서 계산한 값 유지

    return result.model_dump(mode="json")


# ==============================================================================
# 벤치마크 정확도 측정 Celery task
# ==============================================================================


@celery_app.task(
    bind=True,
    name="m1.benchmark",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
)
def run_benchmark(
    self,
    test_cases: list[dict],
    gold_labels: list[str],
) -> dict:
    """벤치마크 정확도 측정 Celery 작업.

    M1Validator.benchmark_accuracy()를 호출하여 골드 레이블 대비 정확도를 측정한다.
    Celery Worker는 동기 환경이므로 공유 이벤트 루프로 async 코드를 실행한다.

    Args:
        self: Celery task 인스턴스 (bind=True).
        test_cases: 테스트케이스 목록 (dict로 직렬화됨).
        gold_labels: 전문가 골드 레이블 목록.

    Returns:
        dict: BenchmarkResult를 dict로 변환한 결과.

    Raises:
        DataGenerationError: 벤치마크 실패 시.
    """
    self.update_state(
        state="PROGRESS",
        meta={"step": "initializing", "completed": 0, "total": 2},
    )

    try:
        import time as _time

        _task_start = _time.monotonic()

        from core.tasks.worker_deps import get_worker_event_loop

        loop = get_worker_event_loop()
        result = loop.run_until_complete(_async_run_benchmark(self, test_cases, gold_labels, task_start=_task_start))
        return result
    except DataGenerationError:
        logger.error("benchmark_task_failed")
        raise
    except Exception as e:
        logger.error("benchmark_task_unexpected_error", error=str(e))
        raise DataGenerationError(
            message=f"벤치마크 작업 실패: {e}",
            error_code="BENCHMARK_TASK_FAILED",
            details={"original_error": str(e)},
        ) from e


async def _async_run_benchmark(
    task_self,
    test_cases_data: list[dict],
    gold_labels: list[str],
    task_start: float = 0.0,
) -> dict:
    """비동기 벤치마크 실행 (공유 이벤트 루프에서 호출됨).

    Args:
        task_self: Celery task 인스턴스 (진행률 업데이트용).
        test_cases_data: 테스트케이스 dict 목록.
        gold_labels: 전문가 골드 레이블 목록.
        task_start: task 시작 시점 (monotonic).

    Returns:
        dict: BenchmarkResult를 dict로 변환한 결과.
    """
    from core.adapters.ragas_adapter import RAGASAdapter
    from core.schemas.test_case import TestCase, ValidationStatus
    from core.tasks.worker_deps import _common_deps_cache, _init_common_deps
    from modules.m1.validator import M1Validator

    # 1. Worker DI 초기화
    common = _common_deps_cache if _common_deps_cache is not None else _init_common_deps()
    ragas_adapter = RAGASAdapter()
    cost_tracker = common["cost_tracker"]

    task_self.update_state(
        state="PROGRESS",
        meta={"step": "benchmarking", "completed": 1, "total": 2},
    )

    # 2. dict → Pydantic 모델 변환
    test_cases = [TestCase.model_validate(tc) for tc in test_cases_data]
    gold_label_enums = [ValidationStatus(gl) for gl in gold_labels]

    # 3. 벤치마크 실행
    validator = M1Validator(ragas_adapter, cost_tracker)
    result = await validator.benchmark_accuracy(test_cases, gold_label_enums)

    # 4. system_time = [Task received ~ Task succeeded] - RAGAS evaluate 구간
    #    LLM 시간은 ragas_evaluate_call ~ ragas_evaluate_done (ragas_time_seconds).
    #    이전에는 BenchmarkResult에 없는 validation_time_seconds를 hasattr로 찾다가
    #    항상 0으로 잡혀 RAGAS 시간이 통째로 system_time에 포함됐다.
    #    최종 값은 task_postrun에서 확정 runtime으로 다시 계산된다
    #    (core/tasks/celery_app.py의 _finalize_system_time).
    import time as _time

    _task_end = _time.monotonic()
    _total_task_s = _task_end - task_start
    _llm_time_s = result.ragas_time_seconds or 0.0
    result_dict = result.model_dump(mode="json")
    result_dict["system_time_seconds"] = round(max(0.0, _total_task_s - _llm_time_s), 3)
    result_dict["total_task_seconds"] = round(_total_task_s, 3)

    return result_dict
