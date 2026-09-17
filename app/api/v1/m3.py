"""M3 모듈 API 엔드포인트.

파이프라인 구성 및 평가 지표 관련 엔드포인트를 제공한다.

엔드포인트 목록:
    GET  /pipeline/registry                        — 파이프라인 레지스트리 조회 (Story 4.1)
    POST /pipeline/config                          — 파이프라인 구성 생성 (Story 4.2)
    POST /optimization/start                       — 최적화 비동기 시작 (Story 4.3 AC-1, AC-3)
    GET  /optimization/{optimization_run_id}        — 최적화 실행 기록 조회 (Story 4.3 AC-2)
    GET  /optimization/task/{task_id}/status       — Celery task_id로 작업 상태 조회 (Story 4.3 AC-3)
    GET  /optimization/{id}/report                 — 최적 파라미터 조합 리포트 조회 (Story 4.4)
    GET  /optimization/{id}/report/download        — 최적 설정 YAML 다운로드 (Story 4.4)
    GET  /experiments/{id}/test-suites             — 실험별 TestSuite 목록 (Hotfix)
    GET  /experiments/{id}/data-hints              — 실험별 데이터 경로 힌트 조회 (Hotfix)

동기/비동기 패턴:
    M3Service 메서드가 동기(def)이므로 엔드포인트도 def로 선언하여
    FastAPI가 threadpool에서 자동 실행하게 한다.
    DB 직접 조회 엔드포인트(GET /optimization/{id})는 async def.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_m3_report_service, get_m3_service, get_settings, get_storage_adapter
from core.config import KST, Settings
from core.exceptions import OptimizationError
from core.schemas.response import APIResponse
from core.tasks.celery_app import celery_app
from core.tasks.m3_tasks import llm_optimize, rag_optimize, run_optimization
from modules.m3.schemas import (
    LLMOptimizationStartRequest,
    OptConfigExportRequest,
    OptConfigExportResponse,
    OptConfigImportRequest,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
    OptimizationProgressResponse,
    OptimizationReportResponse,
    OptimizationRunResponse,
    OptimizationStartRequest,
    OptimizationStartResponse,
    PipelineConfigRequest,
    PipelineRegistryResponse,
    RagSearchPlan,
    RagSuggestRequest,
    RagSuggestResponse,
    RAGTrackStartRequest,
    ReviewItem,
    ReviewStatusResponse,
    ReviewVerdictRequest,
    SearchPlan,
    SuggestVariantsRequest,
    SuggestVariantsResponse,
    TrialItem,
    VariantSuggestion,
)

logger = structlog.get_logger(__name__)
router = APIRouter()


# ==============================================================================
# 파이프라인 레지스트리 / 구성 (Story 4.1, 4.2)
# ==============================================================================


@router.get("/pipeline/registry")
def get_pipeline_registry() -> APIResponse[PipelineRegistryResponse]:
    """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다."""
    service = get_m3_service()
    result = service.get_pipeline_registry()
    return APIResponse(status="success", data=result)


@router.post("/pipeline/config", status_code=201)
def create_pipeline_config(
    request: PipelineConfigRequest,
) -> APIResponse[dict]:
    """파이프라인 구성을 생성하고 YAML을 S3에 업로드한다."""
    service = get_m3_service()
    s3_path = service.create_pipeline_config(request)
    return APIResponse(
        status="success",
        data={"s3_path": s3_path},
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


# ==============================================================================
# 최적화 엔드포인트 (Story 4.3)
# ==============================================================================


@router.post("/optimization/start", status_code=202)
def start_optimization(
    request: OptimizationStartRequest,
) -> APIResponse[OptimizationStartResponse]:
    """M3 최적화를 비동기로 시작한다.

    Celery 작업을 큐에 제출하고 task_id를 반환한다.

    Args:
        request: 최적화 시작 요청 (config, evaluation_run_id, experiment_id).

    Returns:
        APIResponse[OptimizationStartResponse] (HTTP 202).
    """
    service = get_m3_service()
    service.validate_optimization_request(request.config, request.objective_metrics)
    task = run_optimization.delay(
        config_json=request.config.model_dump(mode="json"),
        evaluation_run_id=request.evaluation_run_id,
        experiment_id=request.experiment_id,
        objective_metrics=request.objective_metrics,
    )
    return APIResponse(
        status="success",
        data=OptimizationStartResponse(
            task_id=task.id,
            optimization_status="queued",
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/llm/agent-persona")
async def get_agent_persona(
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> APIResponse[dict]:
    """test-agent의 현재 운영 구성(페르소나 원문·모델·effort·verbosity)을 돌려준다.

    LLM 트랙의 기본 프롬프트는 정의상 운영 페르소나 그 자체라(재설계 §4 기준 구성),
    화면이 매번 파일을 올리지 않고 여기서 자동으로 채운다. 증적용 sha256을 함께 준다.
    """
    import asyncio
    import hashlib

    from core.adapters.test_agent_client import TestAgentClient

    status = await asyncio.to_thread(TestAgentClient(settings.test_agent_url).status)
    # 운영 페르소나 = 기동 때 S3에서 읽은 원본(bootstrap). 현재 프롬프트는 판이 도는 동안 조합의 변형으로
    # 바뀌므로 출처로 쓰면 안 된다 (2026-09-03 사고). 옛 test-agent(bootstrap 값 없음)만 현재값으로 대신한다.
    bootstrap = status.get("bootstrap_system_prompt") or ""
    prompt = bootstrap or (status.get("system_prompt") or "")
    return APIResponse(
        status="success",
        data={
            "system_prompt": prompt,
            "persona_source": "bootstrap" if bootstrap else "current",
            "persona_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt else None,
            "model": status.get("model"),
            "reasoning_effort": status.get("reasoning_effort"),
            "verbosity": status.get("verbosity"),
            "security_mode": status.get("security_mode"),
            "configured": status.get("configured"),
        },
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/optimization/llm/start", status_code=202)
def start_llm_optimization(
    request: LLMOptimizationStartRequest,
) -> APIResponse[OptimizationStartResponse]:
    """M3 LLM 트랙 최적화를 비동기로 시작한다 (PLAN_m3-kolas-stage3.md Task E).

    탐색 공간을 검증(채점기 모델 금지·effort 유효값·조합 수)한 뒤 조합 직렬 체인을
    큐에 제출한다. 검증 실패는 전역 핸들러가 400으로 변환한다.
    """
    from core.adapters.kolas_judge import KOLAS_GRADER_MODEL
    from modules.m3.llm_track import validate_config

    validate_config(request.config, grader_model=KOLAS_GRADER_MODEL)
    task = llm_optimize.delay(
        config_json=request.config.model_dump(mode="json"),
        experiment_id=request.experiment_id,
    )
    return APIResponse(
        status="success",
        data=OptimizationStartResponse(
            task_id=task.id,
            optimization_status="queued",
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/optimization/rag/start", status_code=202)
def start_rag_optimization(
    request: RAGTrackStartRequest,
) -> APIResponse[OptimizationStartResponse]:
    """M3 RAG 판을 비동기로 시작한다 (PLAN_m3-kolas-stage4.md Task C).

    KOLAS 데이터셋으로 qa/corpus를 만들어 올리고, 조합 직렬 체인으로 AutoRAG 실행
    + terra 채점을 돈다. qa/corpus 경로는 setup이 덮어쓴다.
    """
    task = rag_optimize.delay(
        config_json={
            "dataset_id": request.dataset_id,
            "source_measurement_id": request.source_measurement_id,
            "documents_dir": request.documents_dir,
            "pipeline": request.pipeline.model_dump(mode="json"),
            "chunk_sizes": request.chunk_sizes,
            "chunk_overlap": request.chunk_overlap,
            "baseline_repeats": request.baseline_repeats,
            "fixed_plan": request.fixed_plan,
        },
        experiment_id=request.experiment_id,
    )
    return APIResponse(
        status="success",
        data=OptimizationStartResponse(
            task_id=task.id,
            optimization_status="queued",
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/fixed-plans/{track}/{category}")
def get_fixed_plan(track: str, category: str) -> APIResponse[dict]:
    """축별 고정 계획(SPEC_m3-fixed-plans §2) — 저장소 파일 seed-data/m3/fixed_plans/{track}/{축}.json.
    저장 기능은 없다(사용자 결정): 계획을 바꾸려면 파일을 고쳐 배포한다. sha256은 판 config_json에 남는 증적."""
    from modules.m3.fixed_plans import load_fixed_plan

    try:
        plan = load_fixed_plan(track, category)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if plan is None:
        raise HTTPException(status_code=404, detail=f"고정 계획이 없습니다: {track}/{category}")
    return APIResponse(status="success", data=plan, metadata={"requested_at": datetime.now(UTC).isoformat()})


# ==============================================================================
# 뒤집힘 재검토 — 개선도 확정 (PLAN_m3-kolas-stage5.md)
# ==============================================================================


async def _load_review_sources(session: AsyncSession, optimization_run_id: str):
    """run·best trial 판정(이후)·근거 측정의 전문가 판정(이전)을 모아 온다.

    예선=결승이 같은 judge(terra)이므로 best 조합의 예선 verdicts가 곧 이후 판정이다.
    """
    from uuid import UUID

    from core.models.kolas import KolasMeasurementItem, KolasScenario
    from core.models.m3_llm_trial import M3LlmTrialRecord
    from core.models.optimization_run import OptimizationRunRecord

    try:
        run_uuid = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    run = (
        await session.execute(select(OptimizationRunRecord).where(OptimizationRunRecord.id == run_uuid))
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="최적화 실행을 찾을 수 없습니다")
    if run.status != "completed" or run.best_trial_id is None:
        raise HTTPException(status_code=400, detail="완료된 판(best 조합 확정)에서만 재검토할 수 있습니다")

    source_measurement_id = (run.config_json or {}).get("source_measurement_id")
    if not source_measurement_id:
        raise HTTPException(
            status_code=400,
            detail="근거 M2 측정(source_measurement_id)이 시험 조건에 없습니다 — 이전 판정을 연결할 수 없습니다",
        )

    trial = (
        await session.execute(
            select(M3LlmTrialRecord).where(
                M3LlmTrialRecord.optimization_run_id == run_uuid,
                M3LlmTrialRecord.combo_index == run.best_trial_id,
            )
        )
    ).scalar_one_or_none()
    if trial is None or not trial.verdicts:
        raise HTTPException(status_code=400, detail="best 조합의 판정(verdicts)이 없습니다")
    system_after = {v["scenario_id"]: bool(v["passed"]) for v in trial.verdicts}
    verdict_detail = {v["scenario_id"]: v for v in trial.verdicts}

    rows = (
        await session.execute(
            select(KolasMeasurementItem, KolasScenario)
            .join(KolasScenario, KolasMeasurementItem.scenario_id == KolasScenario.id)
            .where(
                KolasMeasurementItem.measurement_id == UUID(str(source_measurement_id)),
                KolasMeasurementItem.expert_verdict.is_not(None),
            )
        )
    ).all()
    expert_before = {scenario.scenario_id: item.expert_verdict for item, scenario in rows}
    scenario_by_id = {scenario.scenario_id: scenario for _, scenario in rows}

    return run, source_measurement_id, expert_before, system_after, verdict_detail, scenario_by_id


def _review_response(run, extras: dict | None = None) -> ReviewStatusResponse:
    review = dict(run.flip_review or {})
    items = [ReviewItem(**{**item, **(extras or {}).get(item["scenario_id"], {})}) for item in review.get("items", [])]
    return ReviewStatusResponse(
        optimization_run_id=str(run.id),
        status=review.get("status", "not_started"),
        source_measurement_id=review.get("source_measurement_id"),
        flip_count=len(items),
        decided_count=sum(1 for i in items if i.expert_verdict),
        items=items,
        baseline_fail_count=run.baseline_fail_count,
        final_fail_count=run.final_fail_count,
        improvement_rate=run.improvement_rate,
        meets_improvement_target=run.meets_improvement_target,
        review_mismatch=review.get("mismatch"),
    )


async def _finalize_review(session: AsyncSession, run, expert_before, system_after, review_verdicts) -> None:
    """최종 실패 확정 → 개선도 계산 → run 갱신. flip_review.status='completed'."""
    from modules.m3.flip_review import finalize_fail_counts
    from modules.m3.kolas_metrics import calculate_improvement

    counts = finalize_fail_counts(expert_before, system_after, review_verdicts)
    improvement = calculate_improvement(counts["baseline_fail_count"], counts["final_fail_count"])

    review = dict(run.flip_review or {})
    review["status"] = "completed"
    review["completed_at"] = datetime.now(UTC).isoformat()
    # 안전판(PLAN §5 [5]): 채점기가 새 답안에서도 유효했는지. 리포트·화면이 개선도 옆에 같이 보인다
    review["mismatch"] = {
        k: counts[k] for k in ("scenario_count", "flip_count", "overridden_count", "review_mismatch_rate")
    }
    run.flip_review = review
    run.baseline_fail_count = improvement["baseline_fail_count"]
    run.final_fail_count = improvement["final_fail_count"]
    run.improvement_rate = improvement["improvement_rate"]
    run.improvement_basis = improvement["improvement_basis"]
    run.meets_improvement_target = improvement["meets_improvement_target"]
    await session.commit()


@router.post("/optimization/{optimization_run_id}/review/start")
async def start_flip_review(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ReviewStatusResponse]:
    """뒤집힘을 검출해 재검토를 연다. 뒤집힘 0건이면 즉시 개선도까지 확정한다."""
    from modules.m3.flip_review import detect_flips

    run, source_measurement_id, expert_before, system_after, _, _ = await _load_review_sources(
        session, optimization_run_id
    )
    flips = detect_flips(expert_before, system_after)
    run.flip_review = {
        "status": "in_review",
        "source_measurement_id": str(source_measurement_id),
        "started_at": datetime.now(UTC).isoformat(),
        "items": [{**flip, "decided_at": None} for flip in flips],
    }
    if not flips:
        await _finalize_review(session, run, expert_before, system_after, {})
    else:
        await session.commit()
    return APIResponse(status="success", data=_review_response(run))


@router.get("/optimization/{optimization_run_id}/review/flips.csv")
async def download_flips_csv(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """뒤집힌 건 CSV — best 조합에서 M2 전문가 판정과 M3 시스템 판정이 다른 시나리오 전부(양방향).
    실패→통과 행에는 재검토의 전문가 최종 판정·결정 시각(KST)이 붙는다.
    개선도 확정 후에만 준다 — 판정이 덜 찬 파일이 증적으로 나가면 안 된다."""
    from app.api.v1.m1 import _csv_response
    from modules.m3.flip_review import FLIP_CSV_FIELDS, flip_rows

    run, _, expert_before, system_after, _, _ = await _load_review_sources(session, optimization_run_id)
    if (run.flip_review or {}).get("status") != "completed":
        raise HTTPException(status_code=400, detail="개선도 확정 후에 내려받을 수 있습니다")
    head = {"optimization_run_id": str(run.id), "best_combo_index": run.best_trial_id}
    rows = [{**head, **r} for r in flip_rows(expert_before, system_after, (run.flip_review or {}).get("items", []))]
    return _csv_response(FLIP_CSV_FIELDS, rows, f"m3_{str(run.id)[:8]}_flips")


@router.get("/optimization/{optimization_run_id}/review")
async def get_flip_review(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ReviewStatusResponse]:
    """재검토 상태와 화면 재료(질의·기준·이후 응답)를 돌려준다."""
    from modules.m2.kolas_rubrics import criteria_text

    run, _, _, _, verdict_detail, scenario_by_id = await _load_review_sources(session, optimization_run_id)
    extras: dict[str, dict] = {}
    for item in (run.flip_review or {}).get("items", []):
        sid = item["scenario_id"]
        scenario = scenario_by_id.get(sid)
        detail = verdict_detail.get(sid, {})
        assertions = list(scenario.assertions or []) if scenario else []
        extras[sid] = {
            "query": scenario.query if scenario else None,
            "criteria": criteria_text(assertions[0]) if assertions else None,
            "answer": detail.get("answer"),
            "system_reason": detail.get("reason"),
        }
    return APIResponse(status="success", data=_review_response(run, extras))


@router.post("/optimization/{optimization_run_id}/review/verdict")
async def record_flip_verdict(
    optimization_run_id: str,
    request: ReviewVerdictRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ReviewStatusResponse]:
    """뒤집힌 건 하나의 전문가 판정을 즉시 저장한다 (건별 저장 — 중간에 죽어도 남는다)."""
    run, _, _, _, _, _ = await _load_review_sources(session, optimization_run_id)
    review = dict(run.flip_review or {})
    if review.get("status") != "in_review":
        raise HTTPException(status_code=400, detail="재검토가 열려 있지 않습니다 — review/start를 먼저 호출하세요")

    items = [dict(item) for item in review.get("items", [])]
    target = next((item for item in items if item["scenario_id"] == request.scenario_id), None)
    if target is None:
        raise HTTPException(status_code=400, detail="뒤집힌 건이 아닙니다 — 판정 대상은 뒤집힌 건뿐입니다")
    target["expert_verdict"] = request.expert_verdict
    target["decided_at"] = datetime.now(UTC).isoformat()
    review["items"] = items
    run.flip_review = review
    await session.commit()
    return APIResponse(status="success", data=_review_response(run))


@router.post("/optimization/{optimization_run_id}/review/recommend")
async def recommend_flip_verdicts(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ReviewStatusResponse]:
    """미판정 뒤집힘 건에 LLM 추천 판정을 채운다 (전문가 재검토 보조 — 확정 아님).

    ponytail: 항목별 동기 LLM 호출을 to_thread로 병렬(5) 실행 — 수십 초. 문제가
    되면 Celery task + 폴링으로 옮긴다 (suggest-variants와 같은 결정).
    """
    import asyncio

    from core.adapters.text_llm import (
        M3_REVIEW_RECOMMENDER_EFFORT,
        M3_REVIEW_RECOMMENDER_MODEL,
        TextLLMClient,
    )
    from modules.m2.kolas_rubrics import criteria_text
    from modules.m3.flip_review import (
        RECOMMEND_SYSTEM_PROMPT,
        build_recommendation_prompt,
        parse_recommendation,
    )

    run, _, _, _, verdict_detail, scenario_by_id = await _load_review_sources(session, optimization_run_id)
    review = dict(run.flip_review or {})
    if review.get("status") != "in_review":
        raise HTTPException(status_code=400, detail="재검토가 열려 있지 않습니다 — review/start를 먼저 호출하세요")

    items = [dict(item) for item in review.get("items", [])]
    targets = [i for i in items if not i.get("expert_verdict") and not i.get("recommended_verdict")]

    client = TextLLMClient(model=M3_REVIEW_RECOMMENDER_MODEL, reasoning_effort=M3_REVIEW_RECOMMENDER_EFFORT)
    semaphore = asyncio.Semaphore(5)

    async def _recommend(item: dict) -> None:
        sid = item["scenario_id"]
        scenario = scenario_by_id.get(sid)
        detail = verdict_detail.get(sid, {})
        assertions = list(scenario.assertions or []) if scenario else []
        prompt = build_recommendation_prompt(
            {
                **item,
                "query": scenario.query if scenario else None,
                "criteria": criteria_text(assertions[0]) if assertions else None,
                "answer": detail.get("answer"),
                "system_reason": detail.get("reason"),
            }
        )
        async with semaphore:
            text = await asyncio.to_thread(client.complete, RECOMMEND_SYSTEM_PROMPT, prompt)
        rec = parse_recommendation(text)
        item["recommended_verdict"] = rec["verdict"]
        item["recommendation_reason"] = rec["rationale"]
        item["recommended_by"] = f"{M3_REVIEW_RECOMMENDER_MODEL}/{M3_REVIEW_RECOMMENDER_EFFORT}"

    await asyncio.gather(*[_recommend(i) for i in targets])
    review["items"] = items
    run.flip_review = review
    await session.commit()

    extras = {
        i["scenario_id"]: {
            "query": (scenario_by_id.get(i["scenario_id"]).query if scenario_by_id.get(i["scenario_id"]) else None),
        }
        for i in items
    }
    return APIResponse(status="success", data=_review_response(run, extras))


@router.post("/optimization/{optimization_run_id}/review/complete")
async def complete_flip_review(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ReviewStatusResponse]:
    """전 건 판정 후 최종 실패 건수로 개선도를 확정한다 (expert_baseline)."""
    run, _, expert_before, system_after, _, _ = await _load_review_sources(session, optimization_run_id)
    review = dict(run.flip_review or {})
    if review.get("status") not in ("in_review", "completed"):
        raise HTTPException(status_code=400, detail="재검토가 열려 있지 않습니다 — review/start를 먼저 호출하세요")
    review_verdicts = {
        item["scenario_id"]: item["expert_verdict"] for item in review.get("items", []) if item.get("expert_verdict")
    }
    await _finalize_review(session, run, expert_before, system_after, review_verdicts)
    return APIResponse(status="success", data=_review_response(run))


async def _collect_expert_failures(
    session: AsyncSession, measurement_id: str, documents_dir: str
) -> tuple[str, list[dict], dict]:
    """M2 측정의 전문가 실패 건을 제안기 입력으로 편다 — LLM 트랙·RAG 판 공용 (PLAN §13·§14).

    검색 누락은 규칙(근거 조문 전문 ⊂ retrieved_contexts)이 여기서 가른다. (category, failures, documents) 반환.
    """
    from uuid import UUID

    from core.models.kolas import KolasMeasurement, KolasMeasurementItem, KolasScenario
    from modules.m2.kolas_rubrics import criteria_text
    from modules.m3.retrieval_miss import articles_from_documents, classify_retrieval, load_documents, parse_refs

    try:
        measurement_uuid = UUID(measurement_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    measurement = (
        await session.execute(select(KolasMeasurement).where(KolasMeasurement.id == measurement_uuid))
    ).scalar_one_or_none()
    if measurement is None:
        raise HTTPException(status_code=404, detail="측정을 찾을 수 없습니다")

    rows = (
        await session.execute(
            select(KolasMeasurementItem, KolasScenario)
            .join(KolasScenario, KolasMeasurementItem.scenario_id == KolasScenario.id)
            .where(
                KolasMeasurementItem.measurement_id == measurement_uuid,
                KolasMeasurementItem.expert_verdict == "fail",
            )
            .order_by(KolasScenario.scenario_id)
        )
    ).all()

    documents = load_documents(documents_dir)
    articles = articles_from_documents(documents)
    failures = []
    category = ""
    for item, scenario in rows:
        category = scenario.category
        assertions = list(scenario.assertions or [])
        raw = item.raw_result_json or {}
        refs = sorted(parse_refs(scenario.context, articles))
        failures.append(
            {
                "scenario_id": scenario.scenario_id,
                "query": scenario.query,
                "criteria": criteria_text(assertions[0]) if assertions else (scenario.expected_answer or ""),
                "answer": item.agent_response or "",
                "reason": str(raw.get("reason") or ""),
                "retrieval": classify_retrieval(scenario.context, item.retrieved_contexts, articles),
                "retrieved_contexts": list(item.retrieved_contexts or []),
                "evidence": "\n".join(articles[doc][number] for doc, number in refs),
            }
        )
    return category, failures, documents


@router.post("/llm-track/suggest-variants")
async def suggest_llm_variants(
    request: SuggestVariantsRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> APIResponse[SuggestVariantsResponse]:
    """M2 측정의 전문가 실패 건으로 탐색 계획을 제안한다 (PLAN §13).

    검색 누락은 규칙(근거 조문 전문 ⊂ retrieved_contexts)이 먼저 가르고, 조문을 받고도 실패한
    건만 LLM(채점기 모델)에 넘긴다. 제안은 증적이 아니며, 사용자가 편집·확정한 계획이 실행 시
    박제된다. ponytail: 동기 LLM 호출 1번을 to_thread로 기다린다(수십 초) — 요청이 길어져
    문제가 되면 Celery task + 폴링으로 옮긴다.
    """
    import asyncio

    from core.adapters.chunk_counter import count_chunks
    from core.adapters.test_agent_client import TestAgentClient
    from core.adapters.text_llm import TextLLMClient
    from modules.m3.variant_suggester import RETRIEVAL_CHUNK_SIZES, suggest_search_plan

    category, failures, documents = await _collect_expert_failures(
        session, request.measurement_id, request.documents_dir
    )

    # 검색 축 초기값의 근거: 지금 운영 구성과 chunk_size별 청크 수 (min(top_k, 청크 수)가 같은 쌍 합치기)
    current = await asyncio.to_thread(TestAgentClient(settings.test_agent_url).status)
    overlap = current.get("chunk_overlap") or 50
    chunk_counts = {
        size: count_chunks(list(documents.values()), chunk_size=size, chunk_overlap=overlap)
        for size in RETRIEVAL_CHUNK_SIZES
    }

    client = TextLLMClient()
    plan = await asyncio.to_thread(
        suggest_search_plan,
        category,
        failures,
        current=current,
        chunk_counts=chunk_counts,
        llm_call=client.complete,
    )
    current_summary = {
        k: current.get(k) for k in ("model", "reasoning_effort", "verbosity", "top_k", "chunk_size", "chunk_count")
    }
    return APIResponse(
        status="success",
        data=SuggestVariantsResponse(
            measurement_id=request.measurement_id,
            category=category,
            failure_count=len(failures),
            suggestions=[
                *(VariantSuggestion(**s, adopted=True) for s in plan["instructions"]),
                *(VariantSuggestion(**s, adopted=False) for s in plan["deferred_instructions"]),
            ],
            plan=SearchPlan(
                **{k: v for k, v in plan.items() if k not in ("instructions", "deferred_instructions")},
                current=current_summary,
            ),
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/optimization/rag/suggest")
async def suggest_rag_plan_route(
    request: RagSuggestRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> APIResponse[RagSuggestResponse]:
    """M2 RAG 축 측정의 전문가 실패 건으로 8노드 탐색 계획을 제안한다 (PLAN §14).

    실패 모으기·검색 누락 판별은 LLM 트랙과 같고, LLM에는 레지스트리의 고를 수 있는 표를 함께 준다.
    기준 구성의 생성 모델은 test-agent 운영 모델(/status)이다. 제안은 증적이 아니다 — 확정본이 판 시작 시 박제된다.
    """
    import asyncio

    from core.adapters.test_agent_client import TestAgentClient
    from core.adapters.text_llm import TextLLMClient
    from modules.m3.rag_plan_suggester import candidate_table, suggest_rag_plan

    category, failures, _ = await _collect_expert_failures(session, request.measurement_id, request.documents_dir)
    current = await asyncio.to_thread(TestAgentClient(settings.test_agent_url).status)
    table = candidate_table(get_m3_service().get_pipeline_registry().nodes)
    client = TextLLMClient()
    plan = await asyncio.to_thread(
        suggest_rag_plan,
        category,
        failures,
        table=table,
        llm_call=client.complete,
        baseline_model=current.get("model") or "gpt-5.6-luna",
    )
    return APIResponse(
        status="success",
        data=RagSuggestResponse(
            measurement_id=request.measurement_id,
            category=category,
            failure_count=len(failures),
            plan=RagSearchPlan(**plan),
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization-runs")
async def list_optimization_runs(
    experiment_id: str | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[OptimizationRunResponse]]:
    """최적화 실행 목록을 조회한다.

    Args:
        experiment_id: 필터링할 Experiment UUID (선택).
        session: DB 세션 (DI).

    Returns:
        APIResponse[list[OptimizationRunResponse]].
    """
    from uuid import UUID

    from sqlalchemy import select

    from core.models.optimization_run import OptimizationRunRecord

    stmt = select(OptimizationRunRecord).order_by(OptimizationRunRecord.created_at.desc())
    if experiment_id:
        try:
            exp_uuid = UUID(experiment_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e
        stmt = stmt.where(OptimizationRunRecord.experiment_id == exp_uuid)

    result = await session.execute(stmt)
    records = result.scalars().all()

    items = [
        OptimizationRunResponse(
            id=str(r.id),
            experiment_id=str(r.experiment_id),
            evaluation_run_id=str(r.evaluation_run_id) if r.evaluation_run_id else None,
            status=r.status,
            track=r.track,
            category=r.category,
            review_status=(r.flip_review or {}).get("status", "not_started"),
            meets_improvement_target=r.meets_improvement_target,
            avg_trial_seconds=r.avg_trial_seconds,
            meets_speed_target=r.meets_speed_target,
            total_trials=r.total_trials,
            best_trial_id=r.best_trial_id,
            improvement_rate=r.improvement_rate,
            best_config=r.best_config,
            weak_points=r.weak_points,
            artifact_path=r.artifact_path,
            started_at=r.started_at,
            completed_at=r.completed_at,
            created_at=r.created_at,
        )
        for r in records
    ]
    return APIResponse(
        status="success",
        data=items,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.delete("/optimization-runs/{optimization_run_id}")
async def delete_optimization_run(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """최적화 실행 기록을 삭제한다.

    DB 메타데이터와 로컬 AutoRAG 작업 디렉토리(리포 루트 마운트에 남는 산출물)를 지운다. S3 아티팩트는 남긴다.
    """
    from uuid import UUID

    from core.autorag_workdir import remove_run_workdirs
    from core.models.optimization_run import OptimizationRunRecord

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")

    config = record.config_json or {}
    # RAG 판은 pipeline.project_dir 아래 trial_N/<run_id>, 옛 흐름은 project_dir/<run_id>
    base_dir = (config.get("pipeline") or {}).get("project_dir") or config.get("project_dir") or ""
    removed_dirs = remove_run_workdirs(str(base_dir), optimization_run_id)

    await session.delete(record)
    await session.commit()

    return APIResponse(
        status="success",
        data={"deleted_optimization_run": 1, "removed_workdirs": removed_dirs},
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/{optimization_run_id}")
async def get_optimization_run(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[OptimizationRunResponse]:
    """최적화 실행 기록을 조회한다.

    Args:
        optimization_run_id: 조회할 최적화 실행 UUID (str).
        session: DB 세션 (DI).

    Returns:
        APIResponse[OptimizationRunResponse].

    Raises:
        HTTPException(404): 해당 ID의 기록이 없을 때.
    """
    from uuid import UUID

    from core.models.optimization_run import OptimizationRunRecord

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")

    return APIResponse(
        status="success",
        data=OptimizationRunResponse(
            id=str(record.id),
            experiment_id=str(record.experiment_id),
            evaluation_run_id=str(record.evaluation_run_id) if record.evaluation_run_id else None,
            status=record.status,
            track=record.track,
            category=record.category,
            review_status=(record.flip_review or {}).get("status", "not_started"),
            meets_improvement_target=record.meets_improvement_target,
            total_trials=record.total_trials,
            best_trial_id=record.best_trial_id,
            improvement_rate=record.improvement_rate,
            best_config=record.best_config,
            weak_points=record.weak_points,
            artifact_path=record.artifact_path,
            started_at=record.started_at,
            completed_at=record.completed_at,
            created_at=record.created_at,
        ),
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/optimization/{optimization_run_id}/rerun-failed", status_code=202)
async def rerun_failed_combinations(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """실패한 조합(채점기 거부 등)만 같은 구성으로 다시 실행하고 끝나면 best·속도를 다시 낸다.

    자동 재시도는 하지 않는다 — 거부 필터는 수십 분 뒤 풀리므로 사람이 때를 봐서 누른다(09-15 결정).
    재검토가 시작된 판은 막는다 — best가 바뀌면 재검토 대상이 달라진다.
    """
    from uuid import UUID

    from core.models.m3_llm_trial import M3LlmTrialRecord
    from core.models.optimization_run import OptimizationRunRecord
    from core.tasks.m3_tasks import build_rerun_chain

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e
    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")
    if record.status == "running":
        raise HTTPException(status_code=409, detail="진행 중인 판입니다")
    if record.track not in ("llm", "rag"):
        raise HTTPException(status_code=400, detail="KOLAS 판(llm·rag)만 다시 실행할 수 있습니다")
    if (record.flip_review or {}).get("status", "not_started") != "not_started":
        raise HTTPException(status_code=409, detail="재검토가 시작된 판은 다시 실행할 수 없습니다")

    stmt = select(M3LlmTrialRecord).where(
        M3LlmTrialRecord.optimization_run_id == record_id, M3LlmTrialRecord.status == "failed"
    )
    failed = [
        {"combo_index": t.combo_index, "combo_config": dict(t.combo_config or {})}
        for t in (await session.execute(stmt)).scalars().all()
    ]
    if not failed:
        raise HTTPException(status_code=400, detail="실패한 조합이 없습니다")

    record.status = "running"
    await session.commit()
    workflow = build_rerun_chain(optimization_run_id, record.track, failed).apply_async()
    logger.info(
        "m3_rerun_failed_dispatch", optimization_run_id=optimization_run_id, track=record.track, combos=len(failed)
    )
    return APIResponse(
        status="success",
        data={"optimization_run_id": optimization_run_id, "rerun": len(failed), "task_id": workflow.id},
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/{optimization_run_id}/trials")
async def list_optimization_trials(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[TrialItem]]:
    """판의 조합별 결과 목록 (LLM·RAG 공용). combo_index 순, verdicts 전문 제외."""
    from uuid import UUID

    from core.models.kolas import KolasMeasurement, KolasMeasurementItem, KolasScenario
    from core.models.m3_llm_trial import M3LlmTrialRecord
    from core.models.optimization_run import OptimizationRunRecord
    from modules.m3.flip_review import baseline_delta
    from modules.m3.llm_track import baseline_retrieval_summary

    try:
        run_uuid = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    # 기준(M2 전문가 판정) — 판이 근거 측정을 물고 있을 때만
    run = await session.get(OptimizationRunRecord, run_uuid)
    source_measurement_id = ((run.config_json or {}) if run else {}).get("source_measurement_id")
    expert_before: dict[str, str] = {}
    m2_agent: dict | None = None
    if source_measurement_id:
        source = await session.get(KolasMeasurement, UUID(str(source_measurement_id)))
        m2_agent = ((source.config_json or {}) if source else {}).get("agent")
        rows = await session.execute(
            select(KolasMeasurementItem.expert_verdict, KolasScenario.scenario_id)
            .join(KolasScenario, KolasMeasurementItem.scenario_id == KolasScenario.id)
            .where(
                KolasMeasurementItem.measurement_id == UUID(str(source_measurement_id)),
                KolasMeasurementItem.expert_verdict.is_not(None),
            )
        )
        expert_before = {sid: verdict for verdict, sid in rows.all()}
    baseline_fail_count = sum(1 for v in expert_before.values() if v == "fail") if expert_before else None
    # 기준 검색 설정은 LLM 판(test-agent 구성 탐색)에만 뜻이 있다 — RAG 판은 AutoRAG 파이프라인 자체를 바꾸므로
    # test-agent의 top_k·chunk를 붙이면 거짓 증적이 된다
    baseline_agent, baseline_source = (
        (None, None)
        if run is not None and run.track == "rag"
        else baseline_retrieval_summary(((run.config_json or {}) if run else {}).get("agent_baseline"), m2_agent)
    )

    result = await session.execute(
        select(M3LlmTrialRecord)
        .where(M3LlmTrialRecord.optimization_run_id == run_uuid)
        .order_by(M3LlmTrialRecord.combo_index)
    )
    items = []
    for r in result.scalars().all():
        delta = baseline_delta(expert_before, r.verdicts) if expert_before and r.verdicts else None
        items.append(
            TrialItem(
                combo_index=r.combo_index,
                combo_config={k: v for k, v in r.combo_config.items() if k != "system_prompt"},
                status=r.status,
                pass_count=r.pass_count,
                fail_count=r.fail_count,
                duration_seconds=r.duration_seconds,
                error_message=(r.error_message or None) and r.error_message[:300],
                improved=delta["improved"] if delta else None,
                regressed=delta["regressed"] if delta else None,
                net=delta["net"] if delta else None,
                baseline_fail_count=baseline_fail_count,
                baseline_agent=baseline_agent,
                baseline_source=baseline_source,
            )
        )
    return APIResponse(status="success", data=items, metadata={"requested_at": datetime.now(UTC).isoformat()})


@router.get("/optimization/task/{task_id}/status")
def get_optimization_status(
    task_id: str,
) -> APIResponse[OptimizationProgressResponse]:
    """Celery task_id로 작업 상태를 조회한다.

    Args:
        task_id: Celery task ID (POST /optimization/start 응답의 task_id).

    Returns:
        APIResponse[OptimizationProgressResponse] — 구조화된 진행 상태 응답.
    """
    result = celery_app.AsyncResult(task_id)
    task_result = None
    error = None
    current_trial = None
    total_trials = None
    trial_metrics = None
    optimization_run_id = None
    step = None
    ragas_current_trial = None
    ragas_total_trials = None

    if result.state == "PROGRESS":
        progress = result.info or {}
        current_trial = progress.get("current_trial")
        total_trials = progress.get("total_trials")
        trial_metrics = progress.get("trial_metrics")
        optimization_run_id = progress.get("optimization_run_id")
        step = progress.get("step")
        ragas_current_trial = progress.get("ragas_current_trial")
        ragas_total_trials = progress.get("ragas_total_trials")
    elif result.state == "SUCCESS":
        task_result = result.result
    elif result.state == "FAILURE":
        exc = result.result
        if isinstance(exc, OptimizationError):
            error = {"code": exc.error_code, "message": exc.message}
        else:
            error = {"code": "UNKNOWN_ERROR", "message": str(exc)}

    response_data = OptimizationProgressResponse(
        task_id=task_id,
        state=result.state,
        current_trial=current_trial,
        total_trials=total_trials,
        trial_metrics=trial_metrics,
        optimization_run_id=optimization_run_id,
        step=step,
        ragas_current_trial=ragas_current_trial,
        ragas_total_trials=ragas_total_trials,
        result=task_result,
        error=error,
    )

    return APIResponse(
        status="success",
        data=response_data,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


# ==============================================================================
# 최적화 리포트 엔드포인트 (Story 4.4)
# ==============================================================================


@router.get("/optimization/{optimization_run_id}/report")
async def get_optimization_report(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    storage_adapter=Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[OptimizationReportResponse]:
    """최적 파라미터 조합 리포트를 조회한다.

    완료된 최적화 실행의 결과를 구조화된 리포트 형식으로 반환한다.
    노드별 최적 모듈/파라미터, 성능 개선율, NFR-P06 달성 여부를 포함한다.

    Args:
        optimization_run_id: 최적화 실행 UUID
        session: DB 세션 (DI)

    Returns:
        APIResponse[OptimizationReportResponse]

    Raises:
        HTTPException(404): 해당 ID의 기록이 없을 때
        HTTPException(400): 최적화가 완료되지 않았을 때
    """
    from uuid import UUID

    from core.models.optimization_run import OptimizationRunRecord

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")

    report_service = get_m3_report_service()
    m3_service = get_m3_service()
    candidate_comparisons = None
    trial_results = None
    improvement_basis = None
    improvement_best_metric = None
    per_metric_improvements: list[dict] = []
    baseline_score = None
    optimized_score = None
    improvement_metric_names = None
    weak_points = record.weak_points
    suggested_testcases = None
    if record.artifact_path:
        try:
            artifact_bytes = storage_adapter.download(storage_adapter.default_bucket, record.artifact_path)
            artifact_data = json.loads(artifact_bytes.decode("utf-8"))
            if isinstance(artifact_data, dict):
                candidate_comparisons = artifact_data.get("candidate_comparisons")
                trial_results = artifact_data.get("trials")
                improvement_basis = artifact_data.get("improvement_basis")
                improvement_best_metric = artifact_data.get("improvement_best_metric")
                per_metric_improvements = artifact_data.get("per_metric_improvements", [])
                baseline_score = artifact_data.get("baseline_score")
                optimized_score = artifact_data.get("optimized_score")
                improvement_metric_names = artifact_data.get("improvement_metric_names")
                if "weak_points" in artifact_data:
                    weak_points = artifact_data.get("weak_points")
                if "suggested_testcases" in artifact_data:
                    suggested_testcases = artifact_data.get("suggested_testcases")
        except Exception as exc:
            logger.warning(
                "optimization_artifact_load_failed",
                optimization_run_id=optimization_run_id,
                artifact_path=record.artifact_path,
                error=str(exc),
            )

    improvement_rate = record.improvement_rate
    if record.evaluation_run_id is not None and trial_results:
        from core.models.evaluation_run import EvaluationRunRecord

        evaluation_record = await session.get(EvaluationRunRecord, record.evaluation_run_id)
        best_trial_metrics: dict[str, float] | None = None
        if isinstance(trial_results, list):
            for trial in trial_results:
                if not isinstance(trial, dict):
                    continue
                if trial.get("trial_id") == record.best_trial_id:
                    raw_metrics = trial.get("metrics")
                    if isinstance(raw_metrics, dict):
                        best_trial_metrics = raw_metrics
                    break

        if evaluation_record is not None and best_trial_metrics:
            if isinstance(improvement_metric_names, list) and improvement_metric_names:
                improvement_summary = m3_service.calculate_improvement_summary(
                    best_trial_metrics=best_trial_metrics,
                    selected_metrics=list(improvement_metric_names),
                    baseline_metrics=dict(evaluation_record.aggregate_metrics or {}),
                    all_trials=None,
                    fallback_improvement_rate=None,
                )
            else:
                improvement_summary = {
                    "improvement_rate": None,
                    "improvement_basis": "unavailable",
                    "improvement_best_metric": None,
                    "per_metric_improvements": [],
                    "baseline_score": None,
                    "optimized_score": None,
                    "improvement_metric_names": [],
                }
            improvement_rate = improvement_summary["improvement_rate"]
            improvement_basis = improvement_summary["improvement_basis"]
            improvement_best_metric = improvement_summary.get("improvement_best_metric")
            per_metric_improvements = improvement_summary.get("per_metric_improvements", [])
            baseline_score = improvement_summary["baseline_score"]
            optimized_score = improvement_summary["optimized_score"]
            improvement_metric_names = improvement_summary["improvement_metric_names"]

    # ORM datetime을 str로 변환 (이미 str인 경우 방어적 처리)
    started_at_raw = record.started_at
    if started_at_raw is not None and hasattr(started_at_raw, "isoformat"):
        started_at_str = started_at_raw.astimezone(KST).isoformat()
    else:
        started_at_str = str(started_at_raw) if started_at_raw else None

    completed_at_raw = record.completed_at
    if completed_at_raw is not None and hasattr(completed_at_raw, "isoformat"):
        completed_at_str = completed_at_raw.astimezone(KST).isoformat()
    else:
        completed_at_str = str(completed_at_raw) if completed_at_raw else None

    # KOLAS 판(expert_baseline)은 개선도가 산출물이 아니라 재검토 확정 때 run에 적힌다 — 그 값을 쓴다
    review_mismatch = None
    baseline_fail_count = final_fail_count = None
    if record.improvement_basis == "expert_baseline":
        improvement_rate, improvement_basis = record.improvement_rate, record.improvement_basis
        baseline_fail_count, final_fail_count = record.baseline_fail_count, record.final_fail_count
        review_mismatch = (record.flip_review or {}).get("mismatch")

    report = report_service.generate_report(
        optimization_run_id=str(record.id),
        status=record.status,
        total_trials=record.total_trials,
        best_trial_id=record.best_trial_id,
        improvement_rate=improvement_rate,
        improvement_basis=improvement_basis,
        baseline_fail_count=baseline_fail_count,
        final_fail_count=final_fail_count,
        review_mismatch=review_mismatch,
        baseline_score=baseline_score,
        optimized_score=optimized_score,
        improvement_metric_names=improvement_metric_names,
        improvement_best_metric=improvement_best_metric,
        per_metric_improvements=per_metric_improvements,
        best_config=record.best_config,
        candidate_comparisons=candidate_comparisons,
        trial_results=trial_results,
        weak_points=weak_points,
        suggested_testcases=suggested_testcases,
        artifact_path=record.artifact_path,
        started_at=started_at_str,
        completed_at=completed_at_str,
    )

    return APIResponse(
        status="success",
        data=report,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/optimization/{optimization_run_id}/report/download")
async def download_optimization_yaml(
    optimization_run_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> Response:
    """최적 설정 YAML 파일을 다운로드한다.

    완료된 최적화 실행의 best_config를 YAML 형식으로 직렬화하여
    파일 다운로드 응답을 반환한다.

    Args:
        optimization_run_id: 최적화 실행 UUID
        session: DB 세션 (DI)

    Returns:
        Response (application/x-yaml, Content-Disposition: attachment)

    Raises:
        HTTPException(404): 해당 ID의 기록이 없을 때
        HTTPException(400): 최적화 미완료 또는 best_config 없을 때
    """
    from uuid import UUID

    from core.models.optimization_run import OptimizationRunRecord

    try:
        record_id = UUID(optimization_run_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    record = await session.get(OptimizationRunRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="최적화 실행 기록을 찾을 수 없습니다")

    if record.status != "completed":
        raise OptimizationError(
            message=f"최적화가 완료되지 않았습니다 (현재 상태: {record.status})",
            error_code="OPTIMIZATION_NOT_COMPLETED",
            details={"status": record.status, "optimization_run_id": optimization_run_id},
        )

    report_service = get_m3_report_service()
    yaml_bytes = report_service.generate_yaml_bytes(record.best_config)

    return Response(
        content=yaml_bytes,
        media_type="application/x-yaml",
        headers={"Content-Disposition": f'attachment; filename="best_config_{optimization_run_id}.yaml"'},
    )


# ==============================================================================
# YAML 설정 관리 엔드포인트 (Story 4.7 — FR-M3-004)
# ==============================================================================


@router.post("/config/export")
def export_config(
    request: OptConfigExportRequest,
) -> APIResponse[OptConfigExportResponse]:
    """파이프라인 설정을 YAML 문자열로 내보낸다."""
    service = get_m3_service()
    result = service.export_config(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/config/import")
async def import_config(
    request: OptConfigImportRequest,
) -> APIResponse[OptConfigImportResponse]:
    """YAML 문자열을 파싱하고 유효성을 검증하여 설정을 불러온다."""
    service = get_m3_service()
    result = await service.import_config(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.post("/config/save", status_code=201)
async def save_config(
    config: OptimizationConfigYAML,
) -> APIResponse[OptConfigSaveResponse]:
    """설정을 S3에 YAML 파일로 저장한다."""
    service = get_m3_service()
    result = await service.save_config(config)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/config")
async def list_configs() -> APIResponse[list[OptConfigListItem]]:
    """S3에 저장된 M3 설정 파일 목록을 조회한다."""
    service = get_m3_service()
    result = await service.list_configs()
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/config/{config_id}")
async def get_config(
    config_id: str,
) -> APIResponse[OptimizationConfigYAML]:
    """S3에서 저장된 설정을 로딩한다.

    CONFIG_NOT_FOUND는 전역 에러 핸들러에서 HTTP 404로 매핑된다.
    """
    service = get_m3_service()
    result = await service.load_config(config_id)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


# ==============================================================================
# 실험별 데이터 경로 힌트 (Hotfix: m3-auto-paths)
# ==============================================================================


@router.get("/experiments/{experiment_id}/test-suites")
async def list_experiment_test_suites(
    experiment_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[list[dict]]:
    """실험에 속한 TestSuite 목록을 반환한다.

    M3 페이지에서 TestSuite 선택 드롭다운에 사용한다.
    TestSuite의 source_document_path를 포함하여 경로 자동 채움에 활용한다.
    """
    from uuid import UUID

    from core.models.test_suite import TestSuiteRecord

    try:
        exp_id = UUID(experiment_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    stmt = (
        select(TestSuiteRecord)
        .where(TestSuiteRecord.experiment_id == exp_id)
        .order_by(TestSuiteRecord.created_at.desc())
    )
    result = await session.execute(stmt)
    records = result.scalars().all()

    suites = [
        {
            "id": str(r.id),
            "name": r.name,
            "total_cases": r.total_cases,
            "artifact_path": r.artifact_path,
            "source_document_path": r.source_document_path,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records
    ]

    return APIResponse(
        status="success",
        data=suites,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )


@router.get("/experiments/{experiment_id}/data-hints")
async def get_experiment_data_hints(
    experiment_id: str,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[dict]:
    """실험의 이전 최적화 실행에서 데이터 경로를 힌트로 반환한다."""
    from uuid import UUID

    from core.models.optimization_run import OptimizationRunRecord

    try:
        exp_id = UUID(experiment_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="유효하지 않은 UUID 형식") from e

    hints: dict[str, str] = {}

    opt_stmt = (
        select(OptimizationRunRecord)
        .where(
            OptimizationRunRecord.experiment_id == exp_id,
            OptimizationRunRecord.status == "completed",
        )
        .order_by(OptimizationRunRecord.completed_at.desc())
        .limit(1)
    )
    opt_result = await session.execute(opt_stmt)
    opt_record = opt_result.scalar_one_or_none()

    if opt_record and opt_record.best_config:
        config = opt_record.best_config
        if config.get("project_dir"):
            hints["project_dir"] = config["project_dir"]
        if config.get("qa_data_path"):
            hints["qa_data_path"] = config["qa_data_path"]
        if config.get("corpus_data_path"):
            hints["corpus_data_path"] = config["corpus_data_path"]
        hints["source"] = "optimization_run"

    return APIResponse(
        status="success",
        data=hints,
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )
