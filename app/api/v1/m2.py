"""M2 모듈 API — 테스트 자동화 엔드포인트.

TestSuite 로딩/업로드, 요약 정보 조회, Agent 연결 테스트 엔드포인트를 제공한다.

엔드포인트 목록:
    GET  /suites/{suite_id}          — TestSuite 로딩 (AC-1)
    GET  /suites/{suite_id}/summary  — TestSuite 요약 정보 (AC-1)
    POST /suites/upload              — TestSuite 수동 업로드 (AC-2)
    POST /agent/test-connection      — Agent 연결 테스트 (AC-3)
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_storage_adapter
from core.adapters.storage_adapter import StorageAdapter
from core.models.test_suite import TestSuiteRecord
from core.schemas.response import APIResponse
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    TestSuiteLoadResponse,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
)
from modules.m2.service import M2Service

router = APIRouter()


@router.get("/suites/{suite_id}")
async def get_suite(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[TestSuiteLoadResponse]:
    """TestSuite 로딩.

    S3에서 TestSuite JSON을 다운로드하여 기본 정보를 반환한다.

    Args:
        suite_id: 로딩할 TestSuite UUID.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[TestSuiteLoadResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    test_suite = await service.load_test_suite(suite_id)
    record = await session.get(TestSuiteRecord, suite_id)
    return APIResponse(
        status="success",
        data=TestSuiteLoadResponse(
            suite_id=suite_id,
            name=test_suite.name,
            total_cases=len(test_suite.test_cases),
            artifact_path=record.artifact_path if record else "",
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/suites/{suite_id}/summary")
async def get_suite_summary(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[TestSuiteSummary]:
    """TestSuite 요약 정보 조회.

    type/domain/status 분포를 포함한 요약 데이터를 반환한다.

    Args:
        suite_id: 요약할 TestSuite UUID.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[TestSuiteSummary].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    summary = await service.get_suite_summary(suite_id)
    return APIResponse(
        status="success",
        data=summary,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/suites/upload")
async def upload_suite(
    request: TestSuiteUploadRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[TestSuiteUploadResponse]:
    """TestSuite 수동 업로드.

    유효한 TestSuite JSON을 S3에 저장하고 DB에 메타데이터를 기록한다.

    Args:
        request: 업로드 요청 body.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[TestSuiteUploadResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = await service.upload_test_suite(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/agent/test-connection")
async def test_agent_connection_endpoint(
    config: AgentEndpointConfig,
) -> APIResponse[AgentConnectionResult]:
    """Agent 연결 테스트 (ping).

    DB/S3 의존성 없이 순수 네트워크 연결만 확인한다.
    @staticmethod로 구현되어 M2Service 인스턴스 불필요.

    Args:
        config: Agent 접속 정보.

    Returns:
        APIResponse[AgentConnectionResult].
    """
    result = await M2Service.test_agent_connection(config)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
