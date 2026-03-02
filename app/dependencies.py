"""FastAPI 의존성 주입.

Settings 싱글턴, DB 세션, StorageAdapter, AutoRAGAdapter, RAGASAdapter,
PromptfooAdapter, LLMCostTracker 등 공통 의존성을 제공한다.
"""

from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.database import get_async_session, get_session_factory
from core.middleware.cost_tracker import LLMCostTracker
from modules.m2.redteam import M2RedTeamRunner  # noqa: F401 — Story 3.5 라우터에서 사용 예정
from modules.m3.analyzer import M3Analyzer
from modules.m3.report_service import M3ReportService
from modules.m3.service import M3Service


@lru_cache
def get_settings() -> Settings:
    """Settings 싱글턴 인스턴스를 반환한다.

    @lru_cache로 한 번만 생성하고 이후 동일 인스턴스를 재사용한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return Settings()


@lru_cache
def get_storage_adapter() -> StorageAdapter:
    """StorageAdapter 싱글턴 인스턴스를 반환한다.

    Settings에서 S3 설정을 가져와 StorageAdapter를 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    settings = get_settings()
    return StorageAdapter(
        endpoint_url=settings.s3_endpoint_url,
        access_key=settings.s3_access_key.get_secret_value(),
        secret_key=settings.s3_secret_key.get_secret_value(),
        default_bucket=settings.s3_bucket_name,
    )


@lru_cache
def get_autorag_adapter() -> AutoRAGAdapter:
    """AutoRAGAdapter 싱글턴 인스턴스를 반환한다.

    StorageAdapter와 Settings에서 기본 버킷을 가져와 AutoRAGAdapter를 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    storage_adapter = get_storage_adapter()
    settings = get_settings()
    return AutoRAGAdapter(
        storage_adapter=storage_adapter,
        default_bucket=settings.s3_bucket_name,
    )


@lru_cache
def get_ragas_adapter() -> RAGASAdapter:
    """RAGASAdapter 싱글턴 인스턴스를 반환한다.

    RAGASAdapter는 무의존 생성이므로 인자 없이 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return RAGASAdapter()


@lru_cache
def get_cost_tracker() -> LLMCostTracker:
    """LLMCostTracker 싱글턴 인스턴스를 반환한다.

    get_session_factory()를 통해 async_sessionmaker를 가져와
    LLMCostTracker를 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    session_factory = get_session_factory()
    return LLMCostTracker(session_factory=session_factory)


@lru_cache
def get_promptfoo_adapter() -> PromptfooAdapter:
    """PromptfooAdapter 싱글턴 인스턴스를 반환한다.

    Settings에서 promptfoo_path와 promptfoo_timeout을 가져와 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    settings = get_settings()
    return PromptfooAdapter(
        promptfoo_path=settings.promptfoo_path,
        default_timeout=settings.promptfoo_timeout,
    )


@lru_cache
def get_m3_analyzer() -> M3Analyzer:
    """M3Analyzer 싱글턴 인스턴스를 반환한다.

    기본 임계값(0.7)으로 M3Analyzer를 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return M3Analyzer()


@lru_cache
def get_m3_report_service() -> M3ReportService:
    """M3ReportService 싱글턴 인스턴스를 반환한다.

    M3ReportService는 무의존 생성이므로 인자 없이 생성한다.
    @lru_cache로 앱 수명 동안 하나의 인스턴스를 유지한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return M3ReportService()


def get_m3_service() -> M3Service:
    """M3Service 인스턴스를 반환한다.

    AutoRAGAdapter, StorageAdapter, M3Analyzer를 주입하여 M3Service를 생성한다.
    매 요청마다 새 인스턴스를 생성한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.

    NOTE: @lru_cache를 제거 — 테스트에서 patch("modules.m3.service.M3Service")가
    동적으로 M3Service 클래스를 교체할 수 있도록 런타임 참조를 사용한다.
    """
    import modules.m3.service as _m3_svc

    autorag_adapter = get_autorag_adapter()
    storage_adapter = get_storage_adapter()
    analyzer = get_m3_analyzer()
    return _m3_svc.M3Service(
        autorag_adapter=autorag_adapter,
        storage_adapter=storage_adapter,
        analyzer=analyzer,
    )


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """DB 세션을 yield하는 FastAPI 의존성.

    FastAPI 라우터에서 Depends(get_db_session) 형태로 사용한다.
    테스트에서 app.dependency_overrides[get_db_session]로 교체 가능하다.

    Yields:
        AsyncSession 인스턴스.
    """
    async for session in get_async_session():
        yield session
