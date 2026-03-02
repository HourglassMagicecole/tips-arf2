"""모듈 간 전달 API.

Story 2.6: POST /testcases — ISynthToTest (M1→M2) 전달.
Story 3.6: POST /results — ITestToOptimize (M2→M3) 전달.
Story 4.6: POST /feedback — IOptimizeToSynth (M3→M1) 전달.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_m3_service,
    get_storage_adapter,
)
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.response import APIResponse
from modules.m1.schemas import TransferTestCasesRequest, TransferTestCasesResponse
from modules.m1.service import M1Service
from modules.m2.schemas import TransferResultsRequest, TransferResultsResponse
from modules.m2.service import M2Service
from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse
from modules.m3.service import M3Service

router = APIRouter()


@router.post("/testcases")
async def transfer_testcases(
    request: TransferTestCasesRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    autorag_adapter: AutoRAGAdapter = Depends(get_autorag_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[TransferTestCasesResponse]:
    """M1→M2 TestSuite 전달 API.

    검증 완료된 TestCase 중 PASSED만 필터링하여
    S3에 저장하고 DB에 메타데이터를 기록한다.

    Args:
        request: 전달 요청 (experiment_id, suite_name, test_cases).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).
        autorag_adapter: AutoRAG 어댑터 (M1Service 생성자 필수, DI).
        cost_tracker: LLM 비용 추적기 (M1Service 생성자 필수, DI).

    Returns:
        APIResponse[TransferTestCasesResponse].
    """
    service = M1Service(
        session=session,
        autorag_adapter=autorag_adapter,
        cost_tracker=cost_tracker,
        storage_adapter=storage_adapter,
    )
    result = await service.transfer_to_m2(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/results")
async def transfer_results(
    request: TransferResultsRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[TransferResultsResponse]:
    """M2→M3 평가 결과 전달 API.

    완료된 평가 결과(EvaluationResult 배열)를 S3에 저장하고
    EvaluationRunRecord의 artifact_path를 갱신한다.

    Args:
        request: 전달 요청 (evaluation_run_id, results, aggregate_metrics).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[TransferResultsResponse].
    """
    service = M2Service(
        session=session,
        storage_adapter=storage_adapter,
    )
    result = await service.transfer_to_m3(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/feedback")
async def transfer_feedback(
    request: TransferFeedbackRequest,
    m3_service: M3Service = Depends(get_m3_service),  # noqa: B008
) -> APIResponse[TransferFeedbackResponse]:
    """M3→M1 피드백 전달 API (IOptimizeToSynth).

    최적화 결과의 약점(WeakPoint)과 제안 테스트케이스(SuggestedTestCase)를
    S3에 JSON으로 저장하고 결과를 반환한다.

    Args:
        request: 전달 요청 (optimization_run_id, weak_points, suggested_testcases).
        m3_service: M3Service (DI — storage_adapter 포함).

    Returns:
        APIResponse[TransferFeedbackResponse].
    """
    result = await m3_service.transfer_feedback(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
