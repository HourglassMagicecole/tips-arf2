"""FastAPI 애플리케이션 진입점.

Settings 기반 CORS 설정, 구조화 로깅, 전역 에러 핸들러, 라우터 등록,
헬스체크 엔드포인트를 제공한다. lifespan을 통해 DB 초기화/정리 및
S3 버킷 보장을 수행한다.
"""

import logging as _logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Optional

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import v1_router
from app.dependencies import get_settings, get_storage_adapter
from app.error_handlers import register_error_handlers
from core.config import Settings
from core.database import close_db, init_db
from core.exceptions import StorageError
from core.logging import setup_logging

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """앱 시작/종료 시 DB 초기화/정리 및 S3 버킷 보장을 수행한다."""
    settings = get_settings()
    init_db(settings.database_url)

    # S3 버킷 보장 — MinIO 미실행 환경에서도 앱 시작은 계속 진행
    try:
        storage = get_storage_adapter()
        storage.ensure_buckets()
        logger.info("storage_buckets_ensured")
    except StorageError as e:
        logger.warning(
            "storage_buckets_ensure_failed",
            error=e.message,
            error_code=e.error_code,
        )

    yield
    await close_db()


def create_app(settings: Optional[Settings] = None) -> FastAPI:  # noqa: UP045
    """FastAPI 앱 팩토리.

    Settings에서 CORS 설정을 읽어 미들웨어를 구성하고,
    구조화 로깅과 전역 에러 핸들러를 등록한다.
    lifespan 핸들러로 DB를 초기화하고 종료 시 정리한다.
    """
    if settings is None:
        settings = get_settings()

    # 구조화 로깅 초기화 (ADR-008)
    setup_logging(log_level=settings.log_level)

    application = FastAPI(
        title="tips-arf2",
        description="AI Agent 신뢰성 평가 및 최적화 프레임워크",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS 미들웨어 설정 (ADR-009, AR-012)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 전역 에러 핸들러 등록 (ADR-008)
    register_error_handlers(application)

    # API v1 라우터 등록
    application.include_router(v1_router, prefix="/api/v1")

    @application.get("/health")
    async def health_check() -> dict:
        """헬스체크 엔드포인트."""
        return {"status": "ok"}

    return application


try:
    app = create_app()
except Exception:
    _logging.getLogger(__name__).warning("Failed to create app at module level (expected in test environment)")
    app = None  # type: ignore[assignment]
