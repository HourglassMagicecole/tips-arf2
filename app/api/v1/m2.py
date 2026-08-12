"""M2 모듈 API — 테스트 자동화 엔드포인트.

TestSuite 로딩/업로드, 요약 정보 조회, Agent 연결 테스트,
평가 메트릭 조회/실행, RED팀 테스트, 평가 실행 기록 CRUD,
비동기 실행 엔드포인트를 제공한다.

엔드포인트 목록:
    GET  /suites                     — TestSuite 목록 조회 (Story 3.5 AC-1)
    GET  /suites/{suite_id}          — TestSuite 로딩 (Story 3.1 AC-1)
    GET  /suites/{suite_id}/summary  — TestSuite 요약 정보 (Story 3.1 AC-1)
    POST /suites/upload              — TestSuite 수동 업로드 (Story 3.1 AC-2)
    POST /agent/test-connection      — Agent 연결 테스트 (Story 3.1 AC-3)
    GET  /metrics                    — 사용 가능 메트릭 조회 (Story 3.2 AC-1)
    POST /evaluate                   — 평가 실행 (Story 3.2 AC-2, AC-3, AC-4)
    POST /redteam                    — RED팀 테스트 (Story 3.5 AC-3)
    POST /evaluation-runs            — 평가 실행 기록 생성 (Story 3.5 AC-2)
    GET  /evaluation-runs            — 평가 실행 목록 조회 (Story 3.5 AC-2)
    GET  /evaluation-runs/{run_id}   — 평가 실행 단일 조회 (Story 3.5 AC-2)
    POST /evaluation-runs/{run_id}/complete — 평가 완료 상태 반영 (FE-4.1 STORY_USER_FIX)
    DELETE /evaluation-runs/{run_id} — 평가 실행 단건 삭제 (FE-6.1 AC-8)
    GET  /tasks/{task_id}/status     — 비동기 작업 상태 조회 (Story 3.7 AC-3)
    POST /evaluate/async             — 비동기 평가 실행 (Story 3.7 AC-4)
    POST /redteam/async              — 비동기 RED팀 테스트 (Story 3.7 AC-4)
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import (
    get_cost_tracker,
    get_db_session,
    get_promptfoo_adapter,
    get_ragas_adapter,
    get_storage_adapter,
)
from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import ARFBaseError, EvaluationError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.evaluation_run import EvaluationRunRecord
from core.models.optimization_run import OptimizationRunRecord
from core.models.test_suite import TestSuiteRecord
from core.schemas.response import APIResponse
from core.tasks.celery_app import celery_app
from core.tasks.m2_tasks import run_evaluation, run_redteam
from modules.m2.evaluator import M2Evaluator
from modules.m2.redteam import M2RedTeamRunner
from modules.m2.schemas import (
    AgentConnectionResult,
    AgentEndpointConfig,
    AsyncEvaluationRequest,
    AsyncRedTeamRequest,
    AsyncTaskSubmitResponse,
    AvailableMetric,
    EvaluationResponse,
    EvaluationRunCompleteRequest,
    EvaluationRunCreateRequest,
    EvaluationRunResponse,
    MetricCategory,
    MetricSelectionRequest,
    PrioritizeRequest,
    PrioritizeResponse,
    RedTeamRequest,
    RedTeamResponse,
    SingleCaseEvaluationRequest,
    SingleCaseEvaluationResponse,
    TaskStatusResponse,
    TestCaseItem,
    TestConfigExportRequest,
    TestConfigImportRequest,
    TestConfigYAML,
    TestSuiteListItem,
    TestSuiteLoadResponse,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
)
from modules.m2.service import M2Service

logger = structlog.get_logger(__name__)
router = APIRouter()


# ==============================================================================
# TestSuite 목록 조회 (Story 3.5 AC-1)
# ==============================================================================


@router.get("/suites")
async def list_suites(
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[list[TestSuiteListItem]]:
    """TestSuite 목록을 조회한다 (UI 드롭다운용).

    Args:
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[list[TestSuiteListItem]].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    records = await service.list_test_suites()
    items = [
        TestSuiteListItem(
            id=r.id,
            experiment_id=r.experiment_id,
            name=r.name,
            total_cases=r.total_cases,
            created_at=r.created_at,
            system_prompt=r.system_prompt,
            source_document_path=r.source_document_path,
        )
        for r in records
    ]
    return APIResponse(
        status="success",
        data=items,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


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


@router.get("/suites/{suite_id}/cases")
async def get_suite_cases(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[list[TestCaseItem]]:
    """TestSuite의 TestCase 목록을 반환한다.

    전문가 평가 등에서 개별 케이스의 질문/기대응답을 조회할 때 사용한다.

    Args:
        suite_id: TestSuite UUID.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[list[TestCaseItem]].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    test_suite = await service.load_test_suite(suite_id)
    items = [
        TestCaseItem(
            id=str(tc.id),
            query=tc.input.query,
            expected_answer=tc.expected_output.response,
            context=tc.input.context,
            retrieval_gt=tc.expected_output.retrieval_gt,
            difficulty=tc.metadata.difficulty,
            category=tc.metadata.domain,
            validation_status=tc.validation_status.value,
        )
        for tc in test_suite.test_cases
    ]
    return APIResponse(
        status="success",
        data=items,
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


@router.delete("/suites/{suite_id}")
async def delete_suite(
    suite_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """TestSuite와 관련된 evaluation_runs를 삭제한다.

    Args:
        suite_id: 삭제할 TestSuite UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[dict]: 삭제된 항목 수.
    """
    suite = await session.get(TestSuiteRecord, suite_id)
    if not suite:
        raise HTTPException(status_code=404, detail="TestSuite를 찾을 수 없습니다.")

    # FK 의존성 순서: optimization_runs → evaluation_runs → suite
    from sqlalchemy import select as sa_select

    eval_ids_result = await session.execute(
        sa_select(EvaluationRunRecord.id).where(EvaluationRunRecord.suite_id == suite_id)
    )
    eval_ids = [row[0] for row in eval_ids_result.fetchall()]

    opt_deleted = 0
    if eval_ids:
        opt_result = await session.execute(
            delete(OptimizationRunRecord).where(
                OptimizationRunRecord.evaluation_run_id.in_(eval_ids)
            )
        )
        opt_deleted = opt_result.rowcount

    eval_result = await session.execute(
        delete(EvaluationRunRecord).where(EvaluationRunRecord.suite_id == suite_id)
    )
    await session.delete(suite)
    await session.commit()

    return APIResponse(
        status="success",
        data={
            "deleted_optimization_runs": opt_deleted,
            "deleted_evaluation_runs": eval_result.rowcount,
            "deleted_test_suite": 1,
        },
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
async def run_evaluation_sync(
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


@router.post("/evaluate/case")
async def evaluate_single_case(
    request: SingleCaseEvaluationRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[SingleCaseEvaluationResponse]:
    """단건 TestCase를 평가한다.

    프론트엔드에서 건별 루프로 호출하여 실시간 진행률을 표시한다.

    Args:
        request: 단건 평가 요청 (suite_id, case_index, metric_names).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).
        ragas_adapter: RAGAS 어댑터 (DI).
        cost_tracker: LLM 비용 추적기 (DI).

    Returns:
        APIResponse[SingleCaseEvaluationResponse].
    """
    evaluator = M2Evaluator(
        session=session,
        storage_adapter=storage_adapter,
        ragas_adapter=ragas_adapter,
        cost_tracker=cost_tracker,
    )
    result = await evaluator.evaluate_single_case(
        suite_id=request.suite_id,
        case_index=request.case_index,
        metric_names=request.metric_names,
        agent_url=request.agent_url,
        actual_response=request.actual_response,
    )
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# RED팀 테스트 엔드포인트 (Story 3.5 AC-3)
# ==============================================================================


@router.post("/redteam")
async def run_redteam_endpoint(
    request: RedTeamRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    promptfoo_adapter: PromptfooAdapter = Depends(get_promptfoo_adapter),  # noqa: B008
) -> APIResponse[RedTeamResponse]:
    """RED팀 보안 테스트를 실행한다.

    PromptfooAdapter를 통해 RED팀 테스트를 실행하고 결과를 반환한다.

    Args:
        request: RED팀 테스트 요청.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).
        promptfoo_adapter: Promptfoo CLI 어댑터 (DI).

    Returns:
        APIResponse[RedTeamResponse].
    """
    runner = M2RedTeamRunner(
        session=session,
        storage_adapter=storage_adapter,
        promptfoo_adapter=promptfoo_adapter,
    )
    result = await runner.run_redteam(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# 평가 실행 기록 CRUD (Story 3.5 AC-2)
# ==============================================================================


@router.post("/evaluation-runs")
async def create_evaluation_run(
    request: EvaluationRunCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[EvaluationRunResponse]:
    """평가 실행 기록을 생성한다.

    Args:
        request: 생성 요청 (experiment_id, suite_id, agent_endpoint).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[EvaluationRunResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.create_evaluation_run(
        experiment_id=request.experiment_id,
        suite_id=request.suite_id,
        agent_endpoint=request.agent_endpoint,
    )
    resp = EvaluationRunResponse(
        id=record.id,
        experiment_id=record.experiment_id,
        suite_id=record.suite_id,
        agent_endpoint=record.agent_endpoint,
        status=record.status,
        aggregate_metrics=record.aggregate_metrics,
        total_cases=record.total_cases,
        passed_cases=record.passed_cases,
        security_findings_count=record.security_findings_count,
        artifact_path=record.artifact_path,
        started_at=record.started_at,
        completed_at=record.completed_at,
        transferred_at=record.transferred_at,
        created_at=record.created_at,
    )
    return APIResponse(
        status="success",
        data=resp,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/evaluation-runs")
async def list_evaluation_runs(
    experiment_id: UUID | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[list[EvaluationRunResponse]]:
    """평가 실행 목록을 조회한다.

    Args:
        experiment_id: 필터링할 Experiment UUID (선택).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[list[EvaluationRunResponse]].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    records = await service.list_evaluation_runs(experiment_id=experiment_id)
    items = [
        EvaluationRunResponse(
            id=r.id,
            experiment_id=r.experiment_id,
            suite_id=r.suite_id,
            agent_endpoint=r.agent_endpoint,
            status=r.status,
            aggregate_metrics=r.aggregate_metrics,
            total_cases=r.total_cases,
            passed_cases=r.passed_cases,
            security_findings_count=r.security_findings_count,
            artifact_path=r.artifact_path,
            started_at=r.started_at,
            completed_at=r.completed_at,
            transferred_at=r.transferred_at,
            created_at=r.created_at,
        )
        for r in records
    ]
    return APIResponse(
        status="success",
        data=items,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/evaluation-runs/{run_id}")
async def get_evaluation_run(
    run_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[EvaluationRunResponse]:
    """평가 실행 기록을 조회한다.

    Args:
        run_id: 조회할 실행 기록 UUID.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[EvaluationRunResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.get_evaluation_run(run_id)
    resp = EvaluationRunResponse(
        id=record.id,
        experiment_id=record.experiment_id,
        suite_id=record.suite_id,
        agent_endpoint=record.agent_endpoint,
        status=record.status,
        aggregate_metrics=record.aggregate_metrics,
        total_cases=record.total_cases,
        passed_cases=record.passed_cases,
        security_findings_count=record.security_findings_count,
        artifact_path=record.artifact_path,
        started_at=record.started_at,
        completed_at=record.completed_at,
        transferred_at=record.transferred_at,
        created_at=record.created_at,
    )
    return APIResponse(
        status="success",
        data=resp,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("/evaluation-runs/{run_id}/expert-verdicts")
async def save_expert_verdicts(
    run_id: UUID,
    verdicts: list[dict],
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[dict]:
    """전문가 판정을 S3 평가 결과 파일에 추가 저장한다.

    Args:
        run_id: 평가 실행 UUID.
        verdicts: 전문가 판정 목록 [{testcase_id, verdict, query, ...}].
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[dict]: 저장 결과.
    """
    import json

    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.get_evaluation_run(run_id)

    if not record.artifact_path:
        raise HTTPException(status_code=404, detail="평가 결과 파일이 없습니다.")

    try:
        raw = storage_adapter.download(
            storage_adapter.default_bucket,
            record.artifact_path,
        )
        data = json.loads(raw)
    except Exception as e:
        raise HTTPException(
            status_code=404,
            detail=f"평가 결과 파일을 읽을 수 없습니다: {e}",
        ) from e

    data["expert_verdicts"] = verdicts

    try:
        storage_adapter.upload(
            storage_adapter.default_bucket,
            record.artifact_path,
            json.dumps(data, ensure_ascii=False).encode("utf-8"),
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"전문가 판정 저장 실패: {e}",
        ) from e

    return APIResponse(
        status="success",
        data={"saved_verdicts": len(verdicts)},
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/evaluation-runs/{run_id}/results")
async def get_evaluation_run_results(
    run_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[dict]:
    """S3에 저장된 평가 결과를 조회한다.

    Args:
        run_id: 평가 실행 UUID.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[dict]: S3에 저장된 평가 결과 JSON.
    """
    import json

    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.get_evaluation_run(run_id)

    if not record.artifact_path:
        raise HTTPException(status_code=404, detail="평가 결과 파일이 없습니다.")

    try:
        raw = storage_adapter.download(
            storage_adapter.default_bucket,
            record.artifact_path,
        )
        data = json.loads(raw)
    except Exception as e:
        raise HTTPException(
            status_code=404,
            detail=f"평가 결과 파일을 읽을 수 없습니다: {e}",
        ) from e

    return APIResponse(
        status="success",
        data=data,
        metadata={
            "evaluation_run_id": str(run_id),
            "artifact_path": record.artifact_path,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        },
    )


@router.delete("/evaluation-runs/{evaluation_run_id}")
async def delete_evaluation_run(
    evaluation_run_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """평가 실행 기록을 삭제한다.

    DB 메타데이터만 삭제하며, S3 아티팩트는 삭제하지 않는다.

    Args:
        evaluation_run_id: 삭제할 평가 실행 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[dict]: 삭제된 항목 수.
    """
    record = await session.get(EvaluationRunRecord, evaluation_run_id)
    if not record:
        raise HTTPException(
            status_code=404,
            detail="평가 실행 기록을 찾을 수 없습니다.",
        )
    # optimization_runs가 evaluation_run_id를 FK로 참조하므로 먼저 삭제
    opt_result = await session.execute(
        delete(OptimizationRunRecord).where(
            OptimizationRunRecord.evaluation_run_id == evaluation_run_id
        )
    )
    await session.delete(record)
    await session.commit()
    return APIResponse(
        status="success",
        data={
            "deleted_optimization_runs": opt_result.rowcount,
            "deleted_evaluation_run": 1,
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/evaluation-runs/{run_id}/complete")
async def complete_evaluation_run(
    run_id: UUID,
    request: EvaluationRunCompleteRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[EvaluationRunResponse]:
    """평가 실행 기록의 완료 상태를 반영한다.

    자동 평가가 끝난 뒤 aggregate_metrics / total_cases / passed_cases를
    DB에 저장하고 status를 completed로 갱신한다.

    Args:
        run_id: 완료 반영할 평가 실행 UUID.
        request: 완료 반영 요청 body.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[EvaluationRunResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.update_evaluation_run(
        run_id=run_id,
        status="completed",
        aggregate_metrics=request.aggregate_metrics.model_dump(mode="json"),
        total_cases=request.total_cases,
        passed_cases=request.passed_cases,
    )
    resp = EvaluationRunResponse(
        id=record.id,
        experiment_id=record.experiment_id,
        suite_id=record.suite_id,
        agent_endpoint=record.agent_endpoint,
        status=record.status,
        aggregate_metrics=record.aggregate_metrics,
        total_cases=record.total_cases,
        passed_cases=record.passed_cases,
        security_findings_count=record.security_findings_count,
        artifact_path=record.artifact_path,
        started_at=record.started_at,
        completed_at=record.completed_at,
        transferred_at=record.transferred_at,
        created_at=record.created_at,
    )
    return APIResponse(
        status="success",
        data=resp,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# 비동기 작업 상태 조회 (Story 3.7 AC-3)
# ==============================================================================


@router.get("/tasks/{task_id}/status")
async def get_task_status(task_id: str) -> APIResponse[TaskStatusResponse]:
    """Celery 비동기 작업 상태를 조회한다.

    AsyncResult를 통해 작업 상태(PENDING/STARTED/PROGRESS/SUCCESS/FAILURE)를 반환한다.

    Args:
        task_id: Celery 작업 ID.

    Returns:
        APIResponse[TaskStatusResponse].
    """
    result = celery_app.AsyncResult(task_id)
    progress = None
    task_result = None
    error = None
    state = result.state

    if state == "PROGRESS":
        progress = result.info
    elif state == "STARTED":
        progress = result.info if result.info else None
    elif state == "SUCCESS":
        task_result = result.result
    elif state == "FAILURE":
        exc = result.result
        if isinstance(exc, ARFBaseError):
            error = {"code": exc.error_code, "message": exc.message}
        else:
            error = {"code": "UNKNOWN_ERROR", "message": str(exc)}
    elif state == "REVOKED":
        # hotfix_20260811_zombie_task:
        # 제출 후 expires(기본 30분)를 넘긴 태스크는 Celery가 실행 직전 폐기하며
        # REVOKED 상태가 된다. 클라이언트 폴링은 SUCCESS/FAILURE만 종료 조건으로
        # 보므로, 그대로 노출하면 무한 진행 중으로 보인다. FAILURE로 정규화한다.
        state = "FAILURE"
        error = {
            "code": "TASK_EXPIRED",
            "message": "작업이 대기 시간을 초과하여 폐기되었습니다. 다시 실행해 주세요.",
        }

    return APIResponse(
        status="success",
        data=TaskStatusResponse(
            task_id=task_id,
            state=state,
            progress=progress,
            result=task_result,
            error=error,
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# 비동기 실행 엔드포인트 (Story 3.7 AC-4)
# ==============================================================================


@router.post("/evaluate/async", status_code=202)
async def run_evaluation_async(
    request: AsyncEvaluationRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[AsyncTaskSubmitResponse]:
    """비동기 평가 실행. Celery 작업을 제출하고 task_id를 반환한다.

    Args:
        request: 비동기 평가 요청.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[AsyncTaskSubmitResponse] (HTTP 202).
    """
    # 1. EvaluationRunRecord 생성 (pending)
    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.create_evaluation_run(
        experiment_id=request.experiment_id,
        suite_id=request.suite_id,
        agent_endpoint=request.agent_endpoint,
    )

    # 2. Celery 작업 제출 (브로커 장애 시 보상 로직 포함)
    try:
        task = run_evaluation.apply_async(
            args=[
                str(request.suite_id),
                str(record.id),
                request.metric_names,
                request.agent_endpoint,
            ],
            kwargs={
                "actual_responses": request.actual_responses,
                "retrieved_contexts": request.retrieved_contexts,
            },
            queue="evaluation",
        )
    except Exception as e:
        logger.error(
            "celery_submit_failed",
            evaluation_run_id=str(record.id),
            error=str(e),
        )
        await service.update_evaluation_run(run_id=record.id, status="failed")
        raise EvaluationError(
            message=f"비동기 작업 제출 실패: {e}",
            error_code="CELERY_SUBMIT_FAILED",
            details={"original_error": str(e), "evaluation_run_id": str(record.id)},
        ) from e

    return APIResponse(
        status="success",
        data=AsyncTaskSubmitResponse(
            task_id=task.id,
            evaluation_run_id=record.id,
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/redteam/async", status_code=202)
async def run_redteam_async(
    request: AsyncRedTeamRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[AsyncTaskSubmitResponse]:
    """비동기 RED팀 테스트 실행. Celery 작업을 제출하고 task_id를 반환한다.

    Args:
        request: 비동기 RED팀 요청.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[AsyncTaskSubmitResponse] (HTTP 202).
    """
    # 1. EvaluationRunRecord 생성 (pending)
    service = M2Service(session=session, storage_adapter=storage_adapter)
    record = await service.create_evaluation_run(
        experiment_id=request.experiment_id,
        suite_id=request.suite_id,
        agent_endpoint=str(request.target_url),
    )

    # 2. Celery 작업 제출 (브로커 장애 시 보상 로직 포함)
    try:
        task = run_redteam.apply_async(
            args=[
                str(request.target_url),
                str(record.id),
                request.categories,
                request.num_tests,
            ],
            kwargs={
                "api_key": request.api_key,
                "target_label": request.target_label,
                "timeout": request.timeout,
                "plugin_num_tests": request.plugin_num_tests if request.plugin_num_tests else None,
                "strategies": request.strategies,
            },
            queue="evaluation",
        )
    except Exception as e:
        logger.error(
            "celery_submit_failed",
            evaluation_run_id=str(record.id),
            error=str(e),
        )
        await service.update_evaluation_run(run_id=record.id, status="failed")
        raise EvaluationError(
            message=f"비동기 작업 제출 실패: {e}",
            error_code="CELERY_SUBMIT_FAILED",
            details={"original_error": str(e), "evaluation_run_id": str(record.id)},
        ) from e

    return APIResponse(
        status="success",
        data=AsyncTaskSubmitResponse(
            task_id=task.id,
            evaluation_run_id=record.id,
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# 취약점 우선순위 계산 (Story 3.9)
# ==============================================================================


@router.post("/redteam/prioritize")
async def prioritize_findings_endpoint(
    request: PrioritizeRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[PrioritizeResponse]:
    """취약점 우선순위를 계산한다.

    SecurityFinding 리스트를 전달받아 우선순위를 계산하고
    정렬된 PrioritizedFinding 리스트와 요약 정보를 반환한다.

    Args:
        request: 우선순위 계산 요청 (findings: list[SecurityFinding]).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse[PrioritizeResponse].
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = service.get_prioritized_findings(request.findings)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# ==============================================================================
# YAML 기반 테스트 설정 관리 (Story 3.8)
# ==============================================================================


@router.post("/configs/export")
async def export_config(
    request: TestConfigExportRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse:
    """테스트 설정을 YAML 문자열로 내보낸다.

    Args:
        request: 내보내기 요청 (metric_names, agent_endpoint, name 등).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse (data: TestConfigExportResponse).
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = service.export_config(request)
    return APIResponse(
        status="success",
        data={
            "yaml_content": result.yaml_content,
            "name": result.name,
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/configs/import")
async def import_config(
    request: TestConfigImportRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse:
    """YAML 문자열을 파싱하여 테스트 설정을 불러온다.

    Args:
        request: 불러오기 요청 (yaml_content).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse (data: TestConfigImportResponse).
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = await service.import_config(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/configs/save", status_code=201)
async def save_config(
    config: TestConfigYAML,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse:
    """테스트 설정을 S3에 YAML 파일로 저장한다.

    Args:
        config: 저장할 설정 (TestConfigYAML).
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse (data: TestConfigSaveResponse, HTTP 201).
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    result = await service.save_config(config)
    return APIResponse(
        status="success",
        data={
            "config_id": str(result.config_id),
            "s3_path": result.s3_path,
            "name": result.name,
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/configs")
async def list_configs(
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse:
    """저장된 M2 설정 파일 목록을 조회한다.

    Args:
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse (data: list[TestConfigListItem]).
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    items = await service.list_configs()
    return APIResponse(
        status="success",
        data=items,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/configs/{config_id}")
async def get_config(
    config_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse:
    """저장된 설정을 S3에서 다운로드하여 반환한다.

    Args:
        config_id: 설정 식별자.
        session: DB 세션 (DI).
        storage_adapter: S3 어댑터 (DI).

    Returns:
        APIResponse (data: TestConfigYAML). 미존재 시 HTTP 404.
    """
    service = M2Service(session=session, storage_adapter=storage_adapter)
    config = await service.load_config(config_id)
    return APIResponse(
        status="success",
        data=config,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
