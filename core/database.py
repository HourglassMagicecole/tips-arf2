"""SQLAlchemy 2.0 async 엔진 및 세션 팩토리.

비동기 데이터베이스 접근을 위한 엔진, 세션 팩토리, 세션 제공 함수를 정의한다.
init_db(url)로 초기화하고, get_engine()/get_session_factory()로 접근한다.

app 계층에서 Settings.database_url을 꺼내 init_db(url)에 전달하는 방식으로
core → app 역참조를 방지한다 (ADR-001 준수).
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# 모듈 레벨 변수: 초기값 None (모듈 import 시 자동 초기화 금지)
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_async_database_url(url: str) -> str:
    """postgresql:// → postgresql+asyncpg:// 접두사 변환.

    SQLAlchemy async 엔진은 postgresql+asyncpg:// 접두사가 필요하다.
    이미 변환된 URL이나 다른 dialect(sqlite 등)은 그대로 반환한다.

    Args:
        url: 데이터베이스 URL 문자열.

    Returns:
        asyncpg 드라이버 접두사가 적용된 URL.
    """
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


def init_db(url: str, *, use_null_pool: bool = False) -> None:
    """엔진과 세션 팩토리를 초기화한다.

    app 계층에서 Settings.database_url을 추출하여 이 함수에 전달한다.
    dialect에 따라 엔진 옵션을 분기한다:
    - PostgreSQL: pool_size=5, max_overflow=10
    - SQLite: pooling 옵션 없이 생성 (aiosqlite 미지원)

    이전 엔진이 존재하면 동기적으로 dispose하여 연결 누수를 방지한다.

    Args:
        url: 데이터베이스 URL 문자열.
        use_null_pool: True이면 NullPool을 사용한다.
            Celery Worker처럼 asyncio.run() 후 이벤트 루프가 닫히는 환경에서
            asyncpg 연결 풀 정리 시 MissingGreenlet 에러를 방지한다.
    """
    global _engine, _session_factory

    # 이전 엔진이 존재하면 동기적으로 dispose하여 연결 누수 방지
    if _engine is not None:
        _engine.sync_engine.dispose()

    async_url = get_async_database_url(url)

    # dialect에 따른 조건부 엔진 옵션
    engine_kwargs: dict = {"echo": False}
    if use_null_pool:
        from sqlalchemy.pool import NullPool

        engine_kwargs["poolclass"] = NullPool
    elif "sqlite" not in async_url:
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10

    _engine = create_async_engine(async_url, **engine_kwargs)
    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


def get_engine() -> AsyncEngine:
    """초기화된 async 엔진을 반환한다.

    init_db() 호출 전에 사용하면 RuntimeError가 발생한다.

    Returns:
        AsyncEngine 인스턴스.

    Raises:
        RuntimeError: Database가 초기화되지 않은 경우.
    """
    if _engine is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """초기화된 async 세션 팩토리를 반환한다.

    init_db() 호출 전에 사용하면 RuntimeError가 발생한다.

    Returns:
        async_sessionmaker 인스턴스.

    Raises:
        RuntimeError: Database가 초기화되지 않은 경우.
    """
    if _session_factory is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _session_factory


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """AsyncSession을 yield하는 async generator.

    FastAPI Depends()에서 사용할 수 있다.
    블록 종료 시 session.close()가 자동 호출된다.

    Yields:
        AsyncSession 인스턴스.
    """
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def close_db() -> None:
    """엔진을 정리하고 모듈 변수를 리셋한다.

    앱 종료 시 호출하여 연결 풀을 정리한다.
    """
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
