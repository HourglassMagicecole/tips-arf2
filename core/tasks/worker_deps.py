"""Celery Worker 프로세스 DI 의존성 초기화.

모든 Celery task 파일에서 공통으로 필요한 인프라(DB, S3, CostTracker)를
한 곳에서 초기화한다. 모듈별 어댑터/서비스는 각 팩토리 함수에서 추가한다.
"""

import os

import structlog

logger = structlog.get_logger(__name__)


def _init_common_deps() -> dict:
    """모든 Worker에서 공통으로 사용하는 의존성을 생성한다.

    Returns:
        dict: session_factory, storage_adapter, cost_tracker
    """
    from core.adapters.storage_adapter import StorageAdapter
    from core.database import get_session_factory, init_db
    from core.middleware.cost_tracker import LLMCostTracker

    init_db(os.getenv("DATABASE_URL", "postgresql://localhost:5432/tips_arf2"), use_null_pool=True)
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


def init_m1_worker_deps() -> dict:
    """M1 Worker 의존성: 공통 + AutoRAG + Settings.

    Returns:
        dict: session_factory, storage_adapter, cost_tracker, autorag_adapter, settings
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter
    from core.config import get_settings

    common = _init_common_deps()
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

    common = _init_common_deps()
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

    common = _init_common_deps()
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

    return {
        **common,
        "autorag_adapter": autorag_adapter,
        "ragas_adapter": ragas_adapter,
        "service": service,
        "m2_evaluator_factory": m2_evaluator_factory,
    }


def init_pipeline_worker_deps() -> dict:
    """Pipeline Worker 의존성: 공통 + AutoRAG.

    Returns:
        dict: session_factory, storage_adapter, autorag_adapter, cost_tracker
    """
    from core.adapters.autorag_adapter import AutoRAGAdapter

    common = _init_common_deps()
    autorag_adapter = AutoRAGAdapter(
        storage_adapter=common["storage_adapter"],
        default_bucket=os.getenv("S3_BUCKET_NAME", "tips-arf2"),
    )
    return {
        **common,
        "autorag_adapter": autorag_adapter,
    }
