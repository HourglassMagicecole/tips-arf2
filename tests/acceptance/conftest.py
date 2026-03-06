"""Acceptance 테스트 공통 픽스처.

비동기 API 엔드포인트 테스트에서 DB/Storage 의존성을 Mock으로 대체한다.
ASGITransport + AsyncClient 사용 시 lifespan에서 실제 DB 초기화가
시도되는 것을 방지한다.
"""

import asyncio
from collections.abc import AsyncGenerator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from core.config import Settings
from core.database import init_db


@pytest.fixture(autouse=True)
def _ensure_db_initialized():
    """테스트 환경에서 DB 엔진/세션 팩토리를 초기화한다.

    ASGITransport + AsyncClient로 FastAPI 앱에 요청할 때,
    lifespan이 정상적으로 init_db()를 호출하지 못하는 환경을 대비하여
    SQLite in-memory DB로 초기화한다.
    실제 DB 연결은 발생하지 않으며, 세션이 필요한 테스트는
    app.dependency_overrides 또는 patch로 세션을 대체한다.
    """
    try:
        from core.database import get_session_factory

        get_session_factory()
    except RuntimeError:
        # DB가 초기화되지 않은 경우 SQLite in-memory로 초기화
        init_db("sqlite+aiosqlite:///:memory:")


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    """Acceptance 테스트용 FastAPI TestClient.

    SQLite in-memory DB로 테이블을 생성하고 get_db_session을 오버라이드한다.
    CRUD 인수 테스트 등 실제 DB 접근이 필요한 테스트에서 사용한다.
    """
    from app.main import create_app
    from tests.conftest import sqlite_create_all_safe

    # SQLite in-memory 엔진 + 테이블 생성
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    loop = asyncio.new_event_loop()
    try:

        async def _create_tables():
            async with engine.begin() as conn:
                await conn.run_sync(sqlite_create_all_safe)

        loop.run_until_complete(_create_tables())
    finally:
        loop.close()

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async def _override_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    application = create_app(settings=test_settings)
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_db_session] = _override_db_session

    return TestClient(application)
