"""core/database.py 단위 테스트.

SQLAlchemy 2.0 async 엔진, 세션 팩토리, 세션 제공 함수를 검증한다.
테스트에서는 SQLite in-memory(aiosqlite)를 사용하여 실제 PostgreSQL 없이 검증한다.
"""

import importlib
import inspect

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker


class TestGetAsyncDatabaseUrl:
    """get_async_database_url() URL 접두사 변환 검증."""

    def test_converts_postgresql_to_asyncpg(self) -> None:
        """postgresql:// → postgresql+asyncpg:// 변환."""
        from core.database import get_async_database_url

        url = "postgresql://user:pass@localhost:5432/db"
        result = get_async_database_url(url)
        assert result == "postgresql+asyncpg://user:pass@localhost:5432/db"

    def test_no_double_conversion(self) -> None:
        """이미 postgresql+asyncpg:// 인 경우 중복 변환하지 않음."""
        from core.database import get_async_database_url

        url = "postgresql+asyncpg://user:pass@localhost:5432/db"
        result = get_async_database_url(url)
        assert result == "postgresql+asyncpg://user:pass@localhost:5432/db"

    def test_sqlite_url_unchanged(self) -> None:
        """sqlite URL은 변환하지 않음."""
        from core.database import get_async_database_url

        url = "sqlite+aiosqlite:///:memory:"
        result = get_async_database_url(url)
        assert result == "sqlite+aiosqlite:///:memory:"

    def test_empty_string(self) -> None:
        """빈 문자열은 그대로 반환."""
        from core.database import get_async_database_url

        result = get_async_database_url("")
        assert result == ""


class TestInitDb:
    """init_db() 엔진 및 세션 팩토리 초기화 검증."""

    def test_init_db_accepts_url_parameter(self) -> None:
        """init_db는 url 파라미터를 받는다."""
        from core.database import init_db

        sig = inspect.signature(init_db)
        params = list(sig.parameters.keys())
        assert "url" in params

    def test_init_db_returns_none(self) -> None:
        """init_db는 None을 반환한다."""
        from core.database import init_db

        sig = inspect.signature(init_db)
        assert sig.return_annotation in (None, inspect.Parameter.empty, type(None))

    def test_init_db_creates_engine(self) -> None:
        """init_db 호출 후 get_engine이 엔진을 반환한다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        engine = get_engine()
        assert engine is not None
        assert isinstance(engine, AsyncEngine)

    def test_init_db_creates_session_factory(self) -> None:
        """init_db 호출 후 get_session_factory가 팩토리를 반환한다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_session_factory, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        factory = get_session_factory()
        assert factory is not None
        assert isinstance(factory, async_sessionmaker)

    def test_init_db_reinitialize_with_different_url(self) -> None:
        """init_db를 다른 URL로 재호출할 수 있다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        engine1 = get_engine()
        init_db("sqlite+aiosqlite:///")
        engine2 = get_engine()
        # 다른 엔진이어야 함
        assert engine1 is not engine2

    def test_init_db_disposes_previous_engine_on_reinit(self) -> None:
        """init_db 재호출 시 이전 엔진이 동기적으로 dispose된다."""
        from unittest.mock import patch

        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        engine1 = get_engine()

        # 이전 엔진의 sync_engine.dispose()가 호출되는지 확인
        with patch.object(engine1.sync_engine, "dispose", wraps=engine1.sync_engine.dispose) as mock_dispose:
            init_db("sqlite+aiosqlite:///:memory:")
            mock_dispose.assert_called_once()

        engine2 = get_engine()
        # 새 엔진으로 교체되었는지 확인
        assert engine1 is not engine2

    def test_init_db_with_null_pool(self) -> None:
        """use_null_pool=True이면 NullPool이 사용된다."""
        import core.database

        importlib.reload(core.database)
        from sqlalchemy.pool import NullPool

        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:", use_null_pool=True)
        engine = get_engine()
        assert isinstance(engine.pool, NullPool)


class TestGetEngineBeforeInit:
    """초기화 전 get_engine/get_session_factory 호출 시 RuntimeError 검증."""

    def test_get_engine_raises_runtime_error(self) -> None:
        """초기화 전 get_engine 호출 시 RuntimeError 발생."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_engine

        with pytest.raises(RuntimeError, match="[Dd]atabase.*not.*initialized|[Cc]all init_db"):
            get_engine()

    def test_get_session_factory_raises_runtime_error(self) -> None:
        """초기화 전 get_session_factory 호출 시 RuntimeError 발생."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_session_factory

        with pytest.raises(RuntimeError, match="[Dd]atabase.*not.*initialized|[Cc]all init_db"):
            get_session_factory()


class TestGetAsyncSession:
    """get_async_session() 세션 제공 함수 검증."""

    def test_is_async_generator_function(self) -> None:
        """get_async_session은 async generator 함수이다."""
        from core.database import get_async_session

        assert inspect.isasyncgenfunction(get_async_session)

    @pytest.mark.asyncio
    async def test_yields_async_session(self) -> None:
        """get_async_session이 AsyncSession을 yield한다."""
        import core.database

        importlib.reload(core.database)
        from core.database import get_async_session, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        async for session in get_async_session():
            assert isinstance(session, AsyncSession)
            break


class TestCloseDb:
    """close_db() 정리 함수 검증."""

    @pytest.mark.asyncio
    async def test_close_db_exists_and_callable(self) -> None:
        """close_db 함수가 존재하고 호출 가능하다."""
        from core.database import close_db

        assert callable(close_db)

    @pytest.mark.asyncio
    async def test_close_db_disposes_engine(self) -> None:
        """close_db 호출 후 엔진과 세션 팩토리가 리셋된다."""
        import core.database

        importlib.reload(core.database)
        from core.database import close_db, get_engine, get_session_factory, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        await close_db()
        # close 후에는 _engine과 _session_factory가 None으로 리셋되어
        # get_engine/get_session_factory 호출 시 RuntimeError가 발생해야 한다
        with pytest.raises(RuntimeError, match="Database not initialized"):
            get_engine()
        with pytest.raises(RuntimeError, match="Database not initialized"):
            get_session_factory()


class TestDatabaseDoesNotImportSettings:
    """core/database.py가 Settings를 직접 import하지 않는지 검증."""

    def test_no_settings_import(self) -> None:
        """core/database.py에서 Settings를 직접 import하지 않는다."""
        from pathlib import Path

        source = Path(__file__).resolve().parent.parent.parent.parent / "core" / "database.py"
        content = source.read_text()
        assert "from core.config import Settings" not in content
        assert "from core.config import" not in content or "Settings" not in content
