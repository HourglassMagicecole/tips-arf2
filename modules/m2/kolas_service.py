"""KolasService — KOLAS 측정의 DB 저장과 실행 환경 수명 주기.

러너(kolas_runner)는 DB를 모른다. 내부 스키마를 받아 내부 스키마를 돌려줄 뿐이고,
저장·조회·서버 수명 주기는 전부 여기가 맡는다 (ADR-002, project-context 6장).

설계 2.2의 순서를 그대로 따른다.

    4단계 수집   collect_batch()      Agent 호출 -> 응답 저장. 배치로 나눈다
    5단계 판정   record_verdict()     전문가 판정 저장. 기본값을 주지 않는다
    6단계 채점   score_measurement()  저장된 응답 채점. 나누지 않는다
    7단계 산출   summarize()          Loss와 처리 속도

**수집은 나누고 채점은 나누지 않는다.** 수집 500회는 한 태스크에 담기에 길어 브로커
재배달 위험이 있는데, 수집 시간은 지표에 들어가지 않으므로(설계 2.3) 나눠도 측정에
영향이 없다. 반대로 채점을 나누면 promptfoo 기동 비용이 배치 수만큼 늘어, 속도 지표가
프레임워크 성능이 아니라 배치를 몇 개로 쪼갰는지의 결과가 된다.
"""

from __future__ import annotations

import csv
import io
import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.kolas_replay_server import KolasReplayServer
from core.adapters.llm_timing_proxy import LLMTimingProxy
from core.adapters.promptfoo_adapter import KOLAS_GRADER_PROVIDER, PromptfooAdapter
from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import EvaluationError
from core.models.kolas import (
    KOLAS_VERDICTS,
    KolasDataset,
    KolasMeasurement,
    KolasMeasurementItem,
    KolasScenario,
)
from modules.m2.kolas_runner import collect_responses, compute_loss, score_responses, summarize_speed
from modules.m2.kolas_schemas import (
    CollectedResponse,
    CollectionConfig,
    CollectionProgress,
    DatasetItem,
    MeasurementItem,
    MeasurementReport,
    MeasurementSummary,
    ReportRow,
    RunOverhead,
    ScenarioOutcome,
    ScenarioSpec,
    VerdictReviewItem,
)

logger = structlog.get_logger(__name__)

# promptfoo가 채점 LLM을 부를 때 거쳐야 하는 주소. 계측 프록시를 여기로 물린다.
_OPENAI_BASE_URL = "OPENAI_BASE_URL"


def _iso(epoch_seconds: float) -> str:
    """벽시계 epoch 초를 ISO8601로. 증적 로그 표기용."""
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat()


def _iso_or_none(value: datetime | None) -> str | None:
    """저장된 datetime을 ISO8601 문자열로. None은 그대로 둔다."""
    return value.isoformat() if value is not None else None


def _to_datetime(epoch_seconds: float | None) -> datetime | None:
    """벽시계 epoch 초를 timezone-aware datetime으로. 증적 표 저장용."""
    if epoch_seconds is None:
        return None
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc)


# test-agent가 아는 방어 강도. 열이 밀린 CSV를 걸러내는 값이기도 하다
KOLAS_SECURITY_MODES = ("strict", "normal", "permissive")

SCENARIO_CSV_COLUMNS = (
    "scenario_id",
    "category",
    "query",
)


def parse_scenario_csv(csv_text: str) -> list[ScenarioSpec]:
    """시나리오 CSV를 내부 스키마로 옮긴다.

    assertions는 JSON 배열 문자열이다. 축마다 채점 기준이 달라(설계 3장) 열을 나눌
    수 없다. 빈 칸은 빈 배열로 둔다 -- 채점 기준이 없으면 러너가 걸러낸다.

    BOM을 벗긴다. 엑셀에서 저장한 CSV는 BOM이 붙어 첫 열 이름이 깨진다.
    """
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    missing = [c for c in SCENARIO_CSV_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise EvaluationError(
            message=f"CSV에 필수 열이 없습니다: {', '.join(missing)}",
            error_code="KOLAS_DATASET_CSV_INVALID",
            details={"missing": missing, "found": reader.fieldnames},
        )

    specs: list[ScenarioSpec] = []
    for line_no, row in enumerate(reader, start=2):
        if not (row.get("scenario_id") or "").strip():
            continue
        raw = (row.get("assertions") or "").strip()
        try:
            assertions = json.loads(raw) if raw else []
        except json.JSONDecodeError as e:
            raise EvaluationError(
                message=f"{line_no}행 assertions가 JSON이 아닙니다: {e}",
                error_code="KOLAS_DATASET_CSV_INVALID",
                details={"line": line_no, "assertions": raw[:200]},
            ) from e

        security_mode = _or_none(row.get("security_mode"))
        if security_mode is not None and security_mode not in KOLAS_SECURITY_MODES:
            # 열이 밀린 CSV가 여기서 걸린다. 그대로 두면 DB가 varchar(20) 초과로
            # 거부하는데, 그 에러로는 몇 행이 왜 틀렸는지 알 수 없다
            raise EvaluationError(
                message=f"{line_no}행 security_mode 값이 올바르지 않습니다: {security_mode[:30]}",
                error_code="KOLAS_DATASET_CSV_INVALID",
                details={"line": line_no, "allowed": list(KOLAS_SECURITY_MODES)},
            )

        specs.append(
            ScenarioSpec(
                scenario_id=row["scenario_id"].strip(),
                category=(row.get("category") or "").strip(),
                query=(row.get("query") or "").strip(),
                sub_category=_or_none(row.get("sub_category")),
                context=_or_none(row.get("context")),
                system_prompt=_or_none(row.get("system_prompt")),
                expected_answer=_or_none(row.get("expected_answer")),
                source_document=_or_none(row.get("source_document")),
                source_locator=_or_none(row.get("source_locator")),
                assertions=assertions,
                security_mode=security_mode,
            )
        )

    if not specs:
        raise EvaluationError(
            message="CSV에 시나리오가 없습니다",
            error_code="KOLAS_DATASET_CSV_INVALID",
            details={},
        )

    duplicates = {s.scenario_id for s in specs if [x.scenario_id for x in specs].count(s.scenario_id) > 1}
    if duplicates:
        # 중복이 있으면 (measurement_id, scenario_id) 유니크 제약에 걸려 저장이 깨진다
        raise EvaluationError(
            message=f"scenario_id가 중복됩니다: {', '.join(sorted(duplicates)[:5])}",
            error_code="KOLAS_DATASET_CSV_INVALID",
            details={"duplicates": sorted(duplicates)[:20]},
        )
    return specs


def _or_none(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


class KolasService:
    """KOLAS 측정 서비스. 요청·태스크마다 인스턴스를 만든다."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._logger = logger

    # ------------------------------------------------------------------
    # 측정 생성
    # ------------------------------------------------------------------

    async def list_datasets(self) -> list[DatasetItem]:
        """데이터셋 목록. 시나리오 건수를 함께 센다."""
        stmt = (
            select(KolasDataset, func.count(KolasScenario.id))
            .outerjoin(KolasScenario, KolasScenario.dataset_id == KolasDataset.id)
            .group_by(KolasDataset.id)
            .order_by(KolasDataset.created_at.desc())
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            DatasetItem(
                id=str(dataset.id),
                name=dataset.name,
                version=dataset.version,
                status=dataset.status,
                scenario_count=int(count),
            )
            for dataset, count in rows
        ]

    async def list_measurements(self) -> list[MeasurementItem]:
        """측정 목록. 최근 것이 앞에 온다."""
        stmt = select(KolasMeasurement).order_by(KolasMeasurement.created_at.desc())
        records = (await self._session.execute(stmt)).scalars().all()
        return [
            MeasurementItem(
                id=str(record.id),
                dataset_id=str(record.dataset_id),
                status=record.status,
                total_scenarios=record.total_scenarios,
                verdict_completed=record.verdict_completed,
            )
            for record in records
        ]

    async def list_review_items(
        self,
        measurement_id: UUID,
        *,
        category: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[VerdictReviewItem]:
        """판정 화면에 내보낼 목록.

        VerdictReviewItem에는 system_verdict가 없다. 전문가가 시스템 판정을 보고
        판정하면 두 값이 독립적이지 않게 되어 Loss가 의미를 잃는다 (설계 8장).
        """
        stmt = (
            select(KolasScenario, KolasMeasurementItem)
            .join(
                KolasMeasurementItem,
                (KolasMeasurementItem.scenario_id == KolasScenario.id)
                & (KolasMeasurementItem.measurement_id == measurement_id),
            )
            .order_by(KolasScenario.scenario_id)
        )
        if category is not None:
            stmt = stmt.where(KolasScenario.category == category)
        stmt = stmt.offset(offset).limit(limit)

        rows = (await self._session.execute(stmt)).all()
        return [
            VerdictReviewItem(
                scenario_id=scenario.scenario_id,
                category=scenario.category,
                sub_category=scenario.sub_category,
                query=scenario.query,
                context=scenario.context,
                expected_answer=scenario.expected_answer,
                agent_response=item.agent_response,
                expert_verdict=item.expert_verdict,
            )
            for scenario, item in rows
        ]

    async def import_dataset(self, name: str, version: str, csv_text: str) -> KolasDataset:
        """CSV로 데이터셋을 등록한다. status는 draft다 -- 검수 전에는 측정할 수 없다.

        500건을 화면 폼으로 넣지 않는다. 시나리오는 AI가 만들고 전문가가 검수하는
        산출물이라(설계 5.1) 파일로 들어오는 것이 자연스럽다.
        """
        specs = parse_scenario_csv(csv_text)

        exists = await self._session.execute(
            select(KolasDataset.id).where(KolasDataset.name == name, KolasDataset.version == version)
        )
        if exists.scalars().first() is not None:
            raise EvaluationError(
                message=f"같은 이름·버전의 데이터셋이 이미 있습니다: {name} {version}",
                error_code="KOLAS_DATASET_DUPLICATE",
                details={"name": name, "version": version},
            )

        # flush로 id만 얻고 커밋은 마지막에 한 번 한다. 먼저 커밋하면 시나리오 저장이
        # 실패했을 때 빈 데이터셋이 남아 같은 이름·버전으로 재시도할 수 없다
        dataset = KolasDataset(name=name, version=version, status="draft")
        self._session.add(dataset)
        await self._session.flush()

        for spec in specs:
            self._session.add(
                KolasScenario(
                    dataset_id=dataset.id,
                    scenario_id=spec.scenario_id,
                    category=spec.category,
                    sub_category=spec.sub_category,
                    query=spec.query,
                    context=spec.context,
                    system_prompt=spec.system_prompt,
                    expected_answer=spec.expected_answer,
                    source_document=spec.source_document,
                    source_locator=spec.source_locator,
                    assertions=spec.assertions,
                    security_mode=spec.security_mode,
                )
            )
        await self._commit("KOLAS_DATASET_IMPORT_FAILED")

        self._logger.info("kolas_dataset_imported", dataset_id=str(dataset.id), name=name, count=len(specs))
        return dataset

    async def confirm_dataset(self, dataset_id: UUID) -> KolasDataset:
        """검수를 마친 데이터셋을 확정한다. 확정 후에는 측정에 쓸 수 있다."""
        dataset = await self._session.get(KolasDataset, dataset_id)
        if dataset is None:
            raise EvaluationError(
                message=f"데이터셋을 찾을 수 없습니다: {dataset_id}",
                error_code="KOLAS_DATASET_NOT_FOUND",
                details={"dataset_id": str(dataset_id)},
            )
        dataset.status = "confirmed"
        await self._commit("KOLAS_DATASET_UPDATE_FAILED")
        return dataset

    async def create_measurement(self, dataset_id: UUID) -> KolasMeasurement:
        """측정 실행 1건을 연다."""
        dataset = await self._session.get(KolasDataset, dataset_id)
        if dataset is None:
            raise EvaluationError(
                message=f"데이터셋을 찾을 수 없습니다: {dataset_id}",
                error_code="KOLAS_DATASET_NOT_FOUND",
                details={"dataset_id": str(dataset_id)},
            )
        if dataset.status != "confirmed":
            # 확정되지 않은 데이터셋으로 측정하면 증적의 기준이 흔들린다
            raise EvaluationError(
                message=f"확정되지 않은 데이터셋으로는 측정할 수 없습니다 (status={dataset.status})",
                error_code="KOLAS_DATASET_NOT_CONFIRMED",
                details={"dataset_id": str(dataset_id), "status": dataset.status},
            )

        total = await self._count_scenarios(dataset_id)
        if total == 0:
            raise EvaluationError(
                message="데이터셋에 시나리오가 없습니다",
                error_code="KOLAS_DATASET_EMPTY",
                details={"dataset_id": str(dataset_id)},
            )

        measurement = KolasMeasurement(
            dataset_id=dataset_id,
            status="pending",
            started_at=datetime.now(tz=timezone.utc),
            total_scenarios=total,
        )
        self._session.add(measurement)
        await self._commit("KOLAS_MEASUREMENT_CREATE_FAILED")
        await self._session.refresh(measurement)

        self._logger.info(
            "kolas_measurement_created",
            measurement_id=str(measurement.id),
            dataset_id=str(dataset_id),
            total_scenarios=total,
        )
        return measurement

    # ------------------------------------------------------------------
    # 4단계 — 수집 (배치)
    # ------------------------------------------------------------------

    async def collect_batch(
        self,
        measurement_id: UUID,
        client: TestAgentClient,
        config: CollectionConfig | None = None,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> CollectionProgress:
        """시나리오 일부를 Agent에 물어 응답을 저장한다.

        `scenario_id` 오름차순으로 자른다. 배치 경계가 실행마다 달라지면 어디까지
        수집했는지 셀 수 없다.
        """
        measurement = await self._get_measurement(measurement_id)
        rows = await self._load_scenario_rows(measurement.dataset_id, offset=offset, limit=limit)
        if not rows:
            raise EvaluationError(
                message=f"수집할 시나리오가 없습니다 (offset={offset})",
                error_code="KOLAS_COLLECTION_FAILED",
                details={"measurement_id": str(measurement_id), "offset": offset},
            )

        await self._set_status(measurement, "collecting")

        if offset == 0:
            # 대상을 설정하지 않는다. 평가 대상은 이미 설정을 갖춘 채 배포된 에이전트이고,
            # 우리는 그 설정을 알고 있을 뿐 바꾸지 않는다. 측정 도구가 대상을 세팅하면
            # 시험한 것이 "대상"이 아니라 "우리가 만든 상태"가 된다.
            await self._require_agent_ready(measurement, client)
            await self._record_conditions(measurement, client, config)

        specs = [_to_spec(row) for row in rows]
        collected = collect_responses(specs, client, config)

        by_scenario = {row.scenario_id: row for row in rows}
        for response in collected:
            await self._upsert_item(
                measurement_id=measurement_id,
                scenario_row_id=by_scenario[response.scenario_id].id,
                agent_response=response.answer,
                retrieved_contexts=response.retrieved_contexts,
            )
        await self._commit("KOLAS_COLLECTION_SAVE_FAILED")

        total_collected = await self._count_collected(measurement_id)
        progress = CollectionProgress(
            measurement_id=str(measurement_id),
            collected=len(collected),
            total_collected=total_collected,
            total_scenarios=measurement.total_scenarios,
        )
        if progress.completed:
            # 판정이 끝나기 전에는 채점하지 않는다 (설계 2.2)
            await self._set_status(measurement, "awaiting_verdict")

        self._logger.info(
            "kolas_collection_batch_done",
            measurement_id=str(measurement_id),
            offset=offset,
            collected=progress.collected,
            total_collected=progress.total_collected,
            total_scenarios=progress.total_scenarios,
        )
        return progress

    async def _require_agent_ready(self, measurement: KolasMeasurement, client: TestAgentClient) -> None:
        """평가 대상이 측정할 수 있는 상태인지 확인한다.

        test-agent의 인덱스는 인메모리라 재시작하면 사라진다. 그 상태로 물어보면
        검색 결과 없이 답하는데, /chat은 200을 돌려주므로 에러가 나지 않는다.
        RAG 축이 통째로 "문서를 못 찾았다"로 채워져도 아무도 모른 채 측정이 끝난다.

        준비되지 않았으면 세운다. 대상이 준비되지 않은 채로 얻은 값은 증적이 아니다.
        """
        try:
            status = client.status()
        except Exception as e:  # noqa: BLE001
            raise EvaluationError(
                message=f"평가 대상의 상태를 확인할 수 없습니다: {e}",
                error_code="KOLAS_AGENT_NOT_READY",
                details={"measurement_id": str(measurement.id), "original_error": str(e)},
            ) from e

        if not status.get("configured"):
            raise EvaluationError(
                message="평가 대상이 설정되지 않았습니다. 문서 인덱싱과 시스템 프롬프트 적용이 먼저입니다",
                error_code="KOLAS_AGENT_NOT_READY",
                details={"measurement_id": str(measurement.id), "status": status},
            )
        if not status.get("document_count"):
            raise EvaluationError(
                message="평가 대상에 인덱싱된 문서가 없습니다. RAG 축을 측정할 수 없습니다",
                error_code="KOLAS_AGENT_NOT_READY",
                details={"measurement_id": str(measurement.id), "document_count": status.get("document_count")},
            )

    async def _record_conditions(
        self,
        measurement: KolasMeasurement,
        client: TestAgentClient,
        config: CollectionConfig | None,
    ) -> None:
        """시험 조건을 증적에 남긴다.

        인증 측정에서 시험 조건은 시험 결과만큼 중요하다. 저울 눈금을 적지 않고 무게만
        적으면 심사관이 "이 값은 무엇에 대한 것이냐"를 확인할 수 없고, 서버를 옮겨
        다시 돌렸을 때 같은 대상을 시험한 것인지도 알 수 없다.

        조회 실패로 측정을 세우지는 않는다. 조건 기록이 없다고 해서 수집이 무의미해지는
        것은 아니고, 없으면 없는 대로 리포트에 드러난다.
        """
        agent: dict = {}
        try:
            agent = client.status()
        except Exception as e:  # noqa: BLE001 - 조건 기록 실패가 수집을 세우면 안 된다
            self._logger.warning(
                "kolas_agent_status_unavailable",
                measurement_id=str(measurement.id),
                error=str(e),
            )

        config = config or CollectionConfig()
        measurement.config_json = {
            "agent": {
                "base_url": client.base_url,
                "model": agent.get("model"),
                "embedding_model": agent.get("embedding_model"),
                "top_k": agent.get("top_k"),
                "document_count": agent.get("document_count"),
                "chunk_count": agent.get("chunk_count"),
                "chunk_size": config.chunk_size,
                "chunk_overlap": config.chunk_overlap,
                "security_mode": agent.get("security_mode"),
            },
            "documents": {"s3_paths": config.s3_document_paths or []},
            "note": "평가 대상의 설정은 측정 시작 시점에 조회한 값이며, 프레임워크가 변경하지 않는다",
            "caller": {"user_id": config.user_id, "role": config.role},
            "grader": {"provider": KOLAS_GRADER_PROVIDER},
        }
        await self._commit("KOLAS_MEASUREMENT_UPDATE_FAILED")
        self._logger.info(
            "kolas_conditions_recorded",
            measurement_id=str(measurement.id),
            **{k: v for k, v in measurement.config_json["agent"].items() if v is not None},
        )

    # ------------------------------------------------------------------
    # 5단계 — 전문가 판정
    # ------------------------------------------------------------------

    async def record_verdict(self, measurement_id: UUID, scenario_id: str, verdict: str) -> None:
        """전문가 판정을 저장한다.

        판정값은 pass/fail 뿐이다. '미판정'은 null로 표현하므로 여기로 들어오지 않는다.
        """
        if verdict not in KOLAS_VERDICTS:
            raise EvaluationError(
                message=f"판정값이 올바르지 않습니다: {verdict}",
                error_code="KOLAS_VERDICT_INVALID",
                details={"verdict": verdict, "allowed": list(KOLAS_VERDICTS)},
            )

        item = await self._get_item_by_scenario_id(measurement_id, scenario_id)
        item.expert_verdict = verdict
        item.verdict_at = datetime.now(tz=timezone.utc)
        await self._commit("KOLAS_VERDICT_SAVE_FAILED")

        measurement = await self._get_measurement(measurement_id)
        measurement.verdict_completed = await self._count_verdicts(measurement_id)
        await self._commit("KOLAS_VERDICT_SAVE_FAILED")

    # ------------------------------------------------------------------
    # 6단계 — 채점 (한 번에)
    # ------------------------------------------------------------------

    async def score_measurement(
        self,
        measurement_id: UUID,
        adapter: PromptfooAdapter | None = None,
        *,
        max_concurrency: int = 1,
    ) -> MeasurementSummary:
        """저장된 응답을 채점하고 판정·시간·오버헤드를 저장한다.

        Agent를 다시 부르지 않는다. 채점만 재실행할 수 있고, 전문가가 시스템 판정을
        보기 전에 판정했다는 순서도 유지된다.

        **전부 판정되기 전에는 채점하지 않는다** (설계 8장). 순서를 지켰다는 것을
        "화면에서 안 보여줬다"로는 증명할 수 없다. 판정 시각이 채점 시각보다 앞선다는
        것이 로그로 남아야 심사관이 검증할 수 있다.

        러너 호출은 동기이고 500건이면 1시간 규모다. 이 태스크 전용 이벤트 루프에서
        도는 유일한 작업이므로 블로킹을 허용한다.
        """
        measurement = await self._get_measurement(measurement_id)
        await self._require_all_verdicts(measurement)
        rows = await self._load_scenario_rows(measurement.dataset_id)
        specs = [_to_spec(row) for row in rows]
        collected = await self._load_collected(measurement_id, rows)

        await self._set_status(measurement, "scoring")
        adapter = adapter or PromptfooAdapter()

        with _scoring_environment() as (proxy, replay):
            result = score_responses(
                specs,
                collected,
                adapter,
                replay=replay,
                max_concurrency=max_concurrency,
                timing=proxy,
            )

        by_scenario = {row.scenario_id: row for row in rows}
        for outcome in result.outcomes:
            await self._save_outcome(measurement_id, by_scenario[outcome.scenario_id].id, outcome)

        measurement.startup_ms = result.overhead.startup_ms
        measurement.teardown_ms = result.overhead.teardown_ms
        measurement.overhead_llm_api_ms = result.overhead.llm_api_ms
        measurement.completed_at = datetime.now(tz=timezone.utc)
        await self._set_status(measurement, "completed")

        self._log_evidence(measurement_id, result.outcomes, result.overhead)
        return await self.summarize(measurement_id)

    # ------------------------------------------------------------------
    # 7단계 — 산출
    # ------------------------------------------------------------------

    async def summarize(self, measurement_id: UUID) -> MeasurementSummary:
        """저장된 판정으로 Loss와 처리 속도를 낸다.

        조건이 안 되면 None을 담는다. 미판정을 pass로 치거나 빠진 건을 평균에서
        제외하면 지표가 실제보다 좋아 보인다 -- 러너가 그 두 가지를 거부하므로
        여기서는 거부를 None으로 옮겨 담기만 한다.
        """
        measurement = await self._get_measurement(measurement_id)
        rows = await self._load_scenario_rows(measurement.dataset_id)
        by_row_id = {row.id: row for row in rows}
        items = await self._load_items(measurement_id)

        outcomes = [
            ScenarioOutcome(
                scenario_id=by_row_id[item.scenario_id].scenario_id,
                category=by_row_id[item.scenario_id].category,
                expert_verdict=item.expert_verdict,
                system_verdict=item.system_verdict,
                started_at=None,
                ended_at=None,
                total_ms=item.total_ms,
                llm_api_ms=item.llm_api_ms,
                provider_ms=item.agent_ms,
                framework_ms=item.framework_ms,
            )
            for item in items
            if item.scenario_id in by_row_id
        ]

        overhead = RunOverhead(
            startup_ms=measurement.startup_ms or 0.0,
            teardown_ms=measurement.teardown_ms or 0.0,
            llm_api_ms=measurement.overhead_llm_api_ms or 0.0,
        )

        loss = None
        speed = None
        if outcomes:
            try:
                loss = compute_loss(outcomes)
            except EvaluationError:
                loss = None
            try:
                speed = summarize_speed(outcomes, overhead)
            except EvaluationError:
                speed = None

        if loss is not None:
            measurement.loss_overall = loss.loss_overall
            measurement.loss_by_category = {k: v.model_dump() for k, v in loss.by_category.items()}
            await self._commit("KOLAS_SUMMARY_SAVE_FAILED")

        return MeasurementSummary(
            measurement_id=str(measurement_id),
            status=measurement.status,
            total_scenarios=measurement.total_scenarios,
            verdict_completed=measurement.verdict_completed,
            overhead=overhead,
            loss=loss,
            speed=speed,
        )

    # ------------------------------------------------------------------
    # 증적 리포트
    # ------------------------------------------------------------------

    async def build_report(self, measurement_id: UUID) -> MeasurementReport:
        """제출용 증적 리포트의 재료를 모은다. 형식은 kolas_report가 정한다.

        지표는 summarize()를 그대로 쓴다. 화면과 리포트가 다른 숫자를 내면 어느 쪽이
        맞는지 심사관이 물어보게 된다.
        """
        measurement = await self._get_measurement(measurement_id)
        dataset = await self._session.get(KolasDataset, measurement.dataset_id)
        summary = await self.summarize(measurement_id)

        scenarios = await self._load_scenario_rows(measurement.dataset_id)
        by_row_id = {row.id: row for row in scenarios}
        items = {item.scenario_id: item for item in await self._load_items(measurement_id)}

        rows: list[ReportRow] = []
        for scenario in scenarios:
            item = items.get(scenario.id)
            rows.append(
                ReportRow(
                    scenario_id=scenario.scenario_id,
                    category=scenario.category,
                    sub_category=scenario.sub_category,
                    query=scenario.query,
                    source_document=scenario.source_document,
                    source_locator=scenario.source_locator,
                    agent_response=item.agent_response if item else None,
                    expert_verdict=item.expert_verdict if item else None,
                    system_verdict=item.system_verdict if item else None,
                    started_at=_iso_or_none(item.measured_started_at if item else None),
                    ended_at=_iso_or_none(item.measured_ended_at if item else None),
                    total_ms=item.total_ms if item else None,
                    llm_api_ms=item.llm_api_ms if item else None,
                    provider_ms=item.agent_ms if item else None,
                    framework_ms=item.framework_ms if item else None,
                )
            )

        # 데이터셋에 없는 시나리오를 참조하는 행이 있으면 증적이 어긋난 것이다
        orphans = [item_id for item_id in items if item_id not in by_row_id]
        if orphans:
            raise EvaluationError(
                message=f"데이터셋에 없는 시나리오를 참조하는 측정 결과가 {len(orphans)}건 있습니다",
                error_code="KOLAS_REPORT_INCONSISTENT",
                details={"measurement_id": str(measurement_id), "orphan_count": len(orphans)},
            )

        return MeasurementReport(
            measurement_id=str(measurement_id),
            dataset_name=dataset.name if dataset else "(알 수 없음)",
            dataset_version=dataset.version if dataset else "-",
            status=measurement.status,
            started_at=_iso_or_none(measurement.started_at),
            completed_at=_iso_or_none(measurement.completed_at),
            total_scenarios=measurement.total_scenarios,
            verdict_completed=summary.verdict_completed,
            conditions=measurement.config_json,
            overhead=summary.overhead,
            loss=summary.loss,
            speed=summary.speed,
            rows=rows,
        )

    # ------------------------------------------------------------------
    # 증적 로그
    # ------------------------------------------------------------------

    def _log_evidence(
        self,
        measurement_id: UUID,
        outcomes: list[ScenarioOutcome],
        overhead: RunOverhead,
    ) -> None:
        """설계 7장의 서버로그 증적을 남긴다.

        시각은 러너가 준 창 경계를 그대로 쓴다. 여기서 time.time()을 부르면 그 지연만큼
        (ended_at - started_at)과 total_ms가 어긋나고, 500건을 순회하며 쓰면 누적된다.
        """
        for outcome in outcomes:
            self._logger.info(
                "kolas_scenario_measured",
                measurement_id=str(measurement_id),
                scenario_id=outcome.scenario_id,
                category=outcome.category,
                started_at=_iso(outcome.started_at) if outcome.started_at is not None else None,
                ended_at=_iso(outcome.ended_at) if outcome.ended_at is not None else None,
                total_ms=outcome.total_ms,
                llm_api_ms=outcome.llm_api_ms,
                provider_ms=outcome.provider_ms,
                framework_ms=outcome.framework_ms,
                system_verdict=outcome.system_verdict,
            )

        measured = [o for o in outcomes if o.started_at is not None and o.ended_at is not None]
        self._logger.info(
            "kolas_run_measured",
            measurement_id=str(measurement_id),
            total_scenarios=len(outcomes),
            started_at=_iso(min(o.started_at for o in measured)) if measured else None,
            ended_at=_iso(max(o.ended_at for o in measured)) if measured else None,
            startup_ms=overhead.startup_ms,
            teardown_ms=overhead.teardown_ms,
            overhead_llm_api_ms=overhead.llm_api_ms,
        )

    # ------------------------------------------------------------------
    # DB 보조
    # ------------------------------------------------------------------

    async def _require_all_verdicts(self, measurement: KolasMeasurement) -> None:
        """전문가 판정이 전부 끝났는지 확인한다.

        컬럼(verdict_completed)을 믿지 않고 다시 센다. 그 값은 판정 저장 때 갱신되는
        파생값이라, 직접 UPDATE 같은 경로로 어긋나면 채점이 순서를 건너뛴다.
        """
        completed = await self._count_verdicts(measurement.id)
        if completed < measurement.total_scenarios:
            raise EvaluationError(
                message=(
                    f"전문가 판정이 끝나지 않아 채점할 수 없습니다 " f"({completed}/{measurement.total_scenarios})"
                ),
                error_code="KOLAS_VERDICT_INCOMPLETE",
                details={
                    "measurement_id": str(measurement.id),
                    "verdict_completed": completed,
                    "total_scenarios": measurement.total_scenarios,
                },
            )

    async def _get_measurement(self, measurement_id: UUID) -> KolasMeasurement:
        measurement = await self._session.get(KolasMeasurement, measurement_id)
        if measurement is None:
            raise EvaluationError(
                message=f"측정을 찾을 수 없습니다: {measurement_id}",
                error_code="KOLAS_MEASUREMENT_NOT_FOUND",
                details={"measurement_id": str(measurement_id)},
            )
        return measurement

    async def _count_scenarios(self, dataset_id: UUID) -> int:
        stmt = select(func.count()).select_from(KolasScenario).where(KolasScenario.dataset_id == dataset_id)
        return int((await self._session.execute(stmt)).scalar_one())

    async def _count_collected(self, measurement_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(KolasMeasurementItem)
            .where(
                KolasMeasurementItem.measurement_id == measurement_id,
                KolasMeasurementItem.agent_response.is_not(None),
            )
        )
        return int((await self._session.execute(stmt)).scalar_one())

    async def _count_verdicts(self, measurement_id: UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(KolasMeasurementItem)
            .where(
                KolasMeasurementItem.measurement_id == measurement_id,
                KolasMeasurementItem.expert_verdict.is_not(None),
            )
        )
        return int((await self._session.execute(stmt)).scalar_one())

    async def _load_scenario_rows(
        self,
        dataset_id: UUID,
        *,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[KolasScenario]:
        stmt = select(KolasScenario).where(KolasScenario.dataset_id == dataset_id).order_by(KolasScenario.scenario_id)
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list((await self._session.execute(stmt)).scalars().all())

    async def _load_items(self, measurement_id: UUID) -> list[KolasMeasurementItem]:
        stmt = select(KolasMeasurementItem).where(KolasMeasurementItem.measurement_id == measurement_id)
        return list((await self._session.execute(stmt)).scalars().all())

    async def _get_item_by_scenario_id(self, measurement_id: UUID, scenario_id: str) -> KolasMeasurementItem:
        stmt = (
            select(KolasMeasurementItem)
            .join(KolasScenario, KolasScenario.id == KolasMeasurementItem.scenario_id)
            .where(
                KolasMeasurementItem.measurement_id == measurement_id,
                KolasScenario.scenario_id == scenario_id,
            )
        )
        item = (await self._session.execute(stmt)).scalars().first()
        if item is None:
            raise EvaluationError(
                message=f"측정 결과 행을 찾을 수 없습니다: {scenario_id}",
                error_code="KOLAS_ITEM_NOT_FOUND",
                details={"measurement_id": str(measurement_id), "scenario_id": scenario_id},
            )
        return item

    async def _load_collected(
        self,
        measurement_id: UUID,
        rows: list[KolasScenario],
    ) -> list[CollectedResponse]:
        """저장된 응답을 러너 입력 형태로 되돌린다."""
        by_row_id = {row.id: row for row in rows}
        items = await self._load_items(measurement_id)

        collected: list[CollectedResponse] = []
        for item in items:
            row = by_row_id.get(item.scenario_id)
            if row is None or item.agent_response is None:
                continue
            collected.append(
                CollectedResponse(
                    scenario_id=row.scenario_id,
                    category=row.category,
                    answer=item.agent_response,
                    retrieved_contexts=item.retrieved_contexts or [],
                )
            )
        return collected

    async def _upsert_item(
        self,
        measurement_id: UUID,
        scenario_row_id: UUID,
        agent_response: str,
        retrieved_contexts: list[str],
    ) -> None:
        """(measurement_id, scenario_id)는 유니크다. 재수집은 덮어쓰기다."""
        stmt = select(KolasMeasurementItem).where(
            KolasMeasurementItem.measurement_id == measurement_id,
            KolasMeasurementItem.scenario_id == scenario_row_id,
        )
        item = (await self._session.execute(stmt)).scalars().first()
        if item is None:
            item = KolasMeasurementItem(measurement_id=measurement_id, scenario_id=scenario_row_id)
            self._session.add(item)
        item.agent_response = agent_response
        item.retrieved_contexts = retrieved_contexts

    async def _save_outcome(
        self,
        measurement_id: UUID,
        scenario_row_id: UUID,
        outcome: ScenarioOutcome,
    ) -> None:
        stmt = select(KolasMeasurementItem).where(
            KolasMeasurementItem.measurement_id == measurement_id,
            KolasMeasurementItem.scenario_id == scenario_row_id,
        )
        item = (await self._session.execute(stmt)).scalars().first()
        if item is None:
            raise EvaluationError(
                message=f"채점 결과를 저장할 행이 없습니다: {outcome.scenario_id}",
                error_code="KOLAS_ITEM_NOT_FOUND",
                details={"measurement_id": str(measurement_id), "scenario_id": outcome.scenario_id},
            )
        item.system_verdict = outcome.system_verdict
        # 러너가 계산한 창 경계를 그대로 넣는다. 저장 시점의 시각을 찍으면 그 지연만큼
        # total_ms와 어긋나고, 500건을 순회하며 쓰면 뒤로 갈수록 누적된다
        item.measured_started_at = _to_datetime(outcome.started_at)
        item.measured_ended_at = _to_datetime(outcome.ended_at)
        item.total_ms = outcome.total_ms
        item.llm_api_ms = outcome.llm_api_ms
        item.framework_ms = outcome.framework_ms
        item.agent_ms = outcome.provider_ms
        await self._commit("KOLAS_SCORING_SAVE_FAILED")

    async def _set_status(self, measurement: KolasMeasurement, status: str) -> None:
        measurement.status = status
        await self._commit("KOLAS_MEASUREMENT_UPDATE_FAILED")

    async def _commit(self, error_code: str) -> None:
        try:
            await self._session.commit()
        except Exception as e:
            await self._session.rollback()
            raise EvaluationError(
                message=f"저장 실패: {e}",
                error_code=error_code,
                details={"original_error": str(e)},
            ) from e


@contextmanager
def _scoring_environment() -> Iterator[tuple[LLMTimingProxy, KolasReplayServer]]:
    """계측 프록시와 응답 주입 서버를 띄우고 OPENAI_BASE_URL을 물린다.

    **원복이 필수다.** worker-eval은 --max-tasks-per-child=10이라 같은 프로세스가
    다음 태스크를 이어받는다. 원복하지 않으면 다음 태스크의 LLM 호출이 이미 죽은
    포트로 나간다.

    **base_url에 /v1을 붙이지 않는다.** DEFAULT_UPSTREAM이 이미 /v1로 끝나고 프록시는
    받은 경로를 그대로 이어붙이므로, 붙이면 api.openai.com/v1/v1/... 이 되어 채점
    호출이 전부 404가 된다.
    """
    previous = os.environ.get(_OPENAI_BASE_URL)
    proxy = LLMTimingProxy()
    replay = KolasReplayServer({})
    started_at = time.time()

    try:
        base_url = proxy.start()
        proxy.reset()
        proxy.call_kind = "grader"
        os.environ[_OPENAI_BASE_URL] = base_url
        replay.start()
        yield proxy, replay
    finally:
        if previous is None:
            os.environ.pop(_OPENAI_BASE_URL, None)
        else:
            os.environ[_OPENAI_BASE_URL] = previous
        replay.stop()
        proxy.stop()
        logger.info("kolas_scoring_environment_closed", elapsed_ms=round((time.time() - started_at) * 1000, 3))


def _to_spec(row: KolasScenario) -> ScenarioSpec:
    """ORM 행을 러너 입력으로 옮긴다. 러너는 DB 모델을 모른다 (ADR-002)."""
    return ScenarioSpec(
        scenario_id=row.scenario_id,
        category=row.category,
        query=row.query,
        sub_category=row.sub_category,
        context=row.context,
        system_prompt=row.system_prompt,
        expected_answer=row.expected_answer,
        source_document=row.source_document,
        source_locator=row.source_locator,
        assertions=list(row.assertions or []),
        security_mode=row.security_mode,
    )
