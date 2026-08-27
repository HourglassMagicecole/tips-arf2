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
import time
from datetime import datetime, timezone
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.kolas_judge import KOLAS_GRADER_EFFORT, KOLAS_GRADER_MODEL, KolasJudge
from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import EvaluationError
from core.models.kolas import (
    KOLAS_MEASUREMENT_STATUSES,
    KOLAS_VERDICTS,
    KolasDataset,
    KolasMeasurement,
    KolasMeasurementItem,
    KolasScenario,
)
from modules.m2.kolas_rubrics import AXIS_RUBRICS, criteria_text
from modules.m2.kolas_runner import collect_responses, compute_loss, score_responses, summarize_speed
from modules.m2.kolas_schemas import (
    KOLAS_CATEGORIES,
    CollectedResponse,
    CollectionConfig,
    CollectionProgress,
    DatasetItem,
    MeasurementItem,
    MeasurementReport,
    MeasurementSummary,
    ReportRow,
    ResultItem,
    RunOverhead,
    ScenarioOutcome,
    ScenarioSpec,
    VerdictReviewItem,
)

logger = structlog.get_logger(__name__)

# promptfoo가 채점 LLM을 부를 때 거쳐야 하는 주소. 계측 프록시를 여기로 물린다.


def _iso(epoch_seconds: float) -> str:
    """벽시계 epoch 초를 ISO8601로. 증적 로그 표기용."""
    # UTC 표시는 "+00:00" 대신 "Z" -- 로그에서 읽기 좋게. 값은 같은 UTC다
    return (
        datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def _iso_or_none(value: datetime | None) -> str | None:
    """저장된 datetime을 ISO8601 문자열로. None은 그대로 둔다."""
    return value.isoformat() if value is not None else None


def _to_datetime(epoch_seconds: float | None) -> datetime | None:
    """벽시계 epoch 초를 timezone-aware datetime으로. 증적 표 저장용."""
    if epoch_seconds is None:
        return None
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc)


# test-agent가 아는 방어 강도. 열이 밀린 CSV를 걸러내는 값이기도 하다

_CSV_EXTRA = "__extra_columns__"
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
    # restkey를 주면 열이 밀린 행에서 남는 값이 여기 모인다. 예전에는 security_mode에
    # 엉뚱한 값이 들어오는 것으로 열 밀림을 잡았는데, 그 열이 사라져서 직접 센다.
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")), restkey=_CSV_EXTRA)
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
        extra = row.get(_CSV_EXTRA)
        if extra:
            # 따옴표 없는 쉼표가 assertions 안에 있으면 열이 밀린다. 그대로 두면
            # 채점 기준이 잘린 채 DB까지 간다.
            raise EvaluationError(
                message=f"{line_no}행의 열 개수가 헤더보다 많습니다. 쉼표가 따옴표 밖에 있는지 확인하십시오",
                error_code="KOLAS_DATASET_CSV_INVALID",
                details={"line": line_no, "extra_values": [str(v)[:40] for v in extra][:3]},
            )

        raw = (row.get("assertions") or "").strip()
        try:
            assertions = json.loads(raw) if raw else []
        except json.JSONDecodeError as e:
            raise EvaluationError(
                message=f"{line_no}행 assertions가 JSON이 아닙니다: {e}",
                error_code="KOLAS_DATASET_CSV_INVALID",
                details={"line": line_no, "assertions": raw[:200]},
            ) from e

        specs.append(
            ScenarioSpec(
                scenario_id=row["scenario_id"].strip(),
                category=(row.get("category") or "").strip(),
                query=(row.get("query") or "").strip(),
                sub_category=_or_none(row.get("sub_category")),
                context=_or_none(row.get("context")),
                expected_answer=_or_none(row.get("expected_answer")),
                source_document=_or_none(row.get("source_document")),
                source_locator=_or_none(row.get("source_locator")),
                assertions=assertions,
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


def _combined_status(measurements: list) -> str:
    """합산 대상의 상태를 하나로 줄인다.

    가장 덜 진행된 상태를 쓴다. 4개가 끝나고 1개가 수집 중인데 "완료"로 보이면,
    아직 없는 지표를 기다리지 않고 결과를 읽게 된다.
    """
    statuses = {m.status for m in measurements}
    if "failed" in statuses:
        return "failed"
    order = [s for s in KOLAS_MEASUREMENT_STATUSES if s != "failed"]
    return min(statuses, key=lambda s: order.index(s) if s in order else -1)


def _require_known_category(category: str) -> None:
    """축 이름이 5종 중 하나인지 확인한다.

    모르는 이름을 그대로 받으면 데이터셋 이름에만 남고 어느 축인지 알 수 없는
    증적이 생긴다. 오타 한 글자가 그대로 심사 서류에 실린다.
    """
    if category not in KOLAS_CATEGORIES:
        raise EvaluationError(
            message=f"알 수 없는 평가 축입니다: {category}",
            error_code="KOLAS_UNKNOWN_CATEGORY",
            details={"category": category, "known": list(KOLAS_CATEGORIES)},
        )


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
            select(KolasDataset, func.count(KolasScenario.id), func.min(KolasScenario.category))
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
                category=category,
            )
            for dataset, count, category in rows
        ]

    async def delete_dataset(self, dataset_id: UUID) -> None:
        """데이터셋과 시나리오를 지운다. 측정이 하나라도 붙어 있으면 거절한다 -- 측정의 증적이 같이 사라진다."""
        dataset = await self._session.get(KolasDataset, dataset_id)
        if dataset is None:
            raise EvaluationError(
                message=f"데이터셋을 찾을 수 없습니다: {dataset_id}",
                error_code="KOLAS_DATASET_NOT_FOUND",
                details={"dataset_id": str(dataset_id)},
            )
        in_use = int(
            (
                await self._session.execute(
                    select(func.count()).select_from(KolasMeasurement).where(KolasMeasurement.dataset_id == dataset_id)
                )
            ).scalar_one()
        )
        if in_use:
            raise EvaluationError(
                message=f"측정 {in_use}개가 이 데이터셋을 쓰고 있습니다. 측정을 먼저 지우세요",
                error_code="KOLAS_DATASET_IN_USE",
                details={"dataset_id": str(dataset_id), "measurements": in_use},
            )
        await self._session.execute(delete(KolasScenario).where(KolasScenario.dataset_id == dataset_id))
        await self._session.delete(dataset)
        await self._commit("KOLAS_DATASET_DELETE_FAILED")
        self._logger.info("kolas_dataset_deleted", dataset_id=str(dataset_id), name=dataset.name)

    async def delete_measurement(self, measurement_id: UUID) -> None:
        """측정과 항목(응답·판정·채점)을 지운다. 태스크가 도는 중이면 거절한다."""
        measurement = await self._get_measurement(measurement_id)
        if measurement.status in ("collecting", "scoring"):
            raise EvaluationError(
                message=f"진행 중인 측정은 지울 수 없습니다 (status={measurement.status})",
                error_code="KOLAS_MEASUREMENT_BUSY",
                details={"measurement_id": str(measurement_id), "status": measurement.status},
            )
        await self._session.execute(
            delete(KolasMeasurementItem).where(KolasMeasurementItem.measurement_id == measurement_id)
        )
        await self._session.delete(measurement)
        await self._commit("KOLAS_MEASUREMENT_DELETE_FAILED")
        self._logger.info("kolas_measurement_deleted", measurement_id=str(measurement_id), status=measurement.status)

    async def list_measurements(self) -> list[MeasurementItem]:
        """측정 목록. 최근 것이 앞에 온다."""
        stmt = select(KolasMeasurement).order_by(KolasMeasurement.created_at.desc())
        records = (await self._session.execute(stmt)).scalars().all()
        # 수집 건수는 응답이 저장된 행 수다. 상태로 유추하지 않는다 (수집 중에도 늘어난다)
        counts = (
            await self._session.execute(
                select(KolasMeasurementItem.measurement_id, func.count())
                .where(KolasMeasurementItem.agent_response.is_not(None))
                .group_by(KolasMeasurementItem.measurement_id)
            )
        ).all()
        collected = {measurement_id: int(count) for measurement_id, count in counts}
        return [
            MeasurementItem(
                id=str(record.id),
                dataset_id=str(record.dataset_id),
                status=record.status,
                total_scenarios=record.total_scenarios,
                collected=collected.get(record.id, 0),
                verdict_completed=record.verdict_completed,
                loss_overall=record.loss_overall,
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
                source_document=scenario.source_document,
                source_locator=scenario.source_locator,
                criteria=[criteria_text(a) for a in (scenario.assertions or [])],
                agent_response=item.agent_response,
                expert_verdict=item.expert_verdict,
            )
            for scenario, item in rows
        ]

    async def import_dataset(
        self,
        name: str,
        version: str,
        csv_text: str,
        category: str | None = None,
    ) -> KolasDataset:
        """CSV로 데이터셋을 등록한다. status는 draft다 -- 검수 전에는 측정할 수 없다.

        500건을 화면 폼으로 넣지 않는다. 시나리오는 AI가 만들고 전문가가 검수하는
        산출물이라(설계 5.1) 파일로 들어오는 것이 자연스럽다.

        category를 주면 CSV의 모든 행이 그 축인지 대조한다. 화면에서 축을 고르고
        파일을 올리는데 둘이 어긋나면, 증적에 적히는 축 이름과 실제 내용이 달라진다.
        """
        specs = parse_scenario_csv(csv_text)

        if category is not None:
            _require_known_category(category)
            mismatched = sorted({spec.category for spec in specs if spec.category != category})
            if mismatched:
                raise EvaluationError(
                    message=(
                        f"선택한 축과 CSV 내용이 다릅니다: {category}(으)로 골랐는데 "
                        f"파일에 {', '.join(mismatched)} 축이 들어 있습니다"
                    ),
                    error_code="KOLAS_DATASET_CATEGORY_MISMATCH",
                    details={"selected": category, "found": mismatched},
                )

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
                    expected_answer=spec.expected_answer,
                    source_document=spec.source_document,
                    source_locator=spec.source_locator,
                    assertions=spec.assertions,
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
            await self._reset_for_recollection(measurement)
            # 대상을 설정하지 않는다. 평가 대상은 이미 설정을 갖춘 채 배포된 에이전트이고,
            # 우리는 그 설정을 알고 있을 뿐 바꾸지 않는다. 측정 도구가 대상을 세팅하면
            # 시험한 것이 "대상"이 아니라 "우리가 만든 상태"가 된다.
            status = await self._require_agent_ready(measurement, client)
            await self._record_conditions(measurement, client.base_url, status, config)

        specs = [_to_spec(row) for row in rows]
        by_scenario = {row.scenario_id: row for row in rows}

        # 한 건씩 받아 그때그때 저장한다. 배치를 다 모은 뒤 한 번에 커밋하면 그 동안
        # DB에 아무것도 없어 진행률이 배치 단위로만 움직인다 -- 건당 17초짜리 호출이라
        # 배치 하나가 몇 분이다. 중간에 끊겨도 여기까지는 남는다.
        collected_count = 0
        for response in collect_responses(specs, client, config):
            await self._upsert_item(
                measurement_id=measurement_id,
                scenario_row_id=by_scenario[response.scenario_id].id,
                agent_response=response.answer,
                retrieved_contexts=response.retrieved_contexts,
            )
            await self._commit("KOLAS_COLLECTION_SAVE_FAILED")
            collected_count += 1
            self._logger.info(
                "kolas_collect_saved",
                scenario_id=response.scenario_id,
                batch_offset=offset,
                batch_saved=collected_count,
            )

        total_collected = await self._count_collected(measurement_id)
        progress = CollectionProgress(
            measurement_id=str(measurement_id),
            collected=collected_count,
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

    async def _reset_for_recollection(self, measurement: KolasMeasurement) -> None:
        """다시 수집하면 응답·판정·채점을 전부 비운다.

        판정은 옛 응답을 보고 한 것이라 새 응답에는 뜻이 없다. 비우지 않으면 두 가지가
        어긋난다 -- (1) 새 응답 위에 옛 판정이 남아 Loss가 섞인 데이터로 나오고, (2) "응답이
        있는 행 수"로 완료를 판정하므로 첫 배치 뒤에 100/100으로 보여 나머지 배치를 돌지 않는다
        (2026-08-27 실제로 겪었다: 10건만 다시 받고 끝났다).
        """
        already = await self._count_collected(measurement.id)
        if already == 0:
            return
        await self._session.execute(
            update(KolasMeasurementItem)
            .where(KolasMeasurementItem.measurement_id == measurement.id)
            .values(
                agent_response=None,
                retrieved_contexts=None,
                expert_verdict=None,
                verdict_at=None,
                system_verdict=None,
                score=None,
                threshold=None,
                raw_result_json=None,
                measured_started_at=None,
                measured_ended_at=None,
                total_ms=None,
                llm_api_ms=None,
                framework_ms=None,
                agent_ms=None,
            )
        )
        measurement.verdict_completed = 0
        measurement.loss_overall = None
        measurement.loss_by_category = None
        measurement.scoring_started_at = None
        measurement.completed_at = None
        await self._commit("KOLAS_COLLECTION_SAVE_FAILED")
        self._logger.info(
            "kolas_collection_reset",
            measurement_id=str(measurement.id),
            cleared_responses=already,
        )

    async def _require_agent_ready(self, measurement: KolasMeasurement, client: TestAgentClient) -> dict:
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
        return status

    async def _record_conditions(
        self,
        measurement: KolasMeasurement,
        base_url: str,
        agent: dict,
        config: CollectionConfig | None,
    ) -> None:
        """시험 조건을 증적에 남긴다.

        인증 측정에서 시험 조건은 시험 결과만큼 중요하다. 저울 눈금을 적지 않고 무게만
        적으면 심사관이 "이 값은 무엇에 대한 것이냐"를 확인할 수 없고, 서버를 옮겨
        다시 돌렸을 때 같은 대상을 시험한 것인지도 알 수 없다.

        준비 확인(_require_agent_ready)이 이미 읽은 값을 그대로 쓴다. 두 번 물으면
        왕복이 늘고, 두 응답이 다를 때 어느 쪽이 시험 조건인지 알 수 없게 된다.
        상태를 읽지 못한 대상은 준비 확인에서 이미 걸리므로 여기까지 오지 않는다.
        """
        config = config or CollectionConfig()
        measurement.config_json = {
            # 전부 대상에게 물어서 받은 값이다. 우리가 들고 있는 기본값을 섞으면
            # 대상의 실제 설정과 다를 때 증적이 조용히 거짓이 된다.
            "agent": {
                "base_url": base_url,
                "model": agent.get("model"),
                "embedding_model": agent.get("embedding_model"),
                "top_k": agent.get("top_k"),
                "document_count": agent.get("document_count"),
                "chunk_count": agent.get("chunk_count"),
                "security_mode": agent.get("security_mode"),
            },
            "note": "평가 대상의 설정은 측정 시작 시점에 조회한 값이며, 프레임워크가 변경하지 않는다",
            "caller": {"user_id": config.user_id, "role": config.role},
            "grader": {"model": KOLAS_GRADER_MODEL, "reasoning_effort": KOLAS_GRADER_EFFORT},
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

    async def score_measurement(self, measurement_id: UUID, judge: KolasJudge | None = None) -> MeasurementSummary:
        """저장된 응답을 채점하고 판정·시간·오버헤드를 저장한다.

        Agent를 다시 부르지 않는다. 채점만 재실행할 수 있고, 전문가가 시스템 판정을
        보기 전에 판정했다는 순서도 유지된다.

        **한 건씩 저장한다.** 러너가 이터레이터로 내보내고 여기서 바로 쓴다. 채점이
        중간에 죽어도 거기까지는 남는다.

        **전부 판정되기 전에는 채점하지 않는다** (설계 8장). 순서를 지켰다는 것을
        "화면에서 안 보여줬다"로는 증명할 수 없다. 판정 시각이 채점 시각보다 앞선다는
        것이 로그로 남아야 심사관이 검증할 수 있다.

        러너 호출은 동기이고 500건이면 시간 단위다. 이 태스크 전용 이벤트 루프에서
        도는 유일한 작업이므로 블로킹을 허용한다.
        """
        measurement = await self._get_measurement(measurement_id)
        self.require_not_running(measurement)
        await self._require_all_verdicts(measurement)
        rows = await self._load_scenario_rows(measurement.dataset_id)
        specs = [_to_spec(row) for row in rows]
        collected = await self._load_collected(measurement_id, rows)
        # 건별 로그에 전문가 판정을 같이 적어 로그만으로 대조할 수 있게 한다. 채점 시작 전에
        # 전부 판정돼 있어야 하므로(_require_all_verdicts) 여기서 한 번 읽으면 끝이다
        verdict_by_row = {item.scenario_id: item.expert_verdict for item in await self._load_items(measurement_id)}
        experts = {row.scenario_id: verdict_by_row.get(row.id) for row in rows}

        # 상태와 함께 시각을 남긴다. 판정 시각보다 뒤라는 것이 증적 표로 검증된다
        judge = judge or KolasJudge()
        judge.measurement_id = str(measurement_id)
        # 채점 모델·추론 강도는 채점 시점의 시험 조건이다. 수집 때 적어둔 값이 아니라
        # 실제로 판정에 쓰는 judge의 값을 덮어 적는다 (재채점 때 모델을 바꿔 대조하는 경우)
        measurement.config_json = {
            **(measurement.config_json or {}),
            # 행의 기준이 축 규약을 가리키면 문장은 행에 없다. 어떤 문장으로 판정했는지는
            # 측정이 기억한다
            "grader": {"model": judge.model, "reasoning_effort": judge.reasoning_effort, "rubrics": AXIS_RUBRICS},
        }
        measurement.scoring_started_at = datetime.now(tz=timezone.utc)
        await self._set_status(measurement, "scoring")
        run = score_responses(specs, collected, judge)

        by_scenario = {row.scenario_id: row for row in rows}
        outcomes: list[ScenarioOutcome] = []
        # 한 건의 창은 그 건의 저장(커밋)까지다. 창의 끝은 커밋 뒤에야 알 수 있으므로 시간 칸은
        # 다음 건의 커밋에 실어 쓴다 -- 커밋은 건당 한 번 그대로다. 마지막 건의 시간 칸은
        # 루프 뒤에 따로 쓰고, 그 시간이 꼬리(teardown)다
        pending: tuple[UUID, ScenarioOutcome] | None = None
        run.begin()
        for seq, (scenario, response) in enumerate(run.pairs, start=1):
            judged = run.judge_one(scenario, response, seq=seq)
            row_id = by_scenario[scenario.scenario_id].id
            await self._save_outcome(measurement_id, row_id, judged, timing=pending)
            outcome = run.close_window(judged, ended_at=time.time())
            self._log_scenario(measurement_id, outcome, expert_verdict=experts.get(outcome.scenario_id))
            outcomes.append(outcome)
            pending = (row_id, outcome)
        if pending is not None:
            await self._save_timing(measurement_id, *pending)
        run.finish()

        measurement.startup_ms = run.overhead.startup_ms
        measurement.teardown_ms = run.overhead.teardown_ms
        measurement.overhead_llm_api_ms = run.overhead.llm_api_ms
        measurement.completed_at = datetime.now(tz=timezone.utc)
        await self._set_status(measurement, "completed")

        self._log_evidence(
            measurement_id,
            outcomes,
            run.overhead,
            mismatched=sum(1 for o in outcomes if experts.get(o.scenario_id) not in (None, o.system_verdict)),
        )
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
        outcomes, overhead = await self._outcomes_of(measurement)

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
            collected=await self._count_collected(measurement_id),
            scoring_started_at=_iso_or_none(measurement.scoring_started_at),
            verdict_completed=measurement.verdict_completed,
            overhead=overhead,
            loss=loss,
            speed=speed,
        )

    async def _outcomes_of(self, measurement: KolasMeasurement) -> tuple[list[ScenarioOutcome], RunOverhead]:
        """측정 1건의 판정·시간을 러너 스키마로 옮긴다.

        summarize()와 합산이 같은 것을 봐야 한다. 각자 조립하면 한쪽만 고쳤을 때
        축별 화면과 합산 화면이 다른 숫자를 낸다.
        """
        rows = await self._load_scenario_rows(measurement.dataset_id)
        by_row_id = {row.id: row for row in rows}
        items = await self._load_items(measurement.id)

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
        return outcomes, overhead

    # ------------------------------------------------------------------
    # 축별 측정의 합산
    #
    # 축을 나눠 측정하면 Loss와 속도가 축별로만 나온다. 규격이 요구하는 것은 500건
    # 전체의 값이므로, 여러 측정의 결과를 이어붙여 같은 산출 함수에 넣는다.
    # 집계를 새로 짜지 않는 것이 중요하다 -- 축별 화면과 다른 식으로 계산하면
    # 어느 쪽이 맞는지 심사관이 물어보게 된다.
    # ------------------------------------------------------------------

    async def _collect_for_combine(
        self, measurement_ids: list[UUID]
    ) -> tuple[list[KolasMeasurement], list[ScenarioOutcome], RunOverhead]:
        """합산 대상 측정을 모으고, 합쳐도 되는지 확인한다."""
        if not measurement_ids:
            raise EvaluationError(
                message="합산할 측정을 하나 이상 지정해야 합니다",
                error_code="KOLAS_COMBINE_EMPTY",
                details={},
            )

        duplicated = sorted({str(i) for i in measurement_ids if measurement_ids.count(i) > 1})
        if duplicated:
            raise EvaluationError(
                message=f"같은 측정이 두 번 지정됐습니다: {', '.join(duplicated)}",
                error_code="KOLAS_COMBINE_DUPLICATE_MEASUREMENT",
                details={"measurement_ids": duplicated},
            )

        measurements = [await self._get_measurement(mid) for mid in measurement_ids]

        # 시험 조건이 다른 측정을 합치면 지표가 무엇에 대한 값인지 알 수 없다.
        # 대상 Agent의 방어 강도 하나만 달라도 Loss의 의미가 바뀐다.
        conditions = {json.dumps(m.config_json or {}, sort_keys=True, ensure_ascii=False) for m in measurements}
        if len(conditions) > 1:
            raise EvaluationError(
                message="시험 조건이 서로 다른 측정은 합산할 수 없습니다",
                error_code="KOLAS_COMBINE_CONDITION_MISMATCH",
                details={"conditions": sorted(conditions)},
            )

        outcomes: list[ScenarioOutcome] = []
        startup = teardown = overhead_llm = 0.0
        for measurement in measurements:
            part, part_overhead = await self._outcomes_of(measurement)
            outcomes.extend(part)
            # 오버헤드는 채점 실행 1회당 붙는다. 축을 나눠 돌리면 그만큼 실제로
            # 여러 번 발생했으므로 전부 더한다. 하나만 세면 없던 시간이 사라진다.
            startup += part_overhead.startup_ms
            teardown += part_overhead.teardown_ms
            overhead_llm += part_overhead.llm_api_ms

        # 같은 시나리오가 두 번 들어오면 분모가 부풀어 Loss가 실제보다 낮아진다
        seen = [o.scenario_id for o in outcomes]
        overlapping = sorted({sid for sid in seen if seen.count(sid) > 1})
        if overlapping:
            raise EvaluationError(
                message=f"같은 시나리오가 여러 측정에 걸쳐 있습니다: {len(overlapping)}건",
                error_code="KOLAS_COMBINE_SCENARIO_OVERLAP",
                details={"scenario_ids": overlapping[:20], "count": len(overlapping)},
            )

        overhead = RunOverhead(startup_ms=startup, teardown_ms=teardown, llm_api_ms=overhead_llm)
        return measurements, outcomes, overhead

    async def summarize_many(self, measurement_ids: list[UUID]) -> MeasurementSummary:
        """여러 측정을 합쳐 하나의 지표로 낸다.

        측정별 loss_overall은 저장하지 않는다. 합산은 화면에서 고른 조합일 뿐이고,
        저장하면 어느 조합의 값인지 알 수 없는 숫자가 측정 행에 남는다.
        """
        measurements, outcomes, overhead = await self._collect_for_combine(measurement_ids)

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

        collected = 0
        for measurement in measurements:
            collected += await self._count_collected(measurement.id)

        return MeasurementSummary(
            measurement_id=",".join(str(m.id) for m in measurements),
            status=_combined_status(measurements),
            total_scenarios=sum(m.total_scenarios for m in measurements),
            collected=collected,
            # 여러 축을 합칠 때는 가장 먼저 시작한 채점의 시각을 쓴다
            scoring_started_at=min(
                (_iso_or_none(m.scoring_started_at) for m in measurements if m.scoring_started_at),
                default=None,
            ),
            verdict_completed=sum(m.verdict_completed for m in measurements),
            overhead=overhead,
            loss=loss,
            speed=speed,
        )

    # ------------------------------------------------------------------
    # 증적 리포트
    # ------------------------------------------------------------------

    async def list_results(self, measurement_id: UUID, *, mismatch_only: bool = False) -> list[ResultItem]:
        """건별 전문가 판정·시스템 판정 대조. Loss만 보여주면 어느 건이 갈렸는지 알 수 없다.

        채점이 끝나기 전에는 내려주지 않는다 -- 전문가가 시스템 판정을 보고 판정하면
        두 값이 독립적이지 않게 된다(설계 8장 규칙 1).
        """
        measurement = await self._get_measurement(measurement_id)
        if measurement.status != "completed":
            raise EvaluationError(
                message=f"채점이 끝난 뒤에만 건별 대조를 볼 수 있습니다 (status={measurement.status})",
                error_code="KOLAS_SCORING_INCOMPLETE",
                details={"measurement_id": str(measurement_id), "status": measurement.status},
            )
        scenarios = await self._load_scenario_rows(measurement.dataset_id)
        items = {item.scenario_id: item for item in await self._load_items(measurement_id)}
        results: list[ResultItem] = []
        for scenario in scenarios:
            item = items.get(scenario.id)
            expert = item.expert_verdict if item else None
            system = item.system_verdict if item else None
            matched = (expert == system) if expert is not None and system is not None else None
            if mismatch_only and matched is not False:
                continue
            assertions = (item.raw_result_json or {}).get("assertions", []) if item else []
            results.append(
                ResultItem(
                    scenario_id=scenario.scenario_id,
                    category=scenario.category,
                    sub_category=scenario.sub_category,
                    query=scenario.query,
                    expected_answer=scenario.expected_answer,
                    agent_response=item.agent_response if item else None,
                    expert_verdict=expert,
                    system_verdict=system,
                    matched=matched,
                    reason=str(assertions[0].get("reason")) if assertions and assertions[0].get("reason") else None,
                )
            )
        return results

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
            scoring_started_at=summary.scoring_started_at,
            overhead=summary.overhead,
            loss=summary.loss,
            speed=summary.speed,
            rows=rows,
        )

    async def build_combined_report(self, measurement_ids: list[UUID]) -> MeasurementReport:
        """축별 측정을 묶어 증적 리포트 한 벌로 만든다.

        지표는 summarize_many()를 그대로 쓰고, 행은 각 측정의 리포트를 이어붙인다.
        합칠 수 있는지의 판단(시험 조건 동일·시나리오 중복 없음)도 거기서 이미 끝난다.
        """
        summary = await self.summarize_many(measurement_ids)
        parts = [await self.build_report(mid) for mid in measurement_ids]

        versions = sorted({part.dataset_version for part in parts})
        starts = sorted(part.started_at for part in parts if part.started_at)
        ends = [part.completed_at for part in parts]

        rows = [row for part in parts for row in part.rows]
        # 고른 순서가 아니라 축 순서로 정렬한다. 심사관이 받는 표의 행 순서가
        # 화면에서 체크박스를 누른 순서에 따라 달라지면 대조가 어려워진다.
        order = {name: index for index, name in enumerate(KOLAS_CATEGORIES)}
        rows.sort(key=lambda row: order.get(row.category, len(order)))

        return MeasurementReport(
            measurement_id=summary.measurement_id,
            dataset_name=", ".join(part.dataset_name for part in parts),
            dataset_version=", ".join(versions),
            status=summary.status,
            total_scenarios=summary.total_scenarios,
            verdict_completed=summary.verdict_completed,
            started_at=starts[0] if starts else None,
            # 하나라도 안 끝났으면 완료 시각이 없다. 끝난 것들 중 마지막을 적으면
            # 아직 도는 측정이 있는데도 끝난 것처럼 보인다.
            completed_at=max(ends) if all(ends) else None,
            conditions=parts[0].conditions if parts else None,
            scoring_started_at=summary.scoring_started_at,
            overhead=summary.overhead,
            loss=summary.loss,
            speed=summary.speed,
            rows=rows,
        )

    # ------------------------------------------------------------------
    # 증적 로그
    # ------------------------------------------------------------------

    def _log_scenario(
        self, measurement_id: UUID, outcome: ScenarioOutcome, *, expert_verdict: str | None = None
    ) -> None:
        """설계 7장의 건별 서버로그 증적. 저장 직후에 남겨 라이브로 볼 수 있게 한다.

        시각은 러너가 준 창 경계를 그대로 쓴다. 여기서 time.time()을 부르면 그 지연만큼
        (ended_at - started_at)과 total_ms가 어긋나고, 500건을 순회하며 쓰면 누적된다.
        """
        self._logger.info(
            "kolas_scenario_measured",
            measurement_id=str(measurement_id),
            scenario_id=outcome.scenario_id,
            category=outcome.category,
            started_at=_iso(outcome.started_at) if outcome.started_at is not None else None,
            ended_at=_iso(outcome.ended_at) if outcome.ended_at is not None else None,
            # 로그는 사람이 읽는다. 값은 DB에 그대로 있고, ms 한 자리면 검산(총합 = llm + framework)에
            # 충분하다. provider_ms는 채점 단계에서 늘 0이라 적지 않는다 (DB agent_ms 열에는 남는다)
            total_ms=round(outcome.total_ms, 1) if outcome.total_ms is not None else None,
            llm_api_ms=round(outcome.llm_api_ms, 1) if outcome.llm_api_ms is not None else None,
            framework_ms=round(outcome.framework_ms, 1) if outcome.framework_ms is not None else None,
            system_verdict=outcome.system_verdict,
            expert_verdict=expert_verdict,
            matched=(expert_verdict == outcome.system_verdict) if expert_verdict is not None else None,
        )

    def _log_evidence(
        self,
        measurement_id: UUID,
        outcomes: list[ScenarioOutcome],
        overhead: RunOverhead,
        *,
        mismatched: int | None = None,
    ) -> None:
        """설계 7장의 실행 단위 서버로그 증적. 건별 줄은 _log_scenario가 저장 직후에 남긴다."""
        measured = [o for o in outcomes if o.started_at is not None and o.ended_at is not None]
        self._logger.info(
            "kolas_run_measured",
            measurement_id=str(measurement_id),
            total_scenarios=len(outcomes),
            started_at=_iso(min(o.started_at for o in measured)) if measured else None,
            ended_at=_iso(max(o.ended_at for o in measured)) if measured else None,
            startup_ms=round(overhead.startup_ms, 1),
            teardown_ms=round(overhead.teardown_ms, 1),
            overhead_llm_api_ms=round(overhead.llm_api_ms, 1),
            mismatched=mismatched,
        )

    # ------------------------------------------------------------------
    # DB 보조
    # ------------------------------------------------------------------

    @staticmethod
    def require_not_running(measurement: KolasMeasurement) -> None:
        """수집·채점이 도는 측정에 또 시작을 걸지 않는다 -- 같은 행을 두 태스크가 쓰게 된다."""
        if measurement.status in ("collecting", "scoring"):
            raise EvaluationError(
                message=f"측정이 진행 중입니다 (status={measurement.status}). 끝난 뒤 다시 시작하세요",
                error_code="KOLAS_MEASUREMENT_BUSY",
                details={"measurement_id": str(measurement.id), "status": measurement.status},
            )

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
        *,
        timing: tuple[UUID, ScenarioOutcome] | None = None,
    ) -> None:
        """판정을 저장한다. timing이 있으면 직전 건의 시간 칸을 같은 커밋에 실어 쓴다."""
        item = await self._item_row(measurement_id, scenario_row_id, outcome.scenario_id)
        item.system_verdict = outcome.system_verdict
        item.raw_result_json = {"assertions": outcome.assertions}
        if timing is not None:
            previous_row_id, previous = timing
            self._apply_timing(await self._item_row(measurement_id, previous_row_id, previous.scenario_id), previous)
        await self._commit("KOLAS_SCORING_SAVE_FAILED")

    async def _save_timing(self, measurement_id: UUID, scenario_row_id: UUID, outcome: ScenarioOutcome) -> None:
        """마지막 건의 시간 칸. 다음 커밋이 없으므로 따로 쓴다 -- 이 시간이 꼬리(teardown)다."""
        self._apply_timing(await self._item_row(measurement_id, scenario_row_id, outcome.scenario_id), outcome)
        await self._commit("KOLAS_SCORING_SAVE_FAILED")

    @staticmethod
    def _apply_timing(item: KolasMeasurementItem, outcome: ScenarioOutcome) -> None:
        # 러너가 계산한 창 경계를 그대로 넣는다. 저장 시점의 시각을 찍으면 그 지연만큼
        # total_ms와 어긋나고, 500건을 순회하며 쓰면 뒤로 갈수록 누적된다
        item.measured_started_at = _to_datetime(outcome.started_at)
        item.measured_ended_at = _to_datetime(outcome.ended_at)
        item.total_ms = outcome.total_ms
        item.llm_api_ms = outcome.llm_api_ms
        item.framework_ms = outcome.framework_ms
        item.agent_ms = outcome.provider_ms

    async def _item_row(self, measurement_id: UUID, scenario_row_id: UUID, scenario_id: str) -> KolasMeasurementItem:
        stmt = select(KolasMeasurementItem).where(
            KolasMeasurementItem.measurement_id == measurement_id,
            KolasMeasurementItem.scenario_id == scenario_row_id,
        )
        item = (await self._session.execute(stmt)).scalars().first()
        if item is None:
            raise EvaluationError(
                message=f"채점 결과를 저장할 행이 없습니다: {scenario_id}",
                error_code="KOLAS_ITEM_NOT_FOUND",
                details={"measurement_id": str(measurement_id), "scenario_id": scenario_id},
            )
        return item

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


def _to_spec(row: KolasScenario) -> ScenarioSpec:
    """ORM 행을 러너 입력으로 옮긴다. 러너는 DB 모델을 모른다 (ADR-002)."""
    return ScenarioSpec(
        scenario_id=row.scenario_id,
        category=row.category,
        query=row.query,
        sub_category=row.sub_category,
        context=row.context,
        expected_answer=row.expected_answer,
        source_document=row.source_document,
        source_locator=row.source_locator,
        assertions=list(row.assertions or []),
    )
