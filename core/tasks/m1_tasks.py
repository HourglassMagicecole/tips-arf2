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
from collections import Counter

import structlog

from core.exceptions import DataGenerationError, EvaluationError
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
    from core.tasks.timing import get_task_runtime_seconds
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

    # 4. 소요 시간 재계산.
    #    total_time_seconds  = Celery [Task received ~ 현재] runtime 전체 (체감 시간).
    #    generation_time_seconds = total - llm_time_seconds (LLM 호출 시간 제외).
    #
    #    change_20260818_llm_excluded: 성능지표(기술목표 1-1)가 "300ms 미만,
    #    LLM 호출시간 제외"로 정의되어 있어, 화면·DB에 기록하는 생성 시간에서
    #    LLM 구간을 다시 뺀다. change_20260814_elapsed가 체감 시간을 쓰려고
    #    뺄셈을 없앴는데, 그 체감 시간은 total_time_seconds로 따로 보존한다.
    #
    #    llm_time_seconds는 adapter가 잰 순수 LLM 구간
    #    (qa_parallel_dispatch ~ 마지막 chunk_worker_done)이다. RAGAS/AutoRAG
    #    준비나 parquet 변환 같은 로컬 처리는 여기 포함되지 않으므로
    #    generation_time_seconds에 그대로 남는다.
    #
    #    runtime은 task 전체 구간이므로 llm 구간을 포함한다. 음수는 나올 수
    #    없지만, signal 타이밍 오차로 미세하게 역전될 경우를 대비해 0으로 막는다.
    #    signal 기반이라 Celery 로그 "succeeded in Xs" 값과 ±1ms 내 일치.
    #    signal이 발화하지 않은 환경(동기 실행/테스트)에서는 fallback으로
    #    service 레이어가 계산한 generation_time_seconds를 그대로 사용한다.
    _task_id = getattr(getattr(task_self, "request", None), "id", None)
    _task_runtime_s = get_task_runtime_seconds(_task_id)
    if _task_runtime_s is not None:
        result.total_time_seconds = round(_task_runtime_s, 3)
        _llm_s = result.llm_time_seconds or 0.0
        result.generation_time_seconds = round(max(_task_runtime_s - _llm_s, 0.0), 3)
    # else: fallback — service에서 계산한 값(이미 LLM 제외) 유지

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

    # 4. system_time_seconds = [Task received ~ Task succeeded] 전체 구간.
    #    change_20260814_elapsed: 이전에는 RAGAS evaluate 구간을 빼서 프레임워크
    #    오버헤드만 남겼으나, 화면에 표시할 값은 체감 소요 시간이므로 전체를 쓴다.
    #    최종 값은 task_postrun에서 확정 runtime으로 다시 계산된다
    #    (core/tasks/celery_app.py의 _finalize_system_time).
    import time as _time

    _task_end = _time.monotonic()
    _total_task_s = _task_end - task_start
    result_dict = result.model_dump(mode="json")
    result_dict["system_time_seconds"] = round(_total_task_s, 3)
    result_dict["total_task_seconds"] = round(_total_task_s, 3)

    return result_dict


# ==============================================================================
# M1 회차 생성 (PLAN_m1-stage3.md)
# ==============================================================================


@celery_app.task(bind=True, name="m1.round", max_retries=0)
def run_round(self, round_id: str) -> dict:
    """한 축의 회차 10건을 만든다.

    비동기 본문은 하나이고 워커 공유 루프(get_worker_event_loop)로 돌린다 — m1.generate와 같다.
    asyncio.run()으로 새 루프를 만들면 공유 루프에서 워밍업된 DB 풀 커넥션과 충돌한다
    (2026-09-04 실측: asyncpg "another operation is in progress").
    """
    import time as _time

    from core.adapters.text_llm import M1_SCENARIO_EFFORT, M1_SCENARIO_MODEL, TextLLMClient
    from core.tasks.worker_deps import get_common_worker_deps, get_worker_event_loop

    self.update_state(state="PROGRESS", meta={"step": "generating", "completed": 0, "total": 1})
    t0 = _time.monotonic()
    deps = get_common_worker_deps()  # DB 세션만 쓴다 — AutoRAG·S3 어댑터는 만들지 않는다
    llm = TextLLMClient(model=M1_SCENARIO_MODEL, reasoning_effort=M1_SCENARIO_EFFORT, timeout=300.0)
    deps_ms = round((_time.monotonic() - t0) * 1000, 3)
    loop = get_worker_event_loop()
    return loop.run_until_complete(_async_run_round(self, round_id, deps["session_factory"], llm, deps_ms))


async def _async_run_round(task_self, round_id: str, session_factory, llm, deps_ms: float = 0.0) -> dict:
    """태스크 본문. llm은 complete_timed(system, user) -> (text, start, end)를 가진 객체(테스트는 가짜).

    단계별 ms(deps·prep·llm·convert·save)를 회차에 남긴다 — 건당 시간이 튈 때 어디서 새는지 보려고."""
    import time as _time
    from uuid import UUID as _UUID

    from core.tasks.timing import get_task_runtime_seconds
    from modules.m1.round_service import RoundService
    from modules.m1.rounds import build_prompt, parse_response, to_rows

    started = _time.monotonic()
    llm_windows: list[tuple[float, float]] = []
    steps: dict[str, float] = {"deps": deps_ms}
    rid = _UUID(round_id)
    async with session_factory() as session:
        svc = RoundService(session)
        try:
            t = _time.monotonic()
            rnd, plan, inputs = await svc.load_plan(rid)
            ctx = {"round_id": round_id, "axis": rnd.axis, "round_no": rnd.round_no, "plan_round_no": rnd.plan_round_no}
            logger.info(
                "m1_round_start", item_count=len(plan.units), units=dict(Counter(plan.units)), deps_ms=deps_ms, **ctx
            )
            if hasattr(llm, "context"):
                llm.context = ctx
            system, user = build_prompt(
                plan, inputs.instruction, inputs.common_prose, inputs.guideline_rows, inputs.persona, inputs.outline
            )
            steps["prep"] = round((_time.monotonic() - t) * 1000, 3)
            logger.info("m1_round_step", step="prep", ms=steps["prep"], prompt_chars=len(system) + len(user), **ctx)
            items = None
            for attempt in range(2):
                text, s, e = await asyncio.to_thread(llm.complete_timed, system, user)
                llm_windows.append((s, e))
                logger.info("m1_round_step", step="llm", attempt=attempt + 1, ms=round((e - s) * 1000, 1), **ctx)
                try:
                    items = parse_response(text, plan)
                    break
                except DataGenerationError:
                    if attempt == 1:
                        raise
            t = _time.monotonic()
            rows = to_rows(items, plan, rnd.round_no, inputs.guideline_rows, inputs.persona_filename)
            steps["convert"] = round((_time.monotonic() - t) * 1000, 3)
            logger.info("m1_round_step", step="convert", ms=steps["convert"], rows=len(rows), **ctx)
            t = _time.monotonic()
            await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
            steps["save"] = round((_time.monotonic() - t) * 1000, 3)
            logger.info("m1_round_step", step="save", ms=steps["save"], **ctx)
            task_id = getattr(getattr(task_self, "request", None), "id", None)
            total_s = get_task_runtime_seconds(task_id) if task_id else None
            if total_s is None:
                total_s = _time.monotonic() - started
            llm_s = _union_seconds(llm_windows)
            total_ms, llm_ms = round(total_s * 1000, 3), round(llm_s * 1000, 3)
            steps["llm"] = llm_ms
            steps.update(_wall_clock(total_s, llm_windows))
            await svc.set_timing(rnd.id, total_ms=total_ms, llm_ms=llm_ms, steps=steps)
            # 1-1 요건: 회차(생성 수행 1건)의 시스템 시간 = 전체 − LLM 구간 합집합 < 300ms (09-05 결정 — 기준서의
            # "1건당"을 시나리오가 아니라 수행 1회로 읽는다, 더 엄격한 쪽). 건당 평균은 참고값
            system_ms = round(total_ms - llm_ms, 3)
            per_item_ms = round(system_ms / max(len(rows), 1), 3)
            logger.info(
                "m1_round_done",
                item_count=len(rows),
                total_ms=total_ms,
                llm_ms=llm_ms,
                system_ms=system_ms,
                per_item_ms=per_item_ms,
                nfr_300ms_ok=system_ms < 300,
                steps=steps,
                **ctx,
            )
            return {"round_id": round_id, "item_count": len(rows), "total_ms": total_ms, "llm_ms": llm_ms}
        except Exception as e:
            await svc.fail(rid, f"{type(e).__name__}: {e}")
            raise


def _wall_clock(total_s: float, llm_windows: list[tuple[float, float]]) -> dict[str, str]:
    """결과 CSV(SPEC_m1-results-csv)용 절대 시각 4개. 지금(완료)을 벽시계로 찍고 monotonic 차이로 역산한다.

    KST 고정 오프셋 — 컨테이너 TZ(UTC)와 무관하고 tzdata도 필요 없다(KST는 서머타임이 없다)."""
    import time as _time
    from datetime import datetime, timedelta, timezone

    now_mono = _time.monotonic()
    done = datetime.now(timezone(timedelta(hours=9), "KST"))

    def _at(mono: float) -> str:
        return (done - timedelta(seconds=now_mono - mono)).isoformat(timespec="milliseconds")

    return {
        "received_at": _at(now_mono - total_s),
        "succeeded_at": done.isoformat(timespec="milliseconds"),
        "llm_started_at": _at(min(s for s, _ in llm_windows)),
        "llm_ended_at": _at(max(e for _, e in llm_windows)),
    }


def _union_seconds(windows: list[tuple[float, float]]) -> float:
    """겹치는 구간을 합쳐 잰 LLM 시간(§9 '합집합')."""
    total = 0.0
    cur_s = cur_e = None
    for s, e in sorted(windows):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


# ==============================================================================
# M1 시스템 판정 (PLAN_m1-stage5.md)
# ==============================================================================


@celery_app.task(bind=True, name="m1.judge", max_retries=0)
def run_judge(self, round_id: str) -> dict:
    """잠긴 회차의 10건을 시스템이 판정하고 F1을 적는다. 워커 공유 루프(m1.round와 같다)."""
    from core.adapters.kolas_judge import KolasJudge
    from core.adapters.text_llm import M1_JUDGE_EFFORT, M1_JUDGE_MODEL
    from core.tasks.worker_deps import get_common_worker_deps, get_worker_event_loop

    self.update_state(state="PROGRESS", meta={"step": "judging", "completed": 0, "total": 10})
    deps = get_common_worker_deps()
    return get_worker_event_loop().run_until_complete(
        _async_run_judge(
            self, round_id, deps["session_factory"], KolasJudge(model=M1_JUDGE_MODEL, reasoning_effort=M1_JUDGE_EFFORT)
        )
    )


async def _async_run_judge(task_self, round_id: str, session_factory, judge) -> dict:
    """judge.grade(assertion, variables) -> AssertionResult(passed, reason, score). judge.intervals에 (시작, 끝)이 쌓인다."""
    from uuid import UUID as _UUID

    from modules.m1.round_service import RoundService
    from modules.m1.rounds import fail_reasons, judge_material, machine_reason, normalize_reason
    from modules.m1.schemas import RoundItem

    rid = _UUID(round_id)
    async with session_factory() as session:
        svc = RoundService(session)
        try:
            rnd, items = await svc.judge_inputs(rid)
            allowed = fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))
            docs = await svc.documents_text(rnd.template_id, rnd.profile_hashes.get("documents"))
            judge.measurement_id = round_id
            # 잠긴 회차의 재실행은 판정이 없는(거부된) 항목만 — 통과한 9건을 다시 채점하지 않는다. judged 회차는 전부 다시
            if rnd.status == "locked":
                items = [it for it in items if not it.system_verdict]
            refused = 0
            for it in items:
                judge.scenario_id = it.scenario_id
                hard = machine_reason(it.machine_reasons, allowed)
                if hard:
                    # 확정 실패(중복·검산식 오류)만 LLM 없이 fail. 나머지 기계 경고는 검토본에 실려 LLM이 본다
                    await svc.set_system_verdict(
                        rnd.id, it.seq, "fail", hard, {"source": "machine", "machine_reasons": it.machine_reasons}
                    )
                    continue
                rubric, variables = judge_material(RoundItem.model_validate(it).model_dump(), rnd.allocation, docs)
                try:
                    result = await asyncio.to_thread(judge.grade, {"type": "llm-rubric", "value": rubric}, variables)
                    if not result.passed and (result.reason or "").strip().rstrip(".。:：—–- ") in allowed:
                        # 근거 없이 이유 코드만 왔다 — 한 번 더 묻는다(실측: 가끔 코드만 적는다)
                        result = await asyncio.to_thread(
                            judge.grade, {"type": "llm-rubric", "value": rubric}, variables
                        )
                except EvaluationError as e:
                    # 채점기 호출 실패(OpenAI cyber_policy 거부 등) — 이 항목만 거부 표시하고 다음 항목으로
                    refused += 1
                    await svc.set_system_refused(rnd.id, it.seq, str(e))
                    logger.warning("m1_judge_refused", round_id=round_id, seq=it.seq, error=str(e)[:300])
                    continue
                verdict = "pass" if result.passed else "fail"
                reason = normalize_reason(result.reason, allowed) if verdict == "fail" else None
                await svc.set_system_verdict(
                    rnd.id,
                    it.seq,
                    verdict,
                    reason,
                    {"source": "llm", "raw_reason": result.reason, "score": result.score, "model": judge.model},
                )
                if task_self is not None:
                    task_self.update_state(
                        state="PROGRESS", meta={"step": "judging", "completed": it.seq, "total": len(items)}
                    )
            judge_ms = round(_union_seconds(list(judge.intervals)) * 1000, 3)
            res = await svc.finish_judging(rnd.id, judge_ms)
            return {
                "round_id": round_id,
                "f1": res.agreement["f1"] if res.agreement else None,
                "judge_ms": judge_ms,
                "refused": refused,
            }
        except Exception as e:
            await svc.judge_failed(rid, f"{type(e).__name__}: {e}")
            raise
