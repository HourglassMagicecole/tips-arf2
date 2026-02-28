"""FastAPI 의존성 주입.

Settings 싱글턴, DB 세션 등 공통 의존성을 제공한다.
"""

from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession

from core.config import Settings
from core.database import get_async_session


@lru_cache
def get_settings() -> Settings:
    """Settings 싱글턴 인스턴스를 반환한다.

    @lru_cache로 한 번만 생성하고 이후 동일 인스턴스를 재사용한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return Settings()


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """DB 세션을 yield하는 FastAPI 의존성.

    FastAPI 라우터에서 Depends(get_db_session) 형태로 사용한다.
    테스트에서 app.dependency_overrides[get_db_session]로 교체 가능하다.

    Yields:
        AsyncSession 인스턴스.
    """
    async for session in get_async_session():
        yield session
