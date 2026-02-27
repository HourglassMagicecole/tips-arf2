"""FastAPI 의존성 주입.

Settings 싱글턴, DB 세션 등 공통 의존성을 제공한다.
"""

from functools import lru_cache

from core.config import Settings


@lru_cache
def get_settings() -> Settings:
    """Settings 싱글턴 인스턴스를 반환한다.

    @lru_cache로 한 번만 생성하고 이후 동일 인스턴스를 재사용한다.
    테스트 시 app.dependency_overrides로 교체 가능하다.
    """
    return Settings()
