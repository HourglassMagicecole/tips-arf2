"""Acceptance 테스트 공통 픽스처.

비동기 API 엔드포인트 테스트에서 DB/Storage 의존성을 Mock으로 대체한다.
ASGITransport + AsyncClient 사용 시 lifespan에서 실제 DB 초기화가
시도되는 것을 방지한다.
"""

import pytest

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
