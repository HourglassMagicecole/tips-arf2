"""M2 모듈 API — 테스트 자동화 엔드포인트.

TestSuite 로딩/업로드, 요약 정보 조회, Agent 연결 테스트,
평가 메트릭 조회/실행 엔드포인트를 제공한다.

엔드포인트 목록:
    GET  /suites/{suite_id}          — TestSuite 로딩 (Story 3.1 AC-1)
    GET  /suites/{suite_id}/summary  — TestSuite 요약 정보 (Story 3.1 AC-1)
    POST /suites/upload              — TestSuite 수동 업로드 (Story 3.1 AC-2)
    POST /agent/test-connection      — Agent 연결 테스트 (Story 3.1 AC-3)
    GET  /metrics                    — 사용 가능 메트릭 조회 (Story 3.2 AC-1)
    POST /evaluate                   — 평가 실행 (Story 3.2 AC-2, AC-3, AC-4)
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_cost_tracker, get_db_session, get_ragas_adapter, get_storage_adapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker
from core.models.test_suite import TestSuiteRecord
from core.schemas.response import APIResponse
from modules.m2.evaluator import M2Evaluator
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    AvailableMetric,
    EvaluationResponse,
    MetricCategory,
    MetricSelectionRequest,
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


# ==============================================================================
# 평가 메트릭 엔드포인트 (Story 3.2)
# ==============================================================================


@router.get("/metrics")
async def get_available_metrics(
    category: MetricCategory | None = None,
) -> APIResponse[list[AvailableMetric]]:
    """사용 가능한 평가 메트릭 목록을 반환한다.

    category 파라미터로 카테고리별 필터링 가능.
    FastAPI가 MetricCategory Enum 유효성을 자동 검증하여,
    유효하지 않은 값은 422를 반환한다.

    Args:
        category: 필터링할 카테고리 (선택). None이면 전체 반환.

    Returns:
        APIResponse[list[AvailableMetric]].
    """
    metrics = M2Evaluator.get_available_metrics(category=category)
    return APIResponse(
        status="success",
        data=metrics,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/evaluate")
async def run_evaluation(
    request: MetricSelectionRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[EvaluationResponse]:
    """평가를 실행한다.

    선택된 메트릭으로 TestSuite를 평가하고 결과를 반환한다.

    Args:
        request: 메트릭 선택 요청 (suite_id, metric_names).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).
        ragas_adapter: RAGAS 어댑터 (DI).
        cost_tracker: LLM 비용 추적기 (DI).

    Returns:
        APIResponse[EvaluationResponse].
    """
    evaluator = M2Evaluator(
        session=session,
        storage_adapter=storage_adapter,
        ragas_adapter=ragas_adapter,
        cost_tracker=cost_tracker,
    )
    result = await evaluator.run_evaluation(
        suite_id=request.suite_id,
        metric_names=request.metric_names,
    )
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
