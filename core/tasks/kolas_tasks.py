"""KOLAS 측정 Celery 작업 — 수집과 채점.

비즈니스 로직은 없다. KolasService를 부르는 것만 한다 (project-context 6장).

**수집은 배치를 자기 연쇄로 돈다.** 배치 10개를 한꺼번에 큐에 넣으면 worker-eval의
4개 프로세스가 동시에 test-agent를 두드린다. 수집은 순차여야 세션이 섞이지 않고,
실패해도 마지막 offset부터 재개할 수 있다.

**채점은 나누지 않는다.** 나누면 promptfoo 기동 비용이 배치 수만큼 늘어 속도 지표가
프레임워크 성능이 아니라 배치를 몇 개로 쪼갰는지의 결과가 된다 (설계 3장).

재배달 방어 -- task_acks_late=True라 1시간짜리 채점은 브로커의 visibility_timeout
(기본 3600초)을 넘겨 다른 워커에 재배달된다. expires를 visibility_timeout보다 짧게
두면, 되살아난 복제본은 실행 전에 폐기된다. 원본은 제출 직후 실행되므로 영향이 없다.
m2_tasks.py의 좀비 태스크 방어와 같은 구조다.
"""

import os
from uuid import UUID

import structlog

from core.exceptions import EvaluationError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)

# visibility_timeout(3600s)보다 짧아야 재배달분이 확실히 폐기된다
TASK_EXPIRES_SECONDS = int(os.getenv("KOLAS_TASK_EXPIRES_SECONDS", "1800"))

# 배치 1회의 크기. 건당 Agent 왕복 1회이므로 50건이면 수 분 규모다
DEFAULT_COLLECT_BATCH_SIZE = int(os.getenv("KOLAS_COLLECT_BATCH_SIZE", "50"))


class _KolasTaskBase(celery_app.Task):
    """재시도가 소진되면 측정을 failed로 표시한다.

    _M2TaskBase를 쓸 수 없다. 그쪽은 args[1]을 evaluation_run_id로 보고 다른 테이블을
    갱신한다. KOLAS는 measurement_id가 첫 인자다.
    """

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        measurement_id = args[0] if args else kwargs.get("measurement_id")
        if not measurement_id:
            return
        try:
            _run(_mark_failed(measurement_id))
        except Exception:
            # 상태 표시에 실패해도 원래 예외를 덮지 않는다
            logger.warning("kolas_status_update_failed", measurement_id=measurement_id)


def _run(coro):
    """worker 공유 이벤트 루프에서 코루틴을 돌린다.

    asyncio.run()은 새 루프를 만들어 공유 루프에 묶인 asyncpg 커넥션과 충돌한다
    (max_tasks_per_child > 1인 worker-eval에서 실제로 발생했다).
    """
    from core.tasks.worker_deps import get_worker_event_loop

    return get_worker_event_loop().run_until_complete(coro)


async def _mark_failed(measurement_id: str) -> None:
    from core.models.kolas import KolasMeasurement
    from core.tasks.worker_deps import init_m2_worker_deps

    session_factory, *_ = init_m2_worker_deps()
    async with session_factory() as session:
        measurement = await session.get(KolasMeasurement, UUID(measurement_id))
        if measurement is None:
            return
        measurement.status = "failed"
        await session.commit()


@celery_app.task(
    bind=True,
    name="m2.kolas_collect",
    base=_KolasTaskBase,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=3,
    expires=TASK_EXPIRES_SECONDS,
)
def kolas_collect(
    self,
    measurement_id: str,
    agent_base_url: str,
    offset: int = 0,
    limit: int | None = None,
    collection_config: dict | None = None,
) -> dict:
    """설계 2.2의 4단계 — Agent 응답을 배치로 수집한다.

    남은 시나리오가 있으면 다음 offset을 스스로 큐에 넣는다. 끝났으면 넣지 않는다.

    Args:
        measurement_id: 측정 UUID (str).
        agent_base_url: test-agent 기본 URL.
        offset: 이번 배치의 시작 위치.
        limit: 배치 크기. None이면 DEFAULT_COLLECT_BATCH_SIZE.
        collection_config: CollectionConfig 필드 (호출자 신원 등). JSON으로 넘어온다.

    Returns:
        dict: 진행 상황 (collected, total_collected, total_scenarios, completed).
    """
    batch_size = limit or DEFAULT_COLLECT_BATCH_SIZE
    progress = _run(
        _collect_batch(
            measurement_id=measurement_id,
            agent_base_url=agent_base_url,
            offset=offset,
            limit=batch_size,
            collection_config=collection_config,
        )
    )

    if not progress["completed"]:
        kolas_collect.apply_async(
            args=(measurement_id, agent_base_url),
            kwargs={
                "offset": offset + batch_size,
                "limit": batch_size,
                "collection_config": collection_config,
            },
        )
        logger.info(
            "kolas_collect_next_batch_queued",
            measurement_id=measurement_id,
            next_offset=offset + batch_size,
        )

    return progress


async def _collect_batch(
    measurement_id: str,
    agent_base_url: str,
    offset: int,
    limit: int,
    collection_config: dict | None,
) -> dict:
    from core.adapters.test_agent_client import TestAgentClient
    from core.tasks.worker_deps import init_m2_worker_deps
    from modules.m2.kolas_schemas import CollectionConfig
    from modules.m2.kolas_service import KolasService

    session_factory, *_ = init_m2_worker_deps()
    client = TestAgentClient(base_url=agent_base_url)
    config = CollectionConfig(**collection_config) if collection_config else None

    async with session_factory() as session:
        service = KolasService(session)
        progress = await service.collect_batch(
            UUID(measurement_id),
            client,
            config,
            offset=offset,
            limit=limit,
        )

    return {
        "measurement_id": progress.measurement_id,
        "collected": progress.collected,
        "total_collected": progress.total_collected,
        "total_scenarios": progress.total_scenarios,
        "completed": progress.completed,
    }


@celery_app.task(
    bind=True,
    name="m2.kolas_score",
    base=_KolasTaskBase,
    expires=TASK_EXPIRES_SECONDS,
)
def kolas_score(self, measurement_id: str, max_concurrency: int = 1) -> dict:
    """설계 2.2의 6단계 — 저장된 응답을 한 번에 채점한다.

    재시도하지 않는다. 500건 채점은 1시간 규모이고 채점 LLM 호출 비용이 붙으므로,
    자동 재시도는 같은 실패를 비싸게 반복한다. 실패는 failed로 남기고 사람이 판단한다.

    Args:
        measurement_id: 측정 UUID (str).
        max_concurrency: promptfoo 동시 실행 수. 1을 벗어나면 시간 항등식이 깨진다.

    Returns:
        dict: 측정 요약 (status, loss, speed, overhead).
    """
    if max_concurrency != 1:
        # 병렬이면 LLM 구간 합집합이 wall-clock을 넘고 케이스 경계도 못 잡는다
        raise EvaluationError(
            message="채점은 직렬로만 수행한다 (max_concurrency=1)",
            error_code="KOLAS_SCORING_CONCURRENCY_INVALID",
            details={"max_concurrency": max_concurrency},
        )

    return _run(_score_measurement(measurement_id))


async def _score_measurement(measurement_id: str) -> dict:
    from core.tasks.worker_deps import init_m2_worker_deps
    from modules.m2.kolas_service import KolasService

    session_factory, _storage, _ragas, promptfoo_adapter, _cost = init_m2_worker_deps()

    async with session_factory() as session:
        service = KolasService(session)
        summary = await service.score_measurement(UUID(measurement_id), promptfoo_adapter)

    return summary.model_dump(mode="json")
