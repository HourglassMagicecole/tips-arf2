"""Alembic async 마이그레이션 환경 설정.

async 엔진으로 마이그레이션을 실행한다.
Settings에서 database_url을 가져와 asyncpg 접두사로 변환한다.
모든 ORM 모델을 import하여 autogenerate가 감지할 수 있도록 한다.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from core.config import Settings
from core.database import get_async_database_url
from core.models.base import Base
from core.models.experiment import Experiment  # noqa: F401 — autogenerate 감지용
from core.models.template import Template  # noqa: F401 — autogenerate 감지용

# Alembic Config 객체 (alembic.ini 값에 접근)
config = context.config

# 로깅 설정
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# autogenerate를 위한 target_metadata
target_metadata = Base.metadata


def _get_database_url() -> str:
    """Settings에서 database_url을 가져와 asyncpg 접두사로 변환한다."""
    settings = Settings()
    return get_async_database_url(settings.database_url)


def run_migrations_offline() -> None:
    """오프라인 모드로 마이그레이션 실행 (SQL 스크립트 생성).

    URL만으로 SQL 스크립트를 생성한다.
    실제 DB 연결 없이 마이그레이션 SQL을 출력한다.
    """
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:  # noqa: ANN001
    """sync 컨텍스트에서 마이그레이션을 실행한다."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """async 엔진으로 마이그레이션을 실행한다."""
    url = _get_database_url()

    connectable = create_async_engine(url, poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """온라인 모드로 마이그레이션 실행 (DB 직접 연결)."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
