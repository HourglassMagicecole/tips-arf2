"""Story 1.5 Acceptance Tests: PostgreSQL Database Setup.

Tests for AC-1 through AC-7 of Story 1.5.
These tests verify:
  - AC-1: SQLAlchemy 2.0 async engine + session factory (init_db, get_engine,
           get_session_factory, get_async_session, URL prefix conversion)
  - AC-2: FastAPI DI async session injection (get_db_session dependency)
  - AC-3: DeclarativeBase + TimestampMixin (id UUID PK, created_at, updated_at)
  - AC-4: experiments table ORM model (Experiment with name, description, status)
  - AC-5: Alembic async configuration (alembic.ini, alembic/env.py)
  - AC-6: Initial migration (experiments table in alembic/versions/)
  - AC-7: Data retention policy documentation

All tests are in RED phase - they will fail until Story 1.5 is implemented.
No Mocks are used; all tests verify real module imports, class attributes,
and file existence.
"""

import inspect
from pathlib import Path

import pytest

# Project root for file existence checks
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: SQLAlchemy 2.0 async engine + session factory
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AsyncEngineAndSessionFactory:
    """AC-1: SQLAlchemy 2.0 async engine and session factory in core/database.py.

    Given: Database connection is not configured
    When: core/database.py is implemented
    Then: create_async_engine, async_sessionmaker, get_async_session,
          init_db, get_engine, get_session_factory are available
    """

    # --- Module-level functions exist ---

    def test_ac1_init_db_importable(self) -> None:
        """AC-1: init_db function can be imported from core.database."""
        from core.database import init_db

        assert callable(init_db)

    def test_ac1_get_engine_importable(self) -> None:
        """AC-1: get_engine function can be imported from core.database."""
        from core.database import get_engine

        assert callable(get_engine)

    def test_ac1_get_session_factory_importable(self) -> None:
        """AC-1: get_session_factory function can be imported from core.database."""
        from core.database import get_session_factory

        assert callable(get_session_factory)

    def test_ac1_get_async_session_importable(self) -> None:
        """AC-1: get_async_session function can be imported from core.database."""
        from core.database import get_async_session

        assert callable(get_async_session)

    # --- URL prefix conversion ---

    def test_ac1_get_async_database_url_importable(self) -> None:
        """AC-1: get_async_database_url function can be imported from core.database."""
        from core.database import get_async_database_url

        assert callable(get_async_database_url)

    def test_ac1_url_prefix_conversion_postgresql(self) -> None:
        """AC-1: postgresql:// is converted to postgresql+asyncpg://."""
        from core.database import get_async_database_url

        url = "postgresql://user:pass@localhost:5432/db"
        result = get_async_database_url(url)
        assert result == "postgresql+asyncpg://user:pass@localhost:5432/db"

    def test_ac1_url_prefix_no_double_conversion(self) -> None:
        """AC-1: postgresql+asyncpg:// is not double-converted."""
        from core.database import get_async_database_url

        url = "postgresql+asyncpg://user:pass@localhost:5432/db"
        result = get_async_database_url(url)
        assert result == "postgresql+asyncpg://user:pass@localhost:5432/db"

    def test_ac1_url_prefix_sqlite_unchanged(self) -> None:
        """AC-1: sqlite URL is returned unchanged."""
        from core.database import get_async_database_url

        url = "sqlite+aiosqlite:///:memory:"
        result = get_async_database_url(url)
        assert result == "sqlite+aiosqlite:///:memory:"

    # --- init_db creates engine and session factory ---

    def test_ac1_init_db_accepts_url_string(self) -> None:
        """AC-1: init_db accepts a URL string parameter."""
        from core.database import init_db

        sig = inspect.signature(init_db)
        params = list(sig.parameters.keys())
        assert "url" in params, "init_db must accept 'url' parameter"

    def test_ac1_init_db_returns_none(self) -> None:
        """AC-1: init_db returns None (initializes module-level variables)."""
        from core.database import init_db

        sig = inspect.signature(init_db)
        # Return annotation should be None or empty
        assert sig.return_annotation in (None, inspect.Parameter.empty, type(None))

    # --- get_engine raises RuntimeError before init ---

    def test_ac1_get_engine_raises_before_init(self) -> None:
        """AC-1: get_engine raises RuntimeError when DB is not initialized."""
        # We need to ensure clean state by reloading the module
        import importlib

        import core.database

        importlib.reload(core.database)
        from core.database import get_engine

        with pytest.raises(RuntimeError, match="[Dd]atabase.*not.*initialized|[Cc]all init_db"):
            get_engine()

    def test_ac1_get_session_factory_raises_before_init(self) -> None:
        """AC-1: get_session_factory raises RuntimeError when DB is not initialized."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from core.database import get_session_factory

        with pytest.raises(RuntimeError, match="[Dd]atabase.*not.*initialized|[Cc]all init_db"):
            get_session_factory()

    # --- get_async_session is async generator ---

    def test_ac1_get_async_session_is_async_generator(self) -> None:
        """AC-1: get_async_session is an async generator function."""
        from core.database import get_async_session

        assert inspect.isasyncgenfunction(get_async_session)

    # --- init_db + get_engine integration (SQLite for testing) ---

    def test_ac1_init_db_with_sqlite_creates_engine(self) -> None:
        """AC-1: init_db with sqlite URL creates an engine that get_engine returns."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        engine = get_engine()
        # Engine should not be None
        assert engine is not None

    def test_ac1_init_db_with_sqlite_creates_session_factory(self) -> None:
        """AC-1: init_db with sqlite URL creates a session factory."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from core.database import get_session_factory, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        factory = get_session_factory()
        assert factory is not None

    # --- Engine pool settings conditional on dialect ---

    def test_ac1_engine_type_is_async_engine(self) -> None:
        """AC-1: get_engine returns an AsyncEngine instance."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from sqlalchemy.ext.asyncio import AsyncEngine

        from core.database import get_engine, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        engine = get_engine()
        assert isinstance(engine, AsyncEngine)

    # --- Session factory type check ---

    def test_ac1_session_factory_type(self) -> None:
        """AC-1: get_session_factory returns an async_sessionmaker."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from sqlalchemy.ext.asyncio import async_sessionmaker

        from core.database import get_session_factory, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        factory = get_session_factory()
        assert isinstance(factory, async_sessionmaker)

    # --- get_async_session yields AsyncSession ---

    @pytest.mark.asyncio
    async def test_ac1_get_async_session_yields_async_session(self) -> None:
        """AC-1: get_async_session yields an AsyncSession instance."""
        import importlib

        import core.database

        importlib.reload(core.database)
        from sqlalchemy.ext.asyncio import AsyncSession

        from core.database import get_async_session, init_db

        init_db("sqlite+aiosqlite:///:memory:")
        async for session in get_async_session():
            assert isinstance(session, AsyncSession)
            break  # Only need to verify the first yield


# ==============================================================================
# AC-2: FastAPI DI async session injection
# ==============================================================================


@pytest.mark.acceptance
class TestAC2FastAPIDependencyInjection:
    """AC-2: FastAPI DI for async DB session via app/dependencies.py.

    Given: core/database.py has get_async_session implemented
    When: app/dependencies.py adds get_db_session dependency
    Then: get_db_session is importable and usable as FastAPI Depends
    """

    def test_ac2_get_db_session_importable(self) -> None:
        """AC-2: get_db_session can be imported from app.dependencies."""
        from app.dependencies import get_db_session

        assert callable(get_db_session)

    def test_ac2_get_db_session_is_async_generator(self) -> None:
        """AC-2: get_db_session is an async generator function (for FastAPI Depends)."""
        from app.dependencies import get_db_session

        assert inspect.isasyncgenfunction(get_db_session)

    def test_ac2_get_db_session_return_type_annotation(self) -> None:
        """AC-2: get_db_session has AsyncSession-related return type annotation."""
        from app.dependencies import get_db_session

        # Check that the function has type annotations
        hints = inspect.signature(get_db_session).return_annotation
        # Should reference AsyncSession or AsyncGenerator
        hint_str = str(hints)
        assert "AsyncSession" in hint_str or "AsyncGenerator" in hint_str, (
            f"get_db_session return annotation should reference AsyncSession, got: {hint_str}"
        )

    def test_ac2_dependency_overrides_pattern(self) -> None:
        """AC-2: get_db_session can be used in FastAPI dependency_overrides.

        Verifies that get_db_session is a valid dependency key
        for app.dependency_overrides.
        """
        from app.dependencies import get_db_session
        from app.main import create_app
        from core.config import Settings

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        # Should be able to set override without error
        async def mock_session():
            yield None

        app.dependency_overrides[get_db_session] = mock_session
        assert get_db_session in app.dependency_overrides

        # Cleanup
        del app.dependency_overrides[get_db_session]


# ==============================================================================
# AC-3: DeclarativeBase + TimestampMixin
# ==============================================================================


@pytest.mark.acceptance
class TestAC3DeclarativeBaseAndTimestampMixin:
    """AC-3: DeclarativeBase and TimestampMixin in core/models/base.py.

    Given: No ORM models exist
    When: core/models/base.py is implemented
    Then: Base (DeclarativeBase subclass) and TimestampMixin
          (id UUID PK, created_at, updated_at) are defined
    """

    # --- Base class ---

    def test_ac3_base_importable(self) -> None:
        """AC-3: Base can be imported from core.models.base."""
        from core.models.base import Base

        assert Base is not None

    def test_ac3_base_is_declarative_base(self) -> None:
        """AC-3: Base inherits from SQLAlchemy 2.0 DeclarativeBase."""
        from sqlalchemy.orm import DeclarativeBase

        from core.models.base import Base

        assert issubclass(Base, DeclarativeBase)

    def test_ac3_base_has_metadata(self) -> None:
        """AC-3: Base has a metadata attribute (MetaData instance)."""
        from sqlalchemy import MetaData

        from core.models.base import Base

        assert hasattr(Base, "metadata")
        assert isinstance(Base.metadata, MetaData)

    # --- TimestampMixin ---

    def test_ac3_timestamp_mixin_importable(self) -> None:
        """AC-3: TimestampMixin can be imported from core.models.base."""
        from core.models.base import TimestampMixin

        assert TimestampMixin is not None

    def test_ac3_timestamp_mixin_has_id_attribute(self) -> None:
        """AC-3: TimestampMixin defines an 'id' attribute."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "id")

    def test_ac3_timestamp_mixin_has_created_at_attribute(self) -> None:
        """AC-3: TimestampMixin defines a 'created_at' attribute."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "created_at")

    def test_ac3_timestamp_mixin_has_updated_at_attribute(self) -> None:
        """AC-3: TimestampMixin defines an 'updated_at' attribute."""
        from core.models.base import TimestampMixin

        assert hasattr(TimestampMixin, "updated_at")

    def test_ac3_timestamp_mixin_id_is_uuid_primary_key(self) -> None:
        """AC-3: TimestampMixin.id is mapped as UUID primary key."""
        from core.models.base import Base, TimestampMixin

        # Create a concrete model to inspect column properties
        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_ac3_mixin_model"

        table = _TestModel.__table__
        id_col = table.c.id

        # Check primary key
        assert id_col.primary_key, "id column must be primary key"

        # Check UUID type
        col_type_name = type(id_col.type).__name__
        assert col_type_name in ("Uuid", "UUID"), f"id column type should be UUID, got {col_type_name}"

    def test_ac3_timestamp_mixin_created_at_is_datetime_with_timezone(self) -> None:
        """AC-3: TimestampMixin.created_at is DateTime(timezone=True)."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_ac3_created_at"

        table = _TestModel.__table__
        col = table.c.created_at

        assert hasattr(col.type, "timezone"), "created_at should be DateTime type"
        assert col.type.timezone is True, "created_at should have timezone=True"

    def test_ac3_timestamp_mixin_updated_at_is_datetime_with_timezone(self) -> None:
        """AC-3: TimestampMixin.updated_at is DateTime(timezone=True)."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_ac3_updated_at"

        table = _TestModel.__table__
        col = table.c.updated_at

        assert hasattr(col.type, "timezone"), "updated_at should be DateTime type"
        assert col.type.timezone is True, "updated_at should have timezone=True"

    def test_ac3_timestamp_mixin_created_at_has_server_default(self) -> None:
        """AC-3: TimestampMixin.created_at has server_default (func.now())."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_ac3_created_default"

        table = _TestModel.__table__
        col = table.c.created_at

        assert col.server_default is not None, "created_at must have server_default"

    def test_ac3_timestamp_mixin_updated_at_has_server_default(self) -> None:
        """AC-3: TimestampMixin.updated_at has server_default (func.now())."""
        from core.models.base import Base, TimestampMixin

        class _TestModel(TimestampMixin, Base):
            __tablename__ = "_test_ac3_updated_default"

        table = _TestModel.__table__
        col = table.c.updated_at

        assert col.server_default is not None, "updated_at must have server_default"

    # --- core/models/__init__.py exports ---

    def test_ac3_base_exported_from_models_init(self) -> None:
        """AC-3: Base is exported from core.models.__init__.py."""
        from core.models import Base

        assert Base is not None

    def test_ac3_timestamp_mixin_exported_from_models_init(self) -> None:
        """AC-3: TimestampMixin is exported from core.models.__init__.py."""
        from core.models import TimestampMixin

        assert TimestampMixin is not None


# ==============================================================================
# AC-4: experiments table ORM model
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ExperimentModel:
    """AC-4: Experiment ORM model in core/models/experiment.py.

    Given: Base and TimestampMixin are defined
    When: core/models/experiment.py is implemented
    Then: Experiment class with name, description, status columns
          and __tablename__ = "experiments" is defined
    """

    def test_ac4_experiment_importable(self) -> None:
        """AC-4: Experiment can be imported from core.models.experiment."""
        from core.models.experiment import Experiment

        assert Experiment is not None

    def test_ac4_experiment_tablename(self) -> None:
        """AC-4: Experiment.__tablename__ is 'experiments'."""
        from core.models.experiment import Experiment

        assert Experiment.__tablename__ == "experiments"

    def test_ac4_experiment_inherits_base(self) -> None:
        """AC-4: Experiment inherits from Base."""
        from core.models.base import Base
        from core.models.experiment import Experiment

        assert issubclass(Experiment, Base)

    def test_ac4_experiment_inherits_timestamp_mixin(self) -> None:
        """AC-4: Experiment inherits from TimestampMixin."""
        from core.models.base import TimestampMixin
        from core.models.experiment import Experiment

        assert issubclass(Experiment, TimestampMixin)

    def test_ac4_experiment_has_id_column(self) -> None:
        """AC-4: Experiment has 'id' column (from TimestampMixin)."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "id" in table.c, "Experiment must have 'id' column"

    def test_ac4_experiment_has_name_column(self) -> None:
        """AC-4: Experiment has 'name' column."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "name" in table.c, "Experiment must have 'name' column"

    def test_ac4_experiment_has_description_column(self) -> None:
        """AC-4: Experiment has 'description' column."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "description" in table.c, "Experiment must have 'description' column"

    def test_ac4_experiment_has_status_column(self) -> None:
        """AC-4: Experiment has 'status' column."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "status" in table.c, "Experiment must have 'status' column"

    def test_ac4_experiment_has_created_at_column(self) -> None:
        """AC-4: Experiment has 'created_at' column (from TimestampMixin)."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "created_at" in table.c, "Experiment must have 'created_at' column"

    def test_ac4_experiment_has_updated_at_column(self) -> None:
        """AC-4: Experiment has 'updated_at' column (from TimestampMixin)."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        assert "updated_at" in table.c, "Experiment must have 'updated_at' column"

    def test_ac4_experiment_name_is_string_255_not_nullable(self) -> None:
        """AC-4: Experiment.name is String(255), nullable=False."""
        from core.models.experiment import Experiment

        col = Experiment.__table__.c.name
        # Check type
        col_type_name = type(col.type).__name__
        assert col_type_name in ("String", "VARCHAR"), f"name type should be String, got {col_type_name}"
        assert col.type.length == 255, f"name length should be 255, got {col.type.length}"
        assert col.nullable is False, "name must be NOT NULL"

    def test_ac4_experiment_description_is_text_nullable(self) -> None:
        """AC-4: Experiment.description is Text, nullable=True."""
        from core.models.experiment import Experiment

        col = Experiment.__table__.c.description
        col_type_name = type(col.type).__name__
        assert col_type_name in ("Text", "TEXT"), f"description type should be Text, got {col_type_name}"
        assert col.nullable is True, "description must be nullable"

    def test_ac4_experiment_status_is_string_50_not_nullable(self) -> None:
        """AC-4: Experiment.status is String(50), nullable=False."""
        from core.models.experiment import Experiment

        col = Experiment.__table__.c.status
        col_type_name = type(col.type).__name__
        assert col_type_name in ("String", "VARCHAR"), f"status type should be String, got {col_type_name}"
        assert col.type.length == 50, f"status length should be 50, got {col.type.length}"
        assert col.nullable is False, "status must be NOT NULL"

    def test_ac4_experiment_status_default_created(self) -> None:
        """AC-4: Experiment.status has default value 'created'."""
        from core.models.experiment import Experiment

        col = Experiment.__table__.c.status
        # The default can be in column.default or column.server_default
        has_default = False
        if col.default is not None:
            default_val = col.default.arg
            if callable(default_val):
                default_val = default_val({})
            has_default = default_val == "created"
        if col.server_default is not None:
            has_default = has_default or "created" in str(col.server_default.arg)
        assert has_default, "status column must have default='created'"

    def test_ac4_experiment_id_is_uuid_primary_key(self) -> None:
        """AC-4: Experiment.id is UUID primary key (inherited from TimestampMixin)."""
        from core.models.experiment import Experiment

        col = Experiment.__table__.c.id
        assert col.primary_key, "id must be primary key"
        col_type_name = type(col.type).__name__
        assert col_type_name in ("Uuid", "UUID"), f"id type should be UUID, got {col_type_name}"

    def test_ac4_experiment_has_repr(self) -> None:
        """AC-4: Experiment has __repr__ method for debugging."""
        from core.models.experiment import Experiment

        assert hasattr(Experiment, "__repr__")
        # Ensure it's not just inherited from object
        assert Experiment.__repr__ is not object.__repr__

    def test_ac4_experiment_exported_from_models_init(self) -> None:
        """AC-4: Experiment is exported from core.models.__init__.py."""
        from core.models import Experiment

        assert Experiment is not None

    def test_ac4_experiment_total_column_count(self) -> None:
        """AC-4: Experiment table has exactly 6 columns (id, name, description, status, created_at, updated_at)."""
        from core.models.experiment import Experiment

        table = Experiment.__table__
        expected_columns = {"id", "name", "description", "status", "created_at", "updated_at"}
        actual_columns = {c.name for c in table.columns}
        assert actual_columns == expected_columns, (
            f"Expected columns {expected_columns}, got {actual_columns}"
        )


# ==============================================================================
# AC-5: Alembic async configuration
# ==============================================================================


@pytest.mark.acceptance
class TestAC5AlembicConfiguration:
    """AC-5: Alembic async migration configuration.

    Given: No migration configuration exists
    When: Alembic is configured
    Then: alembic.ini and alembic/env.py are properly set up
    """

    def test_ac5_alembic_ini_exists(self) -> None:
        """AC-5: alembic.ini file exists in project root."""
        alembic_ini = PROJECT_ROOT / "alembic.ini"
        assert alembic_ini.exists(), "alembic.ini must exist in project root"

    def test_ac5_alembic_ini_has_script_location(self) -> None:
        """AC-5: alembic.ini has script_location = alembic."""
        alembic_ini = PROJECT_ROOT / "alembic.ini"
        content = alembic_ini.read_text()
        assert "script_location = alembic" in content, (
            "alembic.ini must have script_location = alembic"
        )

    def test_ac5_alembic_env_py_exists(self) -> None:
        """AC-5: alembic/env.py file exists."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        assert env_py.exists(), "alembic/env.py must exist"

    def test_ac5_alembic_env_py_imports_base(self) -> None:
        """AC-5: alembic/env.py imports Base for target_metadata."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "from core.models" in content or "core.models.base" in content, (
            "alembic/env.py must import Base from core.models"
        )

    def test_ac5_alembic_env_py_has_target_metadata(self) -> None:
        """AC-5: alembic/env.py sets target_metadata = Base.metadata."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "target_metadata" in content, (
            "alembic/env.py must define target_metadata"
        )

    def test_ac5_alembic_env_py_has_async_support(self) -> None:
        """AC-5: alembic/env.py has async migration support (run_async_migrations)."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "run_async_migrations" in content or "async" in content, (
            "alembic/env.py must support async migrations"
        )

    def test_ac5_alembic_env_py_imports_settings(self) -> None:
        """AC-5: alembic/env.py imports Settings for database_url."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "Settings" in content or "config" in content.lower(), (
            "alembic/env.py must reference Settings for database_url"
        )

    def test_ac5_alembic_env_py_url_conversion(self) -> None:
        """AC-5: alembic/env.py handles postgresql:// to postgresql+asyncpg:// conversion."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "asyncpg" in content or "get_async_database_url" in content, (
            "alembic/env.py must handle asyncpg URL conversion"
        )

    def test_ac5_alembic_script_py_mako_exists(self) -> None:
        """AC-5: alembic/script.py.mako template exists."""
        mako = PROJECT_ROOT / "alembic" / "script.py.mako"
        assert mako.exists(), "alembic/script.py.mako must exist"

    def test_ac5_alembic_versions_directory_exists(self) -> None:
        """AC-5: alembic/versions/ directory exists."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        assert versions_dir.exists() and versions_dir.is_dir(), (
            "alembic/versions/ directory must exist"
        )

    def test_ac5_alembic_env_py_imports_experiment_model(self) -> None:
        """AC-5: alembic/env.py imports Experiment model for autogenerate detection."""
        env_py = PROJECT_ROOT / "alembic" / "env.py"
        content = env_py.read_text()
        assert "Experiment" in content or "experiment" in content, (
            "alembic/env.py must import Experiment model for autogenerate"
        )


# ==============================================================================
# AC-6: Initial migration (experiments table)
# ==============================================================================


@pytest.mark.acceptance
class TestAC6InitialMigration:
    """AC-6: Initial migration for experiments table.

    Given: Alembic is configured and Experiment model is defined
    When: Initial migration is generated
    Then: Migration file exists in alembic/versions/ with upgrade/downgrade
    """

    def test_ac6_migration_file_exists(self) -> None:
        """AC-6: At least one migration file exists in alembic/versions/."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = list(versions_dir.glob("*.py"))
        # Filter out __pycache__ and __init__
        migration_files = [f for f in migration_files if not f.name.startswith("__")]
        assert len(migration_files) >= 1, (
            "At least one migration file must exist in alembic/versions/"
        )

    def test_ac6_migration_contains_create_experiments(self) -> None:
        """AC-6: Migration file contains create_table('experiments')."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py") if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, "No migration files found"

        # Check that at least one migration creates experiments table
        found = False
        for mf in migration_files:
            content = mf.read_text()
            if "experiments" in content and ("create_table" in content or "create_all" in content):
                found = True
                break
        assert found, (
            "Migration file must contain create_table for 'experiments'"
        )

    def test_ac6_migration_has_upgrade_function(self) -> None:
        """AC-6: Migration file has upgrade() function."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py") if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, "No migration files found"

        found = False
        for mf in migration_files:
            content = mf.read_text()
            if "def upgrade" in content:
                found = True
                break
        assert found, "Migration file must have upgrade() function"

    def test_ac6_migration_has_downgrade_function(self) -> None:
        """AC-6: Migration file has downgrade() function."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py") if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, "No migration files found"

        found = False
        for mf in migration_files:
            content = mf.read_text()
            if "def downgrade" in content:
                found = True
                break
        assert found, "Migration file must have downgrade() function"

    def test_ac6_migration_downgrade_drops_experiments(self) -> None:
        """AC-6: Migration downgrade() drops experiments table."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py") if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, "No migration files found"

        found = False
        for mf in migration_files:
            content = mf.read_text()
            if "drop_table" in content and "experiments" in content:
                found = True
                break
        assert found, "Migration downgrade must contain drop_table('experiments')"

    def test_ac6_migration_has_revision_id(self) -> None:
        """AC-6: Migration file has a revision identifier."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        migration_files = [
            f for f in versions_dir.glob("*.py") if not f.name.startswith("__")
        ]
        assert len(migration_files) >= 1, "No migration files found"

        found = False
        for mf in migration_files:
            content = mf.read_text()
            if "revision" in content:
                found = True
                break
        assert found, "Migration file must have a revision identifier"


# ==============================================================================
# AC-7: Data retention policy documentation
# ==============================================================================


@pytest.mark.acceptance
class TestAC7DataRetentionPolicy:
    """AC-7: Data retention policy documentation.

    Given: DB tables are defined
    Then: experiments table data is retained indefinitely
    And: No automatic deletion logic is implemented
    """

    def test_ac7_experiment_model_no_auto_delete(self) -> None:
        """AC-7: Experiment model has no auto-delete or TTL logic.

        The model should not contain any scheduled deletion, expiry,
        or retention_days type of field/logic.
        """
        from core.models.experiment import Experiment

        # Check that there's no TTL-related column
        table = Experiment.__table__
        column_names = {c.name for c in table.columns}
        ttl_indicators = {"deleted_at", "expires_at", "retention_days", "ttl"}
        overlap = column_names & ttl_indicators
        assert not overlap, (
            f"Experiment should not have TTL/deletion columns, found: {overlap}"
        )

    def test_ac7_retention_policy_documented(self) -> None:
        """AC-7: Retention policy is documented in model or architecture docs.

        Checks that the Experiment model or core/models module has documentation
        mentioning data retention/preservation policy.
        """
        # Check Experiment model docstring
        from core.models.experiment import Experiment

        model_doc = Experiment.__doc__ or ""

        # Also check the module docstring
        import core.models.experiment as exp_module

        module_doc = exp_module.__doc__ or ""

        combined_docs = model_doc + module_doc

        # Look for retention-related keywords
        retention_keywords = ["retention", "preserve", "indefinite", "permanent", "no.*delet"]
        import re

        found = any(re.search(kw, combined_docs, re.IGNORECASE) for kw in retention_keywords)

        # If not found in model, check architecture.md reference in comment
        if not found:
            source_file = PROJECT_ROOT / "core" / "models" / "experiment.py"
            if source_file.exists():
                source_content = source_file.read_text()
                found = any(
                    re.search(kw, source_content, re.IGNORECASE) for kw in retention_keywords
                ) or "ADR-008" in source_content

        assert found, (
            "Data retention policy must be documented in Experiment model, "
            "module docstring, or source comments (mentioning ADR-008 or retention policy)"
        )


# ==============================================================================
# DI Wiring Verification (Cross-cutting concern)
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringVerification:
    """DI wiring verification: database components are properly connected.

    Verifies that the dependency injection chain works:
    core/database.py -> app/dependencies.py -> FastAPI router
    """

    def test_di_database_to_dependencies_import_chain(self) -> None:
        """DI: app.dependencies imports from core.database correctly."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert "core.database" in content or "get_async_session" in content, (
            "app/dependencies.py must import from core.database"
        )

    def test_di_models_init_exports_all_three(self) -> None:
        """DI: core/models/__init__.py exports Base, TimestampMixin, Experiment."""
        import core.models

        assert hasattr(core.models, "Base"), "core.models must export Base"
        assert hasattr(core.models, "TimestampMixin"), "core.models must export TimestampMixin"
        assert hasattr(core.models, "Experiment"), "core.models must export Experiment"

    def test_di_init_db_does_not_import_settings(self) -> None:
        """DI: core/database.py does not directly import Settings.

        Settings dependency is injected via init_db(url) parameter,
        maintaining the app -> core dependency direction.
        """
        source_file = PROJECT_ROOT / "core" / "database.py"
        content = source_file.read_text()
        assert "from core.config import Settings" not in content, (
            "core/database.py must NOT import Settings directly; "
            "URL should be passed as parameter to init_db()"
        )
        assert "from core.config import" not in content or "Settings" not in content, (
            "core/database.py must NOT import Settings directly"
        )
