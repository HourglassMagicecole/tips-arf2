"""KOLAS 측정 Celery 작업 — 수집과 채점.

비즈니스 로직은 없다. KolasService를 부르는 것만 한다 (project-context 6장).

**수집은 배치를 자기 연쇄로 돈다.** 배치 10개를 한꺼번에 큐에 넣으면 worker-eval의
4개 프로세스가 동시에 test-agent를 두드린다. 수집은 순차여야 세션이 섞이지 않고,
실패해도 마지막 offset부터 재개할 수 있다.

**채점은 나누지 않는다.** 나누면 실행 단위 머리·꼬리가 배치 수만큼 늘어 속도 지표가
프레임워크 성능이 아니라 배치를 몇 개로 쪼갰는지의 결과가 된다 (설계 3장).

재배달 방어 -- task_acks_late=True라 1시간짜리 채점은 브로커의 visibility_timeout
(기본 3600초)을 넘겨 다른 워커에 재배달된다. expires를 visibility_timeout보다 짧게
두면, 되살아난 복제본은 실행 전에 폐기된다. 원본은 제출 직후 실행되므로 영향이 없다.
m2_tasks.py의 좀비 태스크 방어와 같은 구조다.
"""

import os
from datetime import datetime
from uuid import UUID

import structlog
from celery.signals import worker_init

from core.config import KST
from core.exceptions import EvaluationError
from core.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)

# visibility_timeout(3600s)보다 짧아야 재배달분이 확실히 폐기된다
TASK_EXPIRES_SECONDS = int(os.getenv("M2_TASK_EXPIRES_SECONDS", "1800"))

# 배치 1회의 크기. 건당 Agent 왕복 1회다.
#
# 진행률은 배치 단위로만 움직인다 -- 배치가 끝나야 커밋되기 때문이다. 50건이면 수 분
# 동안 화면이 0에서 멈춰 있어 수집이 도는지 알 수 없었다. 10건이면 수십 초마다 갱신된다.
# 배치를 늘려도 얻는 것은 태스크 재큐잉 몇 십 밀리초뿐이고, 수집 시간은 속도 지표에
# 들어가지 않는다 (설계 2.3).
DEFAULT_COLLECT_BATCH_SIZE = int(os.getenv("M2_COLLECT_BATCH_SIZE", "10"))


# 워커가 죽었을 때 갇히는 상태와, 되돌릴 상태.
#
# scoring은 판정이 이미 끝난 뒤의 단계라 awaiting_verdict로 되돌린다. pending으로
# 되돌리면 끝난 수집을 처음부터 다시 하게 된다.
ORPHANED_STATUS_RESET: tuple[tuple[str, str], ...] = (
    ("collecting", "pending"),
    ("scoring", "awaiting_verdict"),
)


async def reset_orphaned_measurements(session) -> dict[str, int]:
    """진행 중인 것으로 남은 측정을 되돌린다. 되돌린 건수를 상태별로 돌려준다.

    수집·채점 결과는 건드리지 않는다. 상태만 되돌리므로 이미 모은 응답은 남고,
    다시 시작하면 그 자리에서 덮어쓴다.
    """
    from sqlalchemy import update

    from core.models.kolas import KolasMeasurement

    reset: dict[str, int] = {}
    for stuck, restored in ORPHANED_STATUS_RESET:
        result = await session.execute(
            update(KolasMeasurement).where(KolasMeasurement.status == stuck).values(status=restored)
        )
        if result.rowcount:
            reset[stuck] = result.rowcount
    await session.commit()
    return reset


async def _reset_orphaned_on_startup() -> dict[str, int]:
    from core.database import close_db, get_session_factory, init_db

    # NullPool로 열고 반드시 닫는다. MainProcess에서 커넥션을 풀에 남기면 prefork
    # 자식이 그 소켓을 물려받아 깨진다.
    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"), use_null_pool=True)
    try:
        async with get_session_factory()() as session:
            return await reset_orphaned_measurements(session)
    finally:
        await close_db()


@worker_init.connect
def reset_orphaned_measurements_on_startup(**kwargs):
    """워커가 기동하면 갇힌 측정을 풀어준다.

    워커가 강제 종료되면(재배포·OOM·docker restart) _KolasTaskBase.on_failure가
    불리지 않는다. 예외가 아니라 프로세스가 사라진 것이기 때문이다. 그래서 status는
    collecting/scoring에 남는데, 화면은 그 상태를 "도는 중"으로 읽어 버튼을 잠근다 --
    아무도 진행하지 않는 측정을 다시 시작할 수 없게 된다.

    evaluation 큐를 듣는 워커는 worker-eval 하나뿐이므로(docker-compose.yml), 이 워커가
    기동하는 시점에 살아 있는 kolas 태스크는 없다. WORKER_EVAL로 가드하는 것은 다른
    워커(default/optimization)가 재시작할 때 남이 돌리는 측정을 되돌리지 않기 위해서다.

    asyncio.run()을 쓴다. 공유 루프(_run)를 여기서 만들면 fork된 자식이 부모의 루프
    객체를 물려받는다.
    """
    if os.getenv("WORKER_EVAL", "") != "1":
        return

    import asyncio

    try:
        reset = asyncio.run(_reset_orphaned_on_startup())
    except Exception as exc:
        # 정리에 실패해도 워커는 떠야 한다. 태스크 처리와는 무관한 청소다
        logger.warning("kolas_orphan_reset_failed", error=str(exc))
        return

    if reset:
        logger.info("kolas_orphaned_measurements_reset", reset=reset)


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
        max_concurrency: 채점 동시 실행 수. 1을 벗어나면 시간 항등식이 깨진다. 채점기는
            직렬로만 돌며, 이 인자는 호출자가 다른 값을 넣는 것을 막는 문이다.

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


def _tidy_times(value):
    """태스크 반환값의 시간 표기를 로그에서 읽기 좋게 -- ms는 한 자리, 시각은 밀리초까지 KST.

    Celery가 성공 줄에 반환값을 그대로 붙인다. 정확한 값은 DB와 API에 있다.
    """
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key.endswith("_ms") and isinstance(item, (int, float)):
                out[key] = round(item, 1)
            elif key.endswith("_at") and isinstance(item, str) and "T" in item:
                out[key] = datetime.fromisoformat(item).astimezone(KST).isoformat(timespec="milliseconds")
            else:
                out[key] = _tidy_times(item)
        return out
    if isinstance(value, list):
        return [_tidy_times(item) for item in value]
    return value


async def _score_measurement(measurement_id: str) -> dict:
    from core.tasks.worker_deps import init_m2_worker_deps
    from modules.m2.kolas_service import KolasService

    session_factory, *_ = init_m2_worker_deps()

    async with session_factory() as session:
        service = KolasService(session)
        summary = await service.score_measurement(UUID(measurement_id))

    return _tidy_times(summary.model_dump(mode="json"))
