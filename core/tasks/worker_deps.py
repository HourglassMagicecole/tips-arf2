"""Celery Worker 프로세스 DI 의존성 초기화.

모든 Celery task 파일에서 공통으로 필요한 인프라(DB, S3, CostTracker)를
한 곳에서 초기화한다. 모듈별 어댑터/서비스는 각 팩토리 함수에서 추가한다.

worker_process_init signal에서 preload_common_deps()를 호출하면,
_common_deps_cache에 캐시되어 이후 init_m*_worker_deps()에서 재사용된다.
"""

import os

import structlog

logger = structlog.get_logger(__name__)

# worker_process_init에서 사전 초기화된 공통 의존성 캐시
_common_deps_cache: dict | None = None
# worker 프로세스 전체에서 공유하는 이벤트 루프 (asyncio.run() 대신 사용)
_worker_event_loop = None


def preload_common_deps(warmup_db: bool = False) -> None:
    """worker_process_init에서 호출하여 공통 의존성을 사전 초기화한다.

    Args:
        warmup_db: True면 공유 이벤트 루프에서 DB 커넥션 워밍업 실행.
                   worker-eval(max_tasks_per_child>1)에서만 True로 호출.
                   worker(heavy, max_tasks_per_child=1)에서는 False (asyncio.run 충돌 방지).
    """
    global _common_deps_cache  # noqa: PLW0603
    _common_deps_cache = _init_common_deps()
    if warmup_db:
        try:
            loop = get_worker_event_loop()

            async def _warmup():
                async with _common_deps_cache["session_factory"]() as session:
                    from sqlalchemy import text

                    await session.execute(text("SELECT 1"))

            loop.run_until_complete(_warmup())
        except Exception:
            logger.warning("db_warmup_failed")


def get_worker_event_loop():
    """worker 프로세스 공유 이벤트 루프를 반환한다.

    asyncio.run() 대신 이 루프를 사용하면 DB 커넥션이 루프 간 충돌하지 않는다.
    max_tasks_per_child > 1인 worker에서 필수.
    """
    import asyncio

    global _worker_event_loop  # noqa: PLW0603
    if _worker_event_loop is None or _worker_event_loop.is_closed():
        _worker_event_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_event_loop)
    return _worker_event_loop


def _init_common_deps() -> dict:
    """모든 Worker에서 공통으로 사용하는 의존성을 생성한다.

    Returns:
        dict: session_factory, storage_adapter, cost_tracker
    """
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker

    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"))
    session_factory = get_session_factory()
    storage_adapter = StorageAdapter(
        endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
        access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    cost_tracker = LLMCostTracker(session_factory=session_factory)
    return {
        "session_factory": session_factory,
        "storage_adapter": storage_adapter,
        "cost_tracker": cost_tracker,
    }


def get_common_worker_deps() -> dict:
    """공통 의존성(session_factory·storage_adapter·cost_tracker)만. 사전 초기화 캐시가 있으면 그것.

    회차 생성·시스템 판정(m1.round·m1.judge)은 DB 세션만 쓴다 — init_m1_worker_deps처럼 AutoRAG
    어댑터까지 만들면 boto3 import(실측 4.1초)가 태스크 창에 들어올 수 있다(2026-09-04).
    """
    return _common_deps_cache if _common_deps_cache is not None else _init_common_deps()


def init_m1_worker_deps() -> dict:
    """M1 Worker 의존성: 공통 + AutoRAG + Settings.

    Returns:
        dict: session_factory, storage_adapter, cost_tracker, autorag_adapter, settings
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.config import get_settings

    common = _common_deps_cache if _common_deps_cache is not None else _init_common_deps()
    settings = get_settings()
    autorag_adapter = AutoRAGAdapter(
        storage_adapter=common["storage_adapter"],
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    return {
        **common,
        "autorag_adapter": autorag_adapter,
        "settings": settings,
    }


def init_m2_worker_deps():
    """M2 Worker 의존성: 공통 + RAGAS + Promptfoo.

    Returns:
        tuple: (session_factory, storage_adapter, ragas_adapter, promptfoo_adapter, cost_tracker)
    """
    from core.adapters.promptfoo_adapter import PromptfooAdapter
    from core.adapters.ragas_adapter import RAGASAdapter

    common = _common_deps_cache if _common_deps_cache is not None else _init_common_deps()
    ragas_adapter = RAGASAdapter()
    promptfoo_adapter = PromptfooAdapter()
    return (
        common["session_factory"],
        common["storage_adapter"],
        ragas_adapter,
        promptfoo_adapter,
        common["cost_tracker"],
    )


def init_m3_worker_deps() -> dict:
    """M3 Worker 의존성: 공통 + AutoRAG + M3Service.

    Returns:
        dict: session_factory, service, storage_adapter, cost_tracker, autorag_adapter, ragas_adapter,
            m2_evaluator_factory
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.adapters.ragas_adapter import RAGASAdapter
    from modules.m3.analyzer import M3Analyzer
    from modules.m3.service import M3Service

    common = _common_deps_cache if _common_deps_cache is not None else _init_common_deps()
    autorag_adapter = AutoRAGAdapter(
        storage_adapter=common["storage_adapter"],
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    ragas_adapter = RAGASAdapter()
    analyzer = M3Analyzer()
    service = M3Service(
        autorag_adapter=autorag_adapter,
        storage_adapter=common["storage_adapter"],
        analyzer=analyzer,
    )

    def m2_evaluator_factory(session):
        """필요 시점에만 M2 evaluator를 생성한다."""
        from modules.m2.evaluator import M2Evaluator

        return M2Evaluator(
            session=session,
            storage_adapter=common["storage_adapter"],
            ragas_adapter=ragas_adapter,
            cost_tracker=common["cost_tracker"],
        )

    # ---- LLM 트랙 의존 (PLAN_m3-kolas-stage3.md Task E) ----

    def test_agent_client_factory():
        """test-agent 클라이언트. base_url은 settings에서 (kolas 측정과 같은 대상)."""
        from core.adapters.test_agent_client import TestAgentClient
        from core.config import get_settings

        return TestAgentClient(base_url=get_settings().test_agent_url)

    def kolas_judge_factory():
        """채점기. 스레드마다 하나씩 만들어 쓴다 (인스턴스 상태가 있어 공유 불가)."""
        from core.adapters.kolas_judge import KolasJudge

        return KolasJudge()

    def resolve_assertion(assertion: dict) -> dict:
        """축 규약 ref를 문장으로 푼다. modules/m2 import는 core(여기)에서만."""
        from modules.m2.kolas_rubrics import resolve

        return resolve(assertion)

    return {
        **common,
        "autorag_adapter": autorag_adapter,
        "ragas_adapter": ragas_adapter,
        "service": service,
        "m2_evaluator_factory": m2_evaluator_factory,
        "test_agent_client_factory": test_agent_client_factory,
        "kolas_judge_factory": kolas_judge_factory,
        "resolve_assertion": resolve_assertion,
    }


def init_pipeline_worker_deps() -> dict:
    """Pipeline Worker 의존성: 공통 + AutoRAG.

    Returns:
        dict: session_factory, storage_adapter, autorag_adapter, cost_tracker
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter

    common = _common_deps_cache if _common_deps_cache is not None else _init_common_deps()
    autorag_adapter = AutoRAGAdapter(
        storage_adapter=common["storage_adapter"],
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    return {
        **common,
        "autorag_adapter": autorag_adapter,
    }
