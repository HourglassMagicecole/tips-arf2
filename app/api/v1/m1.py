"""M1 모듈 API 엔드포인트.

템플릿 관리, 합성 테스트케이스 생성, 시드 데이터 업로드 API를 제공한다.
M1Service, TemplateService는 요청별 AsyncSession에서 직접 생성한다.
"""

import csv
import io
from datetime import datetime, timezone
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import UUID, uuid4

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.exceptions import ARFBaseError, DataGenerationError, EvaluationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.response import APIResponse
from core.tasks.celery_app import celery_app
from core.tasks.m1_tasks import run_batch_generation
from core.tasks.m1_tasks import run_benchmark as run_benchmark_task
from core.tasks.m1_tasks import run_generate as run_generate_task
from core.tasks.m1_tasks import run_judge as run_judge_task
from core.tasks.m1_tasks import run_round as run_round_task
from modules.m1.profile import ProfileService
from modules.m1.round_service import CSV_FIELDS, RoundService
from modules.m1.schemas import (
    BatchGenerationRequest,
    BatchGenerationResponse,
    BatchProgressResponse,
    BatchResultResponse,
    BenchmarkRequest,
    BenchmarkResult,
    GenerationRequest,
    GenerationResponse,
    PlanCreateRequest,
    PlanExtendRequest,
    PlanHintRequest,
    PlanResponse,
    PoolStatus,
    ProfileResponse,
    RoundCreateRequest,
    RoundItem,
    RoundResponse,
    TemplateCreateRequest,
    TemplateDeleteResponse,
    TemplateListResponse,
    TemplateResponse,
    TemplateUpdateRequest,
    ValidateRequest,
    ValidationResult,
    VerdictRequest,
)
from modules.m1.service import M1Service
from modules.m1.templates import TemplateService
from modules.m1.validator import M1Validator

router = APIRouter()

# 시드 데이터 지원 확장자
_ALLOWED_EXTENSIONS = {".txt", ".pdf", ".md", ".json"}


@router.get("/templates")
async def list_templates(
    agent_type: str | None = None,
    is_default: bool | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateListResponse]:
    """템플릿 목록을 조회한다.

    Args:
        agent_type: Agent 유형 필터 (선택). 예: "역량진단", "상담", "학습멘토".
        is_default: 기본/커스텀 필터 (선택). True=기본만, False=커스텀만, 생략=전체.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateListResponse]: 템플릿 목록.
    """
    service = TemplateService(session)
    templates = await service.list_templates(agent_type=agent_type, is_default=is_default)
    return APIResponse(
        status="success",
        data=TemplateListResponse(templates=templates, total=len(templates)),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/templates/{template_id}")
async def get_template(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateResponse]:
    """특정 템플릿을 조회한다.

    Args:
        template_id: 템플릿 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateResponse]: 단일 템플릿.

    Raises:
        DataGenerationError: 존재하지 않는 template_id → 400 에러.
    """
    service = TemplateService(session)
    template = await service.get_template(template_id)
    return APIResponse(
        status="success",
        data=template,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/templates")
async def create_template(
    request: TemplateCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateResponse]:
    """커스텀 템플릿을 생성한다.

    Args:
        request: 생성 요청 (agent_type, parameters).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateResponse]: 생성된 템플릿.
    """
    service = TemplateService(session)
    template = await service.create_template(request)
    return APIResponse(
        status="success",
        data=template,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("/templates/{template_id}")
async def update_template(
    template_id: UUID,
    request: TemplateUpdateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateResponse]:
    """커스텀 템플릿을 수정한다.

    Args:
        template_id: 수정할 템플릿 UUID.
        request: 수정 요청 (최소 1개 필드 필요).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateResponse]: 수정된 템플릿.

    Raises:
        DataGenerationError: 미존재/기본 템플릿 수정 → 400 에러.
    """
    service = TemplateService(session)
    template = await service.update_template(template_id, request)
    return APIResponse(
        status="success",
        data=template,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.delete("/templates/{template_id}")
async def delete_template(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateDeleteResponse]:
    """커스텀 템플릿을 삭제한다.

    Args:
        template_id: 삭제할 템플릿 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateDeleteResponse]: 삭제 결과.

    Raises:
        DataGenerationError: 미존재/기본 템플릿 삭제 → 400 에러.
    """
    service = TemplateService(session)
    result = await service.delete_template(template_id)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/generate")
async def generate_test_cases(
    request: GenerationRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    autorag_adapter: AutoRAGAdapter = Depends(get_autorag_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[GenerationResponse]:
    """합성 테스트케이스를 생성한다.

    Args:
        request: 생성 요청 (template_id, num_questions 등).
        session: DB 세션 (DI 주입).
        autorag_adapter: AutoRAG 어댑터 (DI 주입).
        cost_tracker: LLM 비용 추적기 (DI 주입).
        storage_adapter: S3 스토리지 어댑터 (DI 주입).

    Returns:
        APIResponse[GenerationResponse]: 생성 결과.
    """
    service = M1Service(session, autorag_adapter, cost_tracker, storage_adapter)
    result = await service.generate_test_cases(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/generate/async", status_code=202)
async def generate_test_cases_async(
    request: GenerationRequest,
) -> APIResponse[dict]:
    """비동기 테스트케이스 생성. Celery 작업을 제출하고 task_id를 반환한다.

    Args:
        request: 생성 요청 (template_id, num_questions 등).

    Returns:
        APIResponse[dict] (HTTP 202): task_id, status.
    """
    # Pydantic 모델 → dict 변환 (Celery JSON 직렬화)
    request_data = request.model_dump(mode="json")

    task = run_generate_task.apply_async(
        args=[request_data],
        queue="generation",
    )

    return APIResponse(
        status="success",
        data={
            "task_id": task.id,
            "status": "submitted",
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/seed-data")
async def upload_seed_data(
    file: UploadFile,
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> APIResponse[dict]:
    """시드 데이터를 S3에 업로드한다.

    업로드된 파일을 S3의 datasets/{uuid}/ 경로에 저장하고 S3 경로를 반환한다.
    이후 GenerationRequest.seed_data_path에 사용 가능.

    Args:
        file: 업로드할 파일.
        storage_adapter: S3 스토리지 어댑터 (DI 주입).
        settings: 앱 설정 (DI 주입).

    Returns:
        APIResponse[dict]: {"s3_path": "datasets/{uuid}/filename"}.

    Raises:
        DataGenerationError: 지원하지 않는 파일 형식.
    """
    # 확장자 검증
    filename = file.filename or "unknown"
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise DataGenerationError(
            message=f"지원하지 않는 파일 형식입니다: {suffix}. 지원: {_ALLOWED_EXTENSIONS}",
            error_code="UNSUPPORTED_FILE_TYPE",
            details={"filename": filename, "extension": suffix},
        )

    # S3 업로드 — 기본 버킷은 Settings에서 DI로 주입받는다
    upload_id = str(uuid4())
    s3_key = f"datasets/{upload_id}/{filename}"
    content = await file.read()
    storage_adapter.upload(settings.s3_bucket_name, s3_key, content)

    return APIResponse(
        status="success",
        data={"s3_path": s3_key},
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/templates/{template_id}/profile")
async def get_profile(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ProfileResponse]:
    """템플릿의 Agent 프로필 파일 4종 — 이름·sha256·파싱 요약. 안 올린 종류는 null."""
    return APIResponse(
        status="success",
        data=await ProfileService(session).get(template_id),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/templates/{template_id}/documents")
async def get_template_documents(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict[str, str]]:
    """올린 문서 본문 {파일명: 본문} — 전문가가 "문서에 없는 내용" 항목을 판정할 때 펼쳐 본다."""
    return APIResponse(status="success", data=await RoundService(session).documents_text(template_id), metadata=_meta())


@router.put("/templates/{template_id}/profile/{kind}")
async def replace_profile_kind(
    template_id: UUID,
    kind: str,
    files: list[UploadFile] = File(..., description="documents는 여러 개, 나머지는 1개"),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ProfileResponse]:
    """프로필 한 종류를 통째로 바꾼다. 파싱·페르소나 대조에 걸리면 400이고 이전 파일은 그대로다.

    종류마다 따로 올리는 이유: 준비 회차에서 가장 잦은 일이 가이드라인 CSV 한 장을 고쳐
    다시 올리는 것이다. 4종을 한 번에 받으면 그때마다 문서 10개를 다시 골라야 한다.
    """
    payload = [(f.filename or "unknown", await f.read()) for f in files]
    return APIResponse(
        status="success",
        data=await ProfileService(session).replace(template_id, kind, payload),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# =============================================================================
# 회차 (PLAN_m1-stage3.md)
# =============================================================================


def _meta() -> dict:
    return {"requested_at": datetime.now(timezone.utc).isoformat()}


@router.post("/templates/{template_id}/rounds", status_code=202)
async def create_round(
    template_id: UUID,
    request: RoundCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """한 축의 회차를 만든다. 배분·조문 고르기는 여기서(회차 행 생성), 생성은 Celery."""
    svc = RoundService(session)
    rnd, _, _ = await svc.prepare(template_id, request.axis)
    task = run_round_task.apply_async(args=[str(rnd.id)], queue="generation")
    await svc.set_task(rnd.id, task.id)
    return APIResponse(status="success", data={"round": await svc.get(rnd.id), "task_id": task.id}, metadata=_meta())


@router.get("/templates/{template_id}/rounds")
async def list_rounds(
    template_id: UUID,
    axis: str | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[RoundResponse]]:
    return APIResponse(status="success", data=await RoundService(session).list(template_id, axis), metadata=_meta())


@router.get("/rounds/{round_id}")
async def get_round(
    round_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[RoundResponse]:
    return APIResponse(status="success", data=await RoundService(session).get(round_id), metadata=_meta())


@router.patch("/rounds/{round_id}/items/{seq}/verdict")
async def record_round_verdict(
    round_id: UUID,
    seq: int,
    request: VerdictRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[RoundResponse]:
    """전문가 판정(§7). fail은 reason 필수(fail_reasons 중 하나). 10건이 다 차도 잠기지 않는다 — 잠금과 시스템 판정은
    화면의 "시스템 채점"(POST /rounds/{id}/judge)이 한다 (2026-09-09 사용자 결정)."""
    data = await RoundService(session).record_verdict(round_id, seq, request.verdict, request.reason, request.memo)
    return APIResponse(status="success", data=data, metadata=_meta())


@router.post("/rounds/{round_id}/judge", status_code=202)
async def judge_round(
    round_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """시스템 채점 시작·다시 실행. 열린 회차는 10건 판정이 다 있어야 하며 이때 잠기고 계획이 갱신된다."""
    svc = RoundService(session)
    await svc.lock_for_judging(round_id)
    await svc.judge_inputs(round_id)
    task = run_judge_task.apply_async(args=[str(round_id)], queue="generation")
    await svc.set_task(round_id, task.id)
    return APIResponse(status="success", data={"round": await svc.get(round_id), "task_id": task.id}, metadata=_meta())


def _no_rationale(reason: str, allowed: list[str]) -> bool:
    """reason이 이유 코드(+구두점)뿐이면 참 — 근거 문장이 없다."""
    text = (reason or "").strip().rstrip(".。:：—–- ")
    return not text or text in allowed


@router.post("/rounds/{round_id}/recommend")
async def recommend_round(
    round_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[RoundResponse]:
    """미판정 항목에 LLM 추천 판정을 채운다 (전문가 판정 보조 — 확정 아님, M3 review/recommend와 같은 결정).

    채점기와 같은 재료(judge_material)를 보되 모델은 판정기(terra)가 아닌 추천기(M1_RECOMMENDER_*, sol)를 쓴다 —
    같으면 F1이 같은 모델끼리 비교가 된다. ponytail: 동기 호출을 to_thread로 병렬(5) — 10건에 수십 초.
    """
    import asyncio

    from core.adapters.kolas_judge import KolasJudge
    from core.adapters.text_llm import M1_RECOMMENDER_EFFORT, M1_RECOMMENDER_MODEL
    from modules.m1.rounds import fail_reasons, judge_material, machine_reason, normalize_reason

    svc = RoundService(session)
    rnd, items = await svc.recommend_inputs(round_id)
    docs = await svc.documents_text(rnd.template_id, rnd.profile_hashes.get("documents"))
    # 추천 불가(채점기 거부)로 남은 항목은 다시 대상이 된다 — 필터가 풀리면 그 항목만 다시 부른다
    targets = [i for i in items if not i.expert_verdict and (not i.recommendation or i.recommendation.get("refused"))]
    allowed = fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))
    judge = KolasJudge(model=M1_RECOMMENDER_MODEL, reasoning_effort=M1_RECOMMENDER_EFFORT)
    model = f"{M1_RECOMMENDER_MODEL}/{M1_RECOMMENDER_EFFORT}"
    semaphore = asyncio.Semaphore(5)

    async def _one(item) -> tuple[int, dict]:
        hard = machine_reason(item.machine_reasons, allowed)
        if hard:  # 시스템 판정과 같은 규칙 — 확정 실패는 LLM 없이 fail
            rationale = f"{hard} — 기계 검사: {', '.join(item.machine_reasons)}"
            return item.seq, {"verdict": "fail", "reason": hard, "rationale": rationale, "model": "machine"}
        judge.measurement_id = str(round_id)  # 증적 로그 상관용. scenario_id는 동시 호출이라 인자로 넘긴다
        rubric, variables = judge_material(RoundItem.model_validate(item).model_dump(), rnd.allocation, docs)
        assertion = {"type": "llm-rubric", "value": rubric}
        try:
            async with semaphore:
                result = await asyncio.to_thread(judge.grade, assertion, variables, item.scenario_id)
                # 근거 없이 이유 코드만 온 fail은 한 번 더 묻는다(실측: 가끔 코드만 적는다)
                if not result.passed and _no_rationale(result.reason, allowed):
                    result = await asyncio.to_thread(judge.grade, assertion, variables, item.scenario_id)
        except EvaluationError as e:
            # 채점기 거부(cyber_policy 등) — 이 항목만 '추천 불가'로 남기고 나머지 추천은 그대로 저장한다. 전문가가 직접 판정하면 된다
            return item.seq, {
                "verdict": None,
                "reason": None,
                "rationale": f"추천 불가 — 채점기 거부: {str(e)[:200]}",
                "model": model,
                "refused": True,
            }
        reason = None if result.passed else normalize_reason(result.reason, allowed)
        verdict = "pass" if result.passed else "fail"
        return item.seq, {"verdict": verdict, "reason": reason, "rationale": result.reason, "model": model}

    for seq, rec in await asyncio.gather(*[_one(i) for i in targets]):
        await svc.set_recommendation(round_id, seq, rec)
    return APIResponse(status="success", data=await svc.get(round_id), metadata=_meta())


def _file_response(rows: list[dict], name: str, fmt: str) -> Response:
    """CSV/MD 응답. 파일은 저장하지 않고 여기서 만든다(PLAN_m1-stage3 결정 1)."""
    if fmt == "md":
        # app 계층에서만 부른다 — 렌더러가 modules/m2 규약을 import한다
        from scripts.kolas_scenarios_to_md import render

        body, media, ext = render(rows, name + ".csv"), "text/markdown", "md"
    else:
        return _csv_response(CSV_FIELDS, rows, name)
    return Response(
        content=body,
        media_type=f"{media}; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.{ext}"},
    )


def _csv_response(fields: list[str], rows: list[dict], name: str, preamble: str = "") -> Response:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    # BOM: Excel이 UTF-8로 읽게. M2 업로드 파서는 BOM을 걷어 내므로 그대로 올려도 된다
    return Response(
        content="\ufeff" + preamble + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.csv"},
    )


@router.get("/templates/{template_id}/plans")
async def get_plan(
    template_id: UUID,
    axis: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PlanResponse]:
    """축별 생성 계획(SPEC_m1-generation-plan). 없으면 400 PLAN_MISSING."""
    from modules.m1.plan_service import PlanService

    return APIResponse(status="success", data=await PlanService(session).get(template_id, axis), metadata=_meta())


@router.post("/templates/{template_id}/plans", status_code=201)
async def create_plan(
    template_id: UUID,
    request: PlanCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PlanResponse]:
    """계획 만들기 — 회차 수·회차당 건수. 조문 없는 축은 힌트 LLM을 한 번 부른다(수십 초). 회차를 만든 계획은 못 덮어쓴다."""
    from modules.m1.plan_service import PlanService

    data = await PlanService(session).create(template_id, request.axis, request.rounds, request.per_round)
    return APIResponse(status="success", data=data, metadata=_meta())


@router.patch("/templates/{template_id}/plans/{axis}/extend")
async def extend_plan(
    template_id: UUID,
    axis: str,
    request: PlanExtendRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PlanResponse]:
    """회차 수 늘리기 — 예비 슬롯 회차를 뒤에 붙인다(FAIL 보충용)."""
    from modules.m1.plan_service import PlanService

    return APIResponse(
        status="success", data=await PlanService(session).extend(template_id, axis, request.rounds), metadata=_meta()
    )


@router.patch("/templates/{template_id}/plans/{axis}/hint")
async def set_plan_hint(
    template_id: UUID,
    axis: str,
    request: PlanHintRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PlanResponse]:
    """예정 회차의 상황 힌트 한 줄 고치기."""
    from modules.m1.plan_service import PlanService

    data = await PlanService(session).set_hint(template_id, axis, request.round_no, request.slot, request.hint)
    return APIResponse(status="success", data=data, metadata=_meta())


@router.get("/templates/{template_id}/pool")
async def get_pool(
    template_id: UUID,
    axis: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[PoolStatus]:
    """7단계 — 축 풀 현황(지금 프로필 해시와 같은 회차의 전문가 PASS, 단위별 목표 대비)."""
    return APIResponse(
        status="success", data=await RoundService(session).pool_status(template_id, axis), metadata=_meta()
    )


@router.get("/templates/{template_id}/pool/download")
async def download_pool(
    template_id: UUID,
    axis: str,
    fmt: str = "csv",
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """7단계 — 축별 확정 CSV/MD(scenarios_<축>100). 부족해도 있는 만큼 낸다(M2에 미리 올려 경로 확인용)."""
    rows = await RoundService(session).pool_rows(template_id, axis)
    return _file_response(rows, f"scenarios_{axis}100", fmt)


@router.get("/templates/{template_id}/results")
async def download_results(
    template_id: UUID,
    kind: str = Query(
        pattern="^(timing|agreement)$", description="timing=시간(TC1), agreement=정확도(TC2)"
    ),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """결과 CSV(SPEC_m1-results-csv) — 템플릿 전 축 회차, 회차 1건 = 1행. 파일은 저장하지 않는다."""
    fields, rows = await RoundService(session).result_rows(template_id, kind)
    preamble = "# 양성=PASS: TP=전문가 PASS·시스템 PASS, FP=전문가 FAIL·시스템 PASS\n" if kind == "agreement" else ""
    return _csv_response(fields, rows, f"m1_results_{kind}_{str(template_id)[:8]}", preamble)


@router.get("/rounds/{round_id}/download")
async def download_round(
    round_id: UUID,
    fmt: str = "csv",
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """회차 CSV/MD. 파일은 저장하지 않고 여기서 만든다(PLAN_m1-stage3 결정 1)."""
    svc = RoundService(session)
    rnd = await svc.get(round_id)
    return _file_response(await svc.rows_for_download(round_id), f"{rnd.axis}-R{rnd.round_no:03d}", fmt)


@router.post("/validate")
async def validate_test_cases(
    request: ValidateRequest,
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[ValidationResult]:
    """테스트케이스 품질 검증을 실행한다.

    Args:
        request: 검증 요청 (test_cases 목록).
        ragas_adapter: RAGAS 어댑터 (DI 주입).
        cost_tracker: LLM 비용 추적기 (DI 주입).

    Returns:
        APIResponse[ValidationResult]: 검증 결과.
    """
    validator = M1Validator(ragas_adapter, cost_tracker)
    result = await validator.validate_test_cases(request.test_cases)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/benchmark")
async def run_benchmark(
    request: BenchmarkRequest,
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[BenchmarkResult]:
    """전문가 골드 레이블 대비 시스템 판정의 벤치마크 정확도를 측정한다.

    Args:
        request: 벤치마크 요청 (test_cases, gold_labels).
        ragas_adapter: RAGAS 어댑터 (DI 주입).
        cost_tracker: LLM 비용 추적기 (DI 주입).

    Returns:
        APIResponse[BenchmarkResult]: 벤치마크 결과.
    """
    validator = M1Validator(ragas_adapter, cost_tracker)
    result = await validator.benchmark_accuracy(request.test_cases, request.gold_labels)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("/suites/{suite_id}/benchmark")
async def save_benchmark_result(
    suite_id: UUID,
    result: dict,
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[dict]:
    """벤치마크 결과를 S3에 저장한다."""
    import json

    path = f"test-suites/{suite_id}_benchmark.json"
    storage_adapter.upload(
        storage_adapter.default_bucket,
        path,
        json.dumps(result, ensure_ascii=False).encode("utf-8"),
    )
    return APIResponse(
        status="success",
        data={"artifact_path": path},
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/suites/{suite_id}/benchmark")
async def get_benchmark_result(
    suite_id: UUID,
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[dict]:
    """S3에서 벤치마크 결과를 조회한다."""
    import json

    path = f"test-suites/{suite_id}_benchmark.json"
    try:
        raw = storage_adapter.download(storage_adapter.default_bucket, path)
        data = json.loads(raw)
    except Exception:
        return APIResponse(
            status="success",
            data={},
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )
    return APIResponse(
        status="success",
        data=data,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# =============================================================================
# 배치 생성 API (Story 2.5)
# =============================================================================


@router.post("/batch")
async def start_batch_generation(
    request: BatchGenerationRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[BatchGenerationResponse]:
    """배치 생성 요청을 등록한다.

    Celery 작업을 생성하고 task_id를 반환한다.
    실제 생성은 Celery Worker에서 비동기로 처리된다.

    Args:
        request: 배치 생성 요청 (experiment_id, suite_name, items).
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[BatchGenerationResponse]: 작업 등록 결과.
    """
    # experiment_id 존재 확인
    from core.models.experiment import Experiment

    experiment = await session.get(Experiment, request.experiment_id)
    if experiment is None:
        raise DataGenerationError(
            message=f"실험을 찾을 수 없습니다: {request.experiment_id}",
            error_code="EXPERIMENT_NOT_FOUND",
            details={"experiment_id": str(request.experiment_id)},
        )

    # Celery 작업 전송
    items_data = [item.model_dump(mode="json") for item in request.items]
    task = run_batch_generation.delay(
        experiment_id=str(request.experiment_id),
        suite_name=request.suite_name,
        items=items_data,
    )

    return APIResponse(
        status="success",
        data=BatchGenerationResponse(
            task_id=task.id,
            suite_name=request.suite_name,
            total_items=len(request.items),
            status="queued",
        ),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/batch/{task_id}/progress")
async def get_batch_progress(
    task_id: str,
) -> APIResponse[BatchProgressResponse]:
    """배치 생성 진행률을 조회한다.

    Celery AsyncResult로 작업 상태와 메타데이터를 조회한다.

    Args:
        task_id: Celery 작업 ID.

    Returns:
        APIResponse[BatchProgressResponse]: 진행률 정보.
    """
    result = AsyncResult(task_id)

    if result.state == "PENDING":
        progress = BatchProgressResponse(
            task_id=task_id,
            status="PENDING",
            completed_items=0,
            total_items=0,
            progress_percent=0.0,
        )
    elif result.state in ("STARTED", "PROGRESS"):
        info = result.info or {}
        completed = info.get("completed", 0)
        total = info.get("total", 0)
        percent = (completed / total * 100.0) if total > 0 else 0.0
        progress = BatchProgressResponse(
            task_id=task_id,
            status=result.state,
            completed_items=completed,
            total_items=total,
            progress_percent=round(percent, 1),
        )
    elif result.state == "SUCCESS":
        data = result.result or {}
        batch_result = BatchResultResponse.model_validate(data)
        # SUCCESS 시 completed/total은 원본 item 수를 우선 사용한다.
        # Celery task 결과에 total_items가 포함되면 그 값을 사용하고,
        # 없으면 total_cases(생성된 케이스 수)로 fallback한다.
        total_items_count = data.get("total_items", data.get("total_cases", 0))
        progress = BatchProgressResponse(
            task_id=task_id,
            status="SUCCESS",
            completed_items=total_items_count,
            total_items=total_items_count,
            progress_percent=100.0,
            result=batch_result,
        )
    elif result.state == "FAILURE":
        error_msg = str(result.info) if result.info else "Unknown error"
        progress = BatchProgressResponse(
            task_id=task_id,
            status="FAILURE",
            completed_items=0,
            total_items=0,
            progress_percent=0.0,
            error=error_msg,
        )
    else:
        progress = BatchProgressResponse(
            task_id=task_id,
            status=result.state,
        )

    return APIResponse(
        status="success",
        data=progress,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# =============================================================================
# 비동기 벤치마크 API
# =============================================================================


@router.post("/benchmark/async", status_code=202)
async def run_benchmark_async(
    request: BenchmarkRequest,
) -> APIResponse[dict]:
    """비동기 벤치마크 실행. Celery 작업을 제출하고 task_id를 반환한다.

    Args:
        request: 벤치마크 요청 (test_cases, gold_labels).

    Returns:
        APIResponse[dict] (HTTP 202): task_id, status.
    """
    # Pydantic 모델 → dict 변환 (Celery JSON 직렬화)
    test_cases_data = [tc.model_dump(mode="json") for tc in request.test_cases]
    gold_labels_data = [gl.value for gl in request.gold_labels]

    task = run_benchmark_task.apply_async(
        args=[test_cases_data, gold_labels_data],
        queue="generation",
    )

    return APIResponse(
        status="success",
        data={
            "task_id": task.id,
            "status": "submitted",
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


# =============================================================================
# 비동기 작업 상태 조회 (M1 공통)
# =============================================================================


@router.get("/tasks/{task_id}/status")
async def get_task_status(task_id: str) -> APIResponse[dict]:
    """Celery 비동기 작업 상태를 조회한다.

    AsyncResult를 통해 작업 상태(PENDING/STARTED/PROGRESS/SUCCESS/FAILURE)를 반환한다.

    Args:
        task_id: Celery 작업 ID.

    Returns:
        APIResponse[dict]: task_id, state, progress, result, error.
    """
    result = celery_app.AsyncResult(task_id)
    progress = None
    task_result = None
    error = None

    if result.state == "PROGRESS":
        progress = result.info
    elif result.state == "STARTED":
        progress = result.info if result.info else None
    elif result.state == "SUCCESS":
        task_result = result.result
    elif result.state == "FAILURE":
        exc = result.result
        if isinstance(exc, ARFBaseError):
            error = {"code": exc.error_code, "message": exc.message}
        else:
            error = {"code": "UNKNOWN_ERROR", "message": str(exc)}

    return APIResponse(
        status="success",
        data={
            "task_id": task_id,
            "state": result.state,
            "progress": progress,
            "result": task_result,
            "error": error,
        },
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
