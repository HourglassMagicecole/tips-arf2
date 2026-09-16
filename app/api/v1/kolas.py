"""KOLAS 인증 측정 API — 설계 8장의 4개 화면에 대응한다.

    4. 수집   POST   /measurements/{id}/collect
    5. 판정   GET    /measurements/{id}/items  +  PATCH .../verdict
    6. 채점   POST   /measurements/{id}/score
    7. 결과   GET    /measurements/{id}

설계 8장이 못박은 핵심 규칙 두 가지가 이 계층에서 지켜진다.

    - 판정 화면에 시스템 판정을 노출하지 않는다. VerdictReviewItem에는 그 필드가
      아예 없다. 거르는 것이 아니라 담지 않는다 -- 필드가 있으면 언젠가 채워진다.
    - 전부 판정되기 전에는 채점할 수 없다. 이 가드는 서비스에 있고(비즈니스 로직),
      여기서는 그 예외가 그대로 400으로 나간다.
"""

from datetime import datetime, timezone
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from core.adapters.kolas_judge import KOLAS_RECOMMENDER_EFFORT, KOLAS_RECOMMENDER_MODEL, KolasJudge
from core.exceptions import EvaluationError
from core.schemas.response import APIResponse
from core.tasks.kolas_tasks import kolas_collect, kolas_score
from modules.m2.kolas_report import build_csv, build_markdown
from modules.m2.kolas_schemas import (
    ApproveRecommendationsResult,
    CollectionStartRequest,
    DatasetItem,
    MeasurementCreateRequest,
    MeasurementItem,
    MeasurementSummary,
    RecommendResult,
    ResultItem,
    TaskSubmitResponse,
    VerdictRequest,
    VerdictReviewItem,
)
from modules.m2.kolas_service import KolasService

logger = structlog.get_logger(__name__)
router = APIRouter()


def _now() -> dict:
    return {"requested_at": datetime.now(timezone.utc).isoformat()}


@router.get("/datasets")
async def list_datasets(
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[DatasetItem]]:
    """데이터셋 목록. 측정은 확정(confirmed)된 것으로만 열 수 있다."""
    items = await KolasService(session).list_datasets()
    return APIResponse(status="success", data=items, metadata=_now())


@router.post("/datasets")
async def import_dataset(
    name: str = Form(..., description="데이터셋 이름"),  # noqa: B008
    version: str = Form(..., description="버전"),  # noqa: B008
    file: UploadFile = File(..., description="시나리오 CSV"),  # noqa: B008
    category: str | None = Form(default=None, description="평가 축. 주면 CSV 내용과 대조한다"),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[DatasetItem]:
    """시나리오 CSV로 데이터셋을 등록한다. status는 draft다.

    500건을 화면 폼으로 넣지 않는다. 시나리오는 AI가 만들고 전문가가 검수하는
    산출물이라(설계 5.1) 파일로 들어오는 것이 자연스럽다.

    축을 나눠 올릴 때는 category를 함께 보낸다. 화면에서 고른 축과 파일 내용이
    어긋나면 서비스가 거절한다 -- 증적에 적히는 축 이름과 실제 내용이 달라진다.
    """
    raw = await file.read()
    dataset = await KolasService(session).import_dataset(name, version, raw.decode("utf-8-sig"), category=category)
    count = await KolasService(session)._count_scenarios(dataset.id)
    return APIResponse(
        status="success",
        data=DatasetItem(
            id=str(dataset.id),
            name=dataset.name,
            version=dataset.version,
            status=dataset.status,
            scenario_count=count,
        ),
        metadata=_now(),
    )


@router.post("/datasets/{dataset_id}/confirm")
async def confirm_dataset(
    dataset_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[DatasetItem]:
    """검수를 마친 데이터셋을 확정한다. 확정 후에만 측정에 쓸 수 있다."""
    service = KolasService(session)
    dataset = await service.confirm_dataset(dataset_id)
    count = await service._count_scenarios(dataset_id)
    return APIResponse(
        status="success",
        data=DatasetItem(
            id=str(dataset.id),
            name=dataset.name,
            version=dataset.version,
            status=dataset.status,
            scenario_count=count,
        ),
        metadata=_now(),
    )


@router.delete("/datasets/{dataset_id}")
async def delete_dataset(
    dataset_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[None]:
    """데이터셋을 지운다. 측정이 붙어 있으면 400 -- 측정을 먼저 지워야 한다."""
    await KolasService(session).delete_dataset(dataset_id)
    return APIResponse(status="success", data=None, metadata=_now())


@router.post("/measurements")
async def create_measurement(
    request: MeasurementCreateRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[MeasurementItem]:
    """측정 실행 1건을 연다."""
    measurement = await KolasService(session).create_measurement(UUID(request.dataset_id))
    return APIResponse(
        status="success",
        data=MeasurementItem(
            id=str(measurement.id),
            dataset_id=str(measurement.dataset_id),
            status=measurement.status,
            total_scenarios=measurement.total_scenarios,
            verdict_completed=measurement.verdict_completed,
        ),
        metadata=_now(),
    )


@router.get("/measurements")
async def list_measurements(
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[MeasurementItem]]:
    """측정 목록."""
    items = await KolasService(session).list_measurements()
    return APIResponse(status="success", data=items, metadata=_now())


@router.delete("/measurements/{measurement_id}")
async def delete_measurement(
    measurement_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[None]:
    """측정과 항목을 지운다. 수집·채점이 도는 중이면 400."""
    await KolasService(session).delete_measurement(measurement_id)
    return APIResponse(status="success", data=None, metadata=_now())


@router.get("/measurements/{measurement_id}")
async def get_measurement(
    measurement_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[MeasurementSummary]:
    """설계 8장의 7단계 화면 — 상태, 축별 Loss, 1건당 평균 framework_ms.

    loss와 speed는 산출 조건이 안 되면 null이다. 미판정을 pass로 치거나 빠진 건을
    평균에서 빼면 지표가 실제보다 좋아 보인다.
    """
    summary = await KolasService(session).summarize(measurement_id)
    return APIResponse(status="success", data=summary, metadata=_now())


@router.post("/measurements/{measurement_id}/collect")
async def start_collection(
    measurement_id: UUID,
    request: CollectionStartRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TaskSubmitResponse]:
    """설계 2.2의 4단계를 시작한다. 배치는 태스크가 스스로 이어 돈다.

    측정이 있는지 여기서 먼저 확인한다. 없는 id로 태스크를 띄우면 워커에서 실패하고
    사용자는 202만 받아 원인을 모른다.
    """
    service = KolasService(session)
    measurement = await service._get_measurement(measurement_id)
    service.require_not_running(measurement)

    collection_config = {
        key: value
        for key, value in (
            ("user_id", request.user_id),
            ("role", request.role),
        )
        if value is not None
    }

    task = kolas_collect.apply_async(
        args=(str(measurement_id), request.agent_base_url),
        kwargs={
            "offset": 0,
            "limit": request.batch_size,
            "collection_config": collection_config or None,
        },
    )
    logger.info("kolas_collection_submitted", measurement_id=str(measurement_id), task_id=task.id)
    return APIResponse(
        status="success",
        data=TaskSubmitResponse(task_id=task.id, measurement_id=str(measurement_id)),
        metadata=_now(),
    )


@router.post("/measurements/{measurement_id}/recommend")
async def recommend_verdicts(
    measurement_id: UUID,
    limit: int = Query(default=10, ge=1, le=50, description="한 번에 처리할 최대 건수"),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[RecommendResult]:
    """미판정 항목에 LLM 추천 판정을 채운다 (전문가 판정 보조 — 확정 아님, SPEC_m2-verdict-recommend).

    채점기와 같은 재료(기준 문장·질의·응답·문맥·기대 답)를 보되 모델은 추천기(KOLAS_RECOMMENDER_*, sol)다 —
    채점기(terra)와 같으면 Loss가 같은 모델끼리 비교가 된다. 시스템 판정은 여전히 내려주지 않는다.
    ponytail: 동기 호출을 to_thread로 병렬(5), 한 번에 limit건 — 100건은 화면이 remaining이 0일 때까지 반복해 부른다.
    """
    import asyncio

    from modules.m2.kolas_rubrics import resolve
    from modules.m2.kolas_runner import grading_variables

    service = KolasService(session)
    targets = await service.recommend_targets(measurement_id)
    batch, remaining = targets[:limit], max(0, len(targets) - limit)
    if not batch:
        return APIResponse(
            status="success", data=RecommendResult(recommended=0, failed=0, remaining=0), metadata=_now()
        )

    judge = KolasJudge(model=KOLAS_RECOMMENDER_MODEL, reasoning_effort=KOLAS_RECOMMENDER_EFFORT)
    judge.measurement_id = str(measurement_id)  # 증적 로그 상관용
    model = f"{KOLAS_RECOMMENDER_MODEL}/{KOLAS_RECOMMENDER_EFFORT}"
    await service.note_recommender(
        measurement_id, {"model": KOLAS_RECOMMENDER_MODEL, "reasoning_effort": KOLAS_RECOMMENDER_EFFORT}
    )
    semaphore = asyncio.Semaphore(5)

    async def _one(spec, response, item) -> tuple[object, dict | None]:
        variables = grading_variables(spec, response)
        async with semaphore:
            results = []
            for assertion in spec.assertions:
                # 동시 5건이 한 judge를 쓴다 — 속성에 적으면 로그 라벨이 섞이므로 인자로 넘긴다
                try:
                    results.append(
                        await asyncio.to_thread(judge.grade, resolve(assertion), variables, spec.scenario_id)
                    )
                except EvaluationError as exc:
                    # 추천기 거부(cyber_policy 등). M1과 같이 흔적만 남기고 다음 항목으로 간다.
                    # 전문가가 직접 판정하거나, 필터가 풀린 뒤 다시 추천하면 이 항목만 다시 돈다
                    return item, {"verdict": None, "refused": True, "error": str(exc)[:500], "model": model}
        # 채점기와 같은 규칙: 기준이 하나라도 걸리면 fail. 응답을 못 읽은 건(형식 오류)은 추천을 비운다
        if any(r.reason.startswith("채점 응답") for r in results):
            return item, None
        failed = [r for r in results if not r.passed]
        rationale = " / ".join(r.reason for r in (failed or results) if r.reason)
        return item, {"verdict": "fail" if failed else "pass", "rationale": rationale, "model": model}

    recommended = failed = 0
    for item, rec in await asyncio.gather(*[_one(*t) for t in batch]):
        if rec is None:
            failed += 1
            continue
        await service.set_recommendation(item, rec)
        if rec.get("refused"):
            failed += 1
        else:
            recommended += 1
    return APIResponse(
        status="success",
        data=RecommendResult(recommended=recommended, failed=failed, remaining=remaining),
        metadata=_now(),
    )


@router.get("/measurements/{measurement_id}/items")
async def list_review_items(
    measurement_id: UUID,
    category: str | None = Query(default=None, description="평가 축 필터"),  # noqa: B008
    offset: int = Query(default=0, ge=0),  # noqa: B008
    limit: int = Query(default=50, ge=1, le=200),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[VerdictReviewItem]]:
    """설계 2.2의 5단계 화면 — 전문가가 판정할 목록.

    응답에 시스템 판정이 없다. 보고 판정하면 전문가 판정과 시스템 판정이 독립적이지
    않게 되어 Loss가 의미를 잃는다.
    """
    service = KolasService(session)
    measurement = await service._get_measurement(measurement_id)
    items = await service.list_review_items(measurement_id, category=category, offset=offset, limit=limit)
    return APIResponse(
        status="success",
        data=items,
        metadata={
            **_now(),
            "offset": offset,
            "limit": limit,
            "verdict_completed": measurement.verdict_completed,
            "total_scenarios": measurement.total_scenarios,
        },
    )


@router.patch("/measurements/{measurement_id}/items/{scenario_id}/verdict")
async def record_verdict(
    measurement_id: UUID,
    scenario_id: str,
    request: VerdictRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[MeasurementItem]:
    """전문가 판정을 저장한다. pass 또는 fail만 받는다."""
    service = KolasService(session)
    await service.record_verdict(measurement_id, scenario_id, request.verdict)
    measurement = await service._get_measurement(measurement_id)
    return APIResponse(
        status="success",
        data=MeasurementItem(
            id=str(measurement.id),
            dataset_id=str(measurement.dataset_id),
            status=measurement.status,
            total_scenarios=measurement.total_scenarios,
            verdict_completed=measurement.verdict_completed,
        ),
        metadata=_now(),
    )


@router.post("/measurements/{measurement_id}/approve-recommendations")
async def approve_recommendations(
    measurement_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ApproveRecommendationsResult]:
    """추천이 있는 미판정 항목 전부를 추천값으로 판정 저장한다 — 화면의 페이지(20건)와 무관하게 한 번에.
    사람이 이미 누른 판정은 그대로 둔다 (2026-09-09: 페이지마다 눌러야 하던 것을 전체 적용으로)."""
    service = KolasService(session)
    approved = await service.approve_recommendations(measurement_id)
    measurement = await service._get_measurement(measurement_id)
    return APIResponse(
        status="success",
        data=ApproveRecommendationsResult(
            approved=approved,
            verdict_completed=measurement.verdict_completed,
            total_scenarios=measurement.total_scenarios,
        ),
        metadata=_now(),
    )


@router.get("/measurements/{measurement_id}/results")
async def list_results(
    measurement_id: UUID,
    mismatch_only: bool = Query(default=False, description="전문가와 시스템 판정이 다른 건만"),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[ResultItem]]:
    """건별 전문가 판정·시스템 판정 대조. 채점이 끝난 측정만 (400)."""
    results = await KolasService(session).list_results(measurement_id, mismatch_only=mismatch_only)
    return APIResponse(status="success", data=results, metadata=_now())


@router.get("/measurements/{measurement_id}/report")
async def download_report(
    measurement_id: UUID,
    format: str = Query(default="csv", pattern="^(csv|md)$", description="csv=원자료, md=요약"),  # noqa: A002, B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """증적 리포트를 내려준다.

    csv는 원자료(1행 = 시나리오 1건)로 심사관이 엑셀에서 직접 검산한다.
    md는 제출용 요약이다. 둘을 합치지 않는 이유는 500행이 문서에 박히면 읽을 수
    없기 때문이다.

    APIResponse로 감싸지 않는다. 브라우저가 그대로 파일로 저장해야 한다.
    """
    report = await KolasService(session).build_report(measurement_id)
    short_id = str(measurement_id)[:8]

    if format == "csv":
        # BOM을 붙여야 엑셀에서 한글이 깨지지 않는다
        body = build_csv(report)
        media_type = "text/csv; charset=utf-8"
        filename = f"kolas_{short_id}_raw.csv"
    else:
        body = build_markdown(report)
        media_type = "text/markdown; charset=utf-8"
        filename = f"kolas_{short_id}_report.md"

    logger.info("kolas_report_downloaded", measurement_id=str(measurement_id), format=format)
    return Response(
        content=body.encode("utf-8"),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/measurements/{measurement_id}/score")
async def start_scoring(
    measurement_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TaskSubmitResponse]:
    """설계 2.2의 6단계를 시작한다.

    판정이 끝나지 않았으면 여기서 막는다. 태스크를 띄운 뒤 워커에서 거절하면 사용자는
    202를 받고 한참 뒤에야 실패를 알게 된다. 같은 검사가 서비스에도 있으므로 이쪽을
    우회해도 채점은 돌지 않는다.
    """
    service = KolasService(session)
    measurement = await service._get_measurement(measurement_id)
    service.require_not_running(measurement)
    await service._require_all_verdicts(measurement)

    task = kolas_score.apply_async(args=(str(measurement_id),))
    logger.info("kolas_scoring_submitted", measurement_id=str(measurement_id), task_id=task.id)
    return APIResponse(
        status="success",
        data=TaskSubmitResponse(task_id=task.id, measurement_id=str(measurement_id)),
        metadata=_now(),
    )
