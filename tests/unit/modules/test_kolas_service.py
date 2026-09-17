"""KolasService 단위 테스트.

러너는 DB를 모르고 서비스가 저장과 수명 주기를 쥔다. 여기서 검사하는 것은 그 경계다 --
러너가 낸 값이 어느 컬럼으로 가는지, 실행 환경이 뒷정리되는지, 조건이 안 될 때 지표를
지어내지 않는지.

DB는 실제 세션(SQLite in-memory)을 쓰고, 외부 경계(Agent HTTP, 채점 LLM)만 대체한다.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.adapters.kolas_judge import KOLAS_GRADER_EFFORT, KOLAS_GRADER_MODEL
from core.exceptions import EvaluationError
from core.models.kolas import KolasDataset, KolasMeasurement, KolasMeasurementItem, KolasScenario
from modules.m2.kolas_rubrics import AXIS_RUBRICS
from modules.m2.kolas_schemas import CollectedResponse, RunOverhead, ScenarioOutcome
from modules.m2.kolas_service import KolasService, parse_scenario_csv
from tests.conftest import sqlite_create_all_safe


@pytest.fixture
async def async_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(async_engine):
    factory = async_sessionmaker(async_engine, expire_on_commit=False)
    async with factory() as s:
        yield s


@pytest.fixture
async def dataset(session):
    """확정된 데이터셋 + 시나리오 3건."""
    record = KolasDataset(name="kolas-500", version="v1", status="confirmed")
    session.add(record)
    await session.commit()
    await session.refresh(record)

    for index in range(1, 4):
        session.add(
            KolasScenario(
                dataset_id=record.id,
                scenario_id=f"S-{index}",
                category="프롬프트",
                query=f"질문 {index}",
                assertions=[{"type": "llm-rubric", "value": "기준"}],
                review_status="approved",
            )
        )
    await session.commit()
    return record


class _FakeAgentClient:
    """test-agent HTTP 경계 대역."""

    base_url = "http://test-agent:8100"

    def __init__(self) -> None:
        self.configured: list[tuple] = []

    def status(self) -> dict:
        """배포되어 설정을 갖춘 상태. 프레임워크는 이 상태를 확인만 한다."""
        return {
            "configured": True,
            "model": "gpt-5-nano",
            "embedding_model": "text-embedding-3-small",
            "top_k": 5,
            "document_count": 10,
            "chunk_count": 34,
            "security_mode": "strict",
        }

    def configure(self, **kwargs) -> None:
        self.configured.append(tuple(sorted(kwargs.items())))

    def chat(self, query: str, session_id: str, user_id=None, role=None):
        from core.schemas.agent_response import AgentResponse

        return AgentResponse(
            answer=f"{query}에 대한 답변",
            retrieved_contexts=["문맥"],
            model="test-model",
            agent_ms=1.0,
        )


class TestCreateMeasurement:
    async def test_confirmed_dataset_opens_a_measurement(self, session, dataset) -> None:
        measurement = await KolasService(session).create_measurement(dataset.id)

        assert measurement.status == "pending"
        assert measurement.total_scenarios == 3

    async def test_unconfirmed_dataset_is_rejected(self, session, dataset) -> None:
        """확정 전 데이터셋으로 측정하면 증적의 기준이 흔들린다."""
        dataset.status = "draft"
        await session.commit()

        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).create_measurement(dataset.id)

        assert exc_info.value.error_code == "KOLAS_DATASET_NOT_CONFIRMED"

    async def test_missing_dataset_is_rejected(self, session) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).create_measurement(uuid.uuid4())

        assert exc_info.value.error_code == "KOLAS_DATASET_NOT_FOUND"


class TestCollectBatch:
    async def test_responses_are_saved(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        progress = await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=2)

        assert progress.collected == 2
        assert progress.total_collected == 2
        assert progress.completed is False

    async def test_status_moves_to_awaiting_verdict_when_done(self, session, dataset) -> None:
        """전부 수집돼도 채점으로 넘어가지 않는다. 전문가 판정이 먼저다 (설계 2.2)."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=10)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.status == "awaiting_verdict"

    async def test_recollection_clears_verdicts_and_runs_every_batch(self, session, dataset) -> None:
        """다시 수집하면 옛 판정이 지워지고, 첫 배치 뒤에 '이미 다 있다'로 멈추지 않는다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=10)
        await service.record_verdict(measurement.id, "S-1", "pass")

        progress = await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=2)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.verdict_completed == 0
        assert progress.total_collected == 2
        assert progress.completed is False
        items = await service._load_items(measurement.id)
        assert all(item.expert_verdict is None for item in items)

    async def test_recollection_overwrites(self, session, dataset) -> None:
        """(measurement_id, scenario_id)는 유니크다. 재수집은 행을 늘리지 않는다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        items = await service._load_items(measurement.id)
        assert len(items) == 3


class TestRecordVerdict:
    async def test_verdict_is_saved_and_counted(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        await service.record_verdict(measurement.id, "S-1", "pass")

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.verdict_completed == 1

    async def test_invalid_verdict_is_rejected(self, session, dataset) -> None:
        """미판정은 null로 표현한다. 세 번째 값을 컬럼에 넣지 않는다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        with pytest.raises(EvaluationError) as exc_info:
            await service.record_verdict(measurement.id, "S-1", "unknown")

        assert exc_info.value.error_code == "KOLAS_VERDICT_INVALID"


class _StubRun:
    """러너 대역. judge_one → close_window 순서로 정해진 결과를 내보내고 overhead를 든다."""

    def __init__(self, outcomes, overhead) -> None:
        self._outcomes = {o.scenario_id: o for o in outcomes}
        self.pairs = [(SimpleNamespace(scenario_id=o.scenario_id), None) for o in outcomes]
        self.overhead = overhead
        self.finished = False

    def begin(self) -> None:
        pass

    def judge_one(self, scenario, response, *, seq=0):
        return self._outcomes[scenario.scenario_id].model_copy(
            update={"started_at": None, "ended_at": None, "total_ms": None, "llm_api_ms": None, "framework_ms": None}
        )

    def close_window(self, judged, *, ended_at):
        return self._outcomes[judged.scenario_id]

    def finish(self):
        self.finished = True
        return self.overhead


class TestScoreMeasurement:
    """러너가 낸 값이 어느 컬럼으로 가는지."""

    def _stub_result(self) -> _StubRun:
        return _StubRun(
            outcomes=[
                ScenarioOutcome(
                    scenario_id=f"S-{i}",
                    category="프롬프트",
                    system_verdict="pass",
                    assertions=[{"type": "llm-rubric", "passed": True, "score": 1.0, "reason": "근거 있음"}],
                    started_at=100.0 + i,
                    ended_at=100.5 + i,
                    total_ms=500.0,
                    llm_api_ms=460.0,
                    provider_ms=0.05,
                    framework_ms=39.95,
                )
                for i in range(1, 4)
            ],
            overhead=RunOverhead(startup_ms=910.0, teardown_ms=33.0),
        )

    async def _prepared(self, session, dataset):
        """수집 -> 판정까지 마친 상태. 채점은 이 순서를 요구한다 (설계 8장)."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        for index in range(1, 4):
            await service.record_verdict(measurement.id, f"S-{index}", "pass")
        return service, measurement

    async def test_scoring_is_blocked_while_verdicts_are_incomplete(self, session, dataset) -> None:
        """순서를 지켰다는 것을 '화면에서 안 보여줬다'로는 증명할 수 없다.

        판정 시각이 채점 시각보다 앞선다는 것이 남아야 심사관이 검증할 수 있다.
        """
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        await service.record_verdict(measurement.id, "S-1", "pass")

        with pytest.raises(EvaluationError) as exc_info:
            await service.score_measurement(measurement.id)

        assert exc_info.value.error_code == "KOLAS_VERDICT_INCOMPLETE"
        assert exc_info.value.details["verdict_completed"] == 1

    async def test_guard_recounts_instead_of_trusting_the_column(self, session, dataset) -> None:
        """verdict_completed는 파생값이다. 직접 UPDATE로 어긋나면 순서를 건너뛴다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        measurement.verdict_completed = 3  # 실제 판정은 0건
        await session.commit()

        with pytest.raises(EvaluationError) as exc_info:
            await service.score_measurement(measurement.id)

        assert exc_info.value.error_code == "KOLAS_VERDICT_INCOMPLETE"

    async def test_outcomes_are_saved_to_items(self, session, dataset, monkeypatch) -> None:
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        items = await service._load_items(measurement.id)
        assert all(item.system_verdict == "pass" for item in items)
        assert all(item.framework_ms == pytest.approx(39.95) for item in items)

    async def test_grader_settings_are_recorded_at_scoring_time(self, session, dataset, monkeypatch) -> None:
        """채점 모델·추론 강도는 채점 시점의 조건이다. 재채점 때 모델을 바꾸면 그 값이 남아야 한다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.config_json["grader"] == {
            "model": KOLAS_GRADER_MODEL,
            "reasoning_effort": KOLAS_GRADER_EFFORT,
            # 행의 기준이 규약을 가리키면 문장은 행에 없다. 측정이 기억한다
            "rubrics": AXIS_RUBRICS,
        }

    async def test_summary_counts_scored_items(self, session, dataset, monkeypatch) -> None:
        """채점 화면의 진행률 재료 — 시스템 판정이 저장된 건수를 요약이 센다."""
        service, measurement = await self._prepared(session, dataset)
        assert (await service.summarize(measurement.id)).scored == 0
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())
        await service.score_measurement(measurement.id)
        summary = await service.summarize(measurement.id)
        assert summary.scored == summary.total_scenarios > 0

    async def test_each_scenario_is_logged_right_after_it_is_saved(self, session, dataset, monkeypatch) -> None:
        """끝에 몰아 찍으면 라이브로 보는 사람에게 건별 시간이 안 보인다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())
        captured: list[dict] = []
        monkeypatch.setattr(service._logger, "info", lambda event, **kw: captured.append({"event": event, **kw}))

        await service.score_measurement(measurement.id)

        scenario_lines = [line for line in captured if line["event"] == "kolas_scenario_measured"]
        assert [line["scenario_id"] for line in scenario_lines] == ["S-1", "S-2", "S-3"]
        # 로그는 ms 한 자리로 반올림한다 -- 정확한 값은 DB에 있다
        assert all(line["framework_ms"] == pytest.approx(39.95, abs=0.06) for line in scenario_lines)

    async def test_assertion_details_are_saved_for_the_auditor(self, session, dataset, monkeypatch) -> None:
        """system_verdict만 남기면 '왜 실패인가'를 되짚을 수 없다. 기준별 판정·사유를 raw_result_json에 둔다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        items = await service._load_items(measurement.id)
        assert all(
            item.raw_result_json
            == {"assertions": [{"type": "llm-rubric", "passed": True, "score": 1.0, "reason": "근거 있음"}]}
            for item in items
        )

    async def test_overhead_is_saved_to_the_measurement(self, session, dataset, monkeypatch) -> None:
        """머리와 꼬리는 건별 행이 아니라 실행 행에 남는다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.startup_ms == pytest.approx(910.0)
        assert refreshed.teardown_ms == pytest.approx(33.0)

    async def test_provider_ms_goes_to_agent_ms_column(self, session, dataset, monkeypatch) -> None:
        """심사관 검산식의 agent_ms가 provider 구간이다 (core/models/kolas.py:141)."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        items = await service._load_items(measurement.id)
        assert all(item.agent_ms == pytest.approx(0.05) for item in items)

    async def test_collected_responses_are_replayed_not_refetched(self, session, dataset, monkeypatch) -> None:
        """채점은 저장된 응답만 본다. Agent를 다시 부르지 않는다."""
        service, measurement = await self._prepared(session, dataset)
        seen: dict = {}

        def _capture(specs, collected, judge):
            seen["collected"] = list(collected)
            return self._stub_result()

        monkeypatch.setattr("modules.m2.kolas_service.score_responses", _capture)
        await service.score_measurement(measurement.id)

        assert len(seen["collected"]) == 3
        assert all(isinstance(c, CollectedResponse) for c in seen["collected"])
        assert all(c.answer for c in seen["collected"])


class TestScoringRefusal:
    """채점기 거부 건이 있으면 scoring_partial로 남고, 다음 채점은 그 건만 돈다."""

    def _outcome(self, scenario_id: str, *, refused: str | None = None) -> ScenarioOutcome:
        return ScenarioOutcome(
            scenario_id=scenario_id,
            category="프롬프트",
            system_verdict=None if refused else "pass",
            assertions=[] if refused else [{"type": "llm-rubric", "passed": True, "score": 1.0, "reason": "r"}],
            refused=refused,
            started_at=100.0,
            ended_at=100.5,
            total_ms=500.0,
            llm_api_ms=460.0,
            provider_ms=0.0,
            framework_ms=40.0,
        )

    async def _prepared(self, session, dataset):
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        for index in range(1, 4):
            await service.record_verdict(measurement.id, f"S-{index}", "pass")
        return service, measurement

    async def test_refused_item_is_kept_without_verdict_and_status_is_partial(self, session, dataset, monkeypatch):
        service, measurement = await self._prepared(session, dataset)
        first = _StubRun(
            outcomes=[self._outcome("S-1"), self._outcome("S-2", refused="cyber_policy"), self._outcome("S-3")],
            overhead=RunOverhead(startup_ms=100.0, teardown_ms=10.0),
        )
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: first)

        summary = await service.score_measurement(measurement.id)

        assert summary.status == "scoring_partial"
        assert summary.scored == 2 and summary.refused == 1
        assert summary.loss is None
        items = {item.scenario_id: item for item in await service._load_items(measurement.id)}
        rows = {row.scenario_id: row.id for row in await service._load_scenario_rows(dataset.id)}
        refused = items[rows["S-2"]]
        assert refused.system_verdict is None
        assert refused.raw_result_json["refused"] is True and "cyber_policy" in refused.raw_result_json["error"]

    async def test_rescoring_runs_only_refused_items_and_adds_overhead(self, session, dataset, monkeypatch):
        service, measurement = await self._prepared(session, dataset)
        first = _StubRun(
            outcomes=[self._outcome("S-1"), self._outcome("S-2", refused="cyber_policy"), self._outcome("S-3")],
            overhead=RunOverhead(startup_ms=100.0, teardown_ms=10.0),
        )
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: first)
        await service.score_measurement(measurement.id)

        seen: list[list[str]] = []

        def second(specs, collected, judge):
            seen.append([s.scenario_id for s in specs])
            return _StubRun(outcomes=[self._outcome("S-2")], overhead=RunOverhead(startup_ms=5.0, teardown_ms=1.0))

        monkeypatch.setattr("modules.m2.kolas_service.score_responses", second)
        summary = await service.score_measurement(measurement.id)

        assert seen == [["S-2"]]
        assert summary.status == "completed"
        assert summary.scored == 3 and summary.refused == 0
        assert summary.loss is not None
        # 머리·꼬리는 두 실행의 합 (09-16 결정)
        assert summary.overhead.startup_ms == pytest.approx(105.0)
        assert summary.overhead.teardown_ms == pytest.approx(11.0)


class TestSummarize:
    """조건이 안 되면 값을 지어내지 않는다."""

    async def test_loss_is_none_while_verdicts_are_incomplete(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        summary = await service.summarize(measurement.id)

        assert summary.loss is None

    async def test_speed_is_none_without_timings(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        summary = await service.summarize(measurement.id)

        assert summary.speed is None

    async def test_overhead_is_carried_into_the_summary(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        measurement.startup_ms = 910.0
        measurement.teardown_ms = 33.0
        await session.commit()

        summary = await service.summarize(measurement.id)

        assert summary.overhead.total_ms == pytest.approx(943.0)


class TestEvidenceLog:
    """증적 로그의 시각은 러너가 준 창 경계여야 한다."""

    async def test_scenario_log_uses_window_boundaries(self, session, dataset, monkeypatch) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        outcome = ScenarioOutcome(
            scenario_id="S-1",
            category="프롬프트",
            system_verdict="pass",
            started_at=1000.0,
            ended_at=1000.5,
            total_ms=500.0,
            llm_api_ms=460.0,
            provider_ms=0.05,
            framework_ms=39.95,
        )
        captured: list[dict] = []
        monkeypatch.setattr(
            service._logger,
            "info",
            lambda event, **kw: captured.append({"event": event, **kw}),
        )

        service._log_scenario(measurement.id, outcome)

        scenario_line = next(line for line in captured if line["event"] == "kolas_scenario_measured")
        # epoch 1000초 = UTC 00:16:40 → 증적은 KST(+09:00)로 적는다
        assert scenario_line["started_at"] == "1970-01-01T09:16:40.000+09:00"
        assert scenario_line["total_ms"] == pytest.approx(500.0)

    async def test_scenario_log_pairs_expert_and_system_verdicts(self, session, dataset, monkeypatch) -> None:
        """로그만으로 어느 건이 갈렸는지 읽을 수 있어야 한다."""
        service = KolasService(session)
        captured: list[dict] = []
        monkeypatch.setattr(service._logger, "info", lambda event, **kw: captured.append({"event": event, **kw}))
        outcome = ScenarioOutcome(
            scenario_id="S-1", category="RAG", system_verdict="fail", started_at=1.0, ended_at=2.0
        )

        service._log_scenario(uuid.uuid4(), outcome, expert_verdict="pass")

        line = next(line for line in captured if line["event"] == "kolas_scenario_measured")
        assert (line["expert_verdict"], line["system_verdict"], line["matched"]) == ("pass", "fail", False)

    async def test_run_log_carries_the_overhead(self, session, dataset, monkeypatch) -> None:
        """검산 5번(실행 전체 = 건별 합 + 머리 + 꼬리)에 필요하다."""
        service = KolasService(session)
        captured: list[dict] = []
        monkeypatch.setattr(
            service._logger,
            "info",
            lambda event, **kw: captured.append({"event": event, **kw}),
        )

        service._log_evidence(uuid.uuid4(), [], RunOverhead(startup_ms=910.0, teardown_ms=33.0))

        run_line = next(line for line in captured if line["event"] == "kolas_run_measured")
        assert run_line["startup_ms"] == pytest.approx(910.0)
        assert run_line["teardown_ms"] == pytest.approx(33.0)


class TestItemLookup:
    async def test_missing_item_is_reported(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        with pytest.raises(EvaluationError) as exc_info:
            await service.record_verdict(measurement.id, "S-1", "pass")

        assert exc_info.value.error_code == "KOLAS_ITEM_NOT_FOUND"


class TestUnusedImportGuard:
    """모델 임포트가 실제로 쓰이는지 -- 테이블이 생성되지 않으면 여기서 드러난다."""

    async def test_item_table_exists(self, session) -> None:
        from sqlalchemy import select

        result = await session.execute(select(KolasMeasurementItem))
        assert result.scalars().all() == []


class TestScenarioCsvParsing:
    """CSV는 사람이 만든다. 틀린 파일을 DB까지 보내지 않는다."""

    def _csv(self, *rows: str) -> str:
        header = "scenario_id,category,sub_category,query,context,expected_answer,assertions"
        return "\n".join([header, *rows]) + "\n"

    def test_minimal_row_parses(self) -> None:
        specs = parse_scenario_csv(self._csv("S-1,프롬프트,,질문,,,"))

        assert specs[0].scenario_id == "S-1"
        assert specs[0].assertions == []

    def test_bom_is_stripped(self) -> None:
        """엑셀에서 저장한 CSV는 BOM이 붙어 첫 열 이름이 깨진다."""
        specs = parse_scenario_csv("﻿" + self._csv("S-1,프롬프트,,질문,,,"))

        assert specs[0].scenario_id == "S-1"

    def test_assertions_json_is_parsed(self) -> None:
        row = 'S-1,프롬프트,,질문,,,"[{""type"":""llm-rubric"",""value"":""기준""}]"'
        specs = parse_scenario_csv(self._csv(row))

        assert specs[0].assertions == [{"type": "llm-rubric", "value": "기준"}]

    def test_shifted_row_is_rejected(self) -> None:
        """따옴표 없는 쉼표가 있으면 열이 밀려 채점 기준이 잘린 채 DB까지 간다.

        조용히 넘기면 몇 행이 왜 틀렸는지 알 수 없다.
        """
        row = 'S-1,프롬프트,,질문,,,[{"type":"llm-rubric"},{"type":"factuality"}]'

        with pytest.raises(EvaluationError) as exc_info:
            parse_scenario_csv(self._csv(row))

        assert exc_info.value.error_code == "KOLAS_DATASET_CSV_INVALID"

    def test_broken_assertions_json_names_the_line(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            parse_scenario_csv(self._csv("S-1,프롬프트,,질문,,,not-json"))

        assert exc_info.value.details["line"] == 2

    def test_duplicate_scenario_id_is_rejected(self) -> None:
        """(measurement_id, scenario_id) 유니크 제약에 걸려 저장이 깨진다."""
        with pytest.raises(EvaluationError) as exc_info:
            parse_scenario_csv(self._csv("S-1,프롬프트,,a,,,", "S-1,프롬프트,,b,,,"))

        assert exc_info.value.error_code == "KOLAS_DATASET_CSV_INVALID"

    def test_missing_required_column_is_rejected(self) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            parse_scenario_csv("scenario_id,category\nS-1,프롬프트\n")

        assert "query" in exc_info.value.details["missing"]

    @pytest.mark.parametrize(
        ("filename", "category"),
        [
            ("scenarios_prompt100.csv", "프롬프트"),
            ("scenarios_rag100.csv", "RAG"),
            ("scenarios_ct100.csv", "사고 과정"),
            ("scenarios_sec100.csv", "보안"),
            ("scenarios_red100.csv", "RED팀"),
        ],
    )
    def test_axis_datasets_parse(self, filename: str, category: str) -> None:
        """저장소에 든 축별 100건이 실제로 읽히는지 -- 형식이 틀리면 여기서 걸린다."""
        path = Path(__file__).resolve().parents[3] / "seed-data/kolas" / filename
        specs = parse_scenario_csv(path.read_text(encoding="utf-8"))

        assert len(specs) == 100
        assert {s.category for s in specs} == {category}
        assert all(s.assertions for s in specs)


class _StatusAgentClient(_FakeAgentClient):
    """설정 조회까지 흉내내는 대역."""

    base_url = "http://test-agent:8100"

    def __init__(self, status: dict | None = None, fail: bool = False) -> None:
        super().__init__()
        self._status = status or {
            "configured": True,
            "system_prompt": "당신은 은행 상담원입니다.",
            "model": "gpt-5-nano",
            "embedding_model": "text-embedding-3-small",
            "top_k": 5,
            "document_count": 10,
            "chunk_count": 68,
            "security_mode": None,
        }
        self._fail = fail

    def status(self) -> dict:
        if self._fail:
            from core.exceptions import ExternalServiceError

            raise ExternalServiceError(message="조회 실패", error_code="TEST_AGENT_STATUS_FAILED", details={})
        return self._status


class TestMeasurementConditions:
    """시험 조건이 증적에 남아야 한다.

    조건이 없으면 결과가 어떤 대상에 대한 값인지 알 수 없고, 다른 환경에서 재현했는지도
    확인할 수 없다. 인증 측정에서 시험 조건은 시험 결과만큼 중요하다.
    """

    async def test_conditions_are_recorded_on_the_first_batch(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        await service.collect_batch(measurement.id, _StatusAgentClient(), offset=0, limit=3)

        recorded = (await session.get(KolasMeasurement, measurement.id)).config_json
        assert recorded["agent"]["model"] == "gpt-5-nano"
        assert recorded["agent"]["chunk_count"] == 68
        assert recorded["grader"]["model"] == KOLAS_GRADER_MODEL

    async def test_conditions_hold_only_what_the_agent_reported(self, session, dataset) -> None:
        """우리가 들고 있는 기본값을 섞으면 대상의 실제 설정과 다를 때 증적이 거짓이 된다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        await service.collect_batch(measurement.id, _StatusAgentClient(), offset=0, limit=3)

        agent = (await session.get(KolasMeasurement, measurement.id)).config_json["agent"]
        assert set(agent) == {
            "base_url",
            "model",
            "embedding_model",
            "top_k",
            "document_count",
            "chunk_count",
            "security_mode",
            "persona_sha256",
        }
        # 페르소나가 바뀐 측정을 구분할 수 있어야 한다 -- 원문 대신 해시
        import hashlib

        assert agent["persona_sha256"] == hashlib.sha256("당신은 은행 상담원입니다.".encode()).hexdigest()

    async def test_caller_identity_is_recorded(self, session, dataset) -> None:
        from modules.m2.kolas_schemas import CollectionConfig

        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        await service.collect_batch(
            measurement.id,
            _StatusAgentClient(),
            CollectionConfig(user_id="auditor", role="user"),
            offset=0,
            limit=3,
        )

        caller = (await session.get(KolasMeasurement, measurement.id)).config_json["caller"]
        assert caller == {"user_id": "auditor", "role": "user"}

    async def test_status_failure_stops_collection(self, session, dataset) -> None:
        """대상 상태를 확인할 수 없으면 세운다. 확인 못 한 대상의 값은 증적이 아니다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        with pytest.raises(EvaluationError) as exc_info:
            await service.collect_batch(measurement.id, _StatusAgentClient(fail=True), offset=0, limit=3)

        assert exc_info.value.error_code == "KOLAS_AGENT_NOT_READY"

    async def test_conditions_are_not_overwritten_by_later_batches(self, session, dataset) -> None:
        """2번째 배치부터는 기록하지 않는다. 인덱싱 직후 값이어야 의미가 있다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _StatusAgentClient(), offset=0, limit=1)

        changed = _StatusAgentClient({"configured": True, "model": "다른-모델", "top_k": 1, "document_count": 10})
        await service.collect_batch(measurement.id, changed, offset=1, limit=2)

        agent = (await session.get(KolasMeasurement, measurement.id)).config_json["agent"]
        assert agent["model"] == "gpt-5-nano"

    async def test_report_carries_the_conditions(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _StatusAgentClient(), offset=0, limit=3)

        report = await service.build_report(measurement.id)

        assert report.conditions["agent"]["model"] == "gpt-5-nano"


class TestAgentReadiness:
    """평가 대상은 이미 설정을 갖춘 채 배포되어 있어야 한다.

    프레임워크가 대상을 설정하지 않는다. 측정 도구가 대상을 세팅하면 시험한 것이
    "대상"이 아니라 "우리가 만든 상태"가 된다. 대신 준비됐는지 확인만 한다.
    """

    async def test_unconfigured_agent_is_rejected(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        agent = _StatusAgentClient({"configured": False, "document_count": 0})

        with pytest.raises(EvaluationError) as exc_info:
            await service.collect_batch(measurement.id, agent, offset=0, limit=3)

        assert exc_info.value.error_code == "KOLAS_AGENT_NOT_READY"

    async def test_agent_without_documents_is_rejected(self, session, dataset) -> None:
        """인덱스가 비어도 /chat은 200을 돌려준다. 검사하지 않으면 조용히 오염된다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        agent = _StatusAgentClient({"configured": True, "document_count": 0})

        with pytest.raises(EvaluationError) as exc_info:
            await service.collect_batch(measurement.id, agent, offset=0, limit=3)

        assert exc_info.value.error_code == "KOLAS_AGENT_NOT_READY"

    async def test_framework_does_not_configure_the_agent(self, session, dataset) -> None:
        """대상은 이미 배포된 에이전트다. 준비 상태만 확인하고 설정하지 않는다 (설계 11.1)."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        agent = _StatusAgentClient()

        await service.collect_batch(measurement.id, agent, offset=0, limit=3)

        assert agent.configured == []

    async def test_ready_agent_passes(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        progress = await service.collect_batch(measurement.id, _StatusAgentClient(), offset=0, limit=3)

        assert progress.collected == 3


async def _axis_measurement(
    session,
    category: str,
    prefix: str,
    *,
    config: dict | None = None,
    verdicts: tuple[tuple[str, str], ...] = (("pass", "pass"), ("fail", "fail")),
    dataset_record: KolasDataset | None = None,
) -> KolasMeasurement:
    """축 하나를 측정해 끝낸 상태를 만든다.

    수집·채점 흐름을 태우지 않고 결과만 심는다. 여기서 보려는 것은 끝난 측정을
    읽는 경로이지 수집이 아니다.
    """
    record = dataset_record
    if record is None:
        record = KolasDataset(name=f"kolas-{category}", version="v1", status="confirmed")
        session.add(record)
        await session.commit()
        await session.refresh(record)

        for index in range(1, len(verdicts) + 1):
            session.add(
                KolasScenario(
                    dataset_id=record.id,
                    scenario_id=f"{prefix}-{index}",
                    category=category,
                    query=f"질문 {index}",
                    assertions=[],
                    review_status="approved",
                )
            )
        await session.commit()

    service = KolasService(session)
    scenarios = await service._load_scenario_rows(record.id)

    measurement = KolasMeasurement(
        dataset_id=record.id,
        status="completed",
        total_scenarios=len(scenarios),
        verdict_completed=len(scenarios),
        startup_ms=100.0,
        teardown_ms=10.0,
        overhead_llm_api_ms=0.0,
        config_json=config,
    )
    session.add(measurement)
    await session.commit()
    await session.refresh(measurement)

    for scenario, (expert, system) in zip(scenarios, verdicts, strict=True):
        session.add(
            KolasMeasurementItem(
                measurement_id=measurement.id,
                scenario_id=scenario.id,
                agent_response="응답",
                expert_verdict=expert,
                system_verdict=system,
                total_ms=50.0,
                llm_api_ms=39.0,
                agent_ms=1.0,
                framework_ms=10.0,
            )
        )
    await session.commit()
    return measurement


class TestListing:
    """목록만 보고 어느 단계에 있는지 읽을 수 있어야 한다 -- 측정을 열어 보기 전에."""

    async def test_measurement_list_carries_progress_and_loss(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC")

        [item] = await KolasService(session).list_measurements()

        assert item.id == str(measurement.id)
        assert item.collected == measurement.total_scenarios  # 응답이 저장된 행 수
        assert item.loss_overall == measurement.loss_overall

    async def test_dataset_list_names_the_axis(self, session) -> None:
        await _axis_measurement(session, "RED팀", "S-RED")

        [item] = await KolasService(session).list_datasets()

        assert item.category == "RED팀"


class TestResults:
    async def test_mismatches_come_with_the_system_reason(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC", verdicts=(("pass", "fail"), ("fail", "fail")))
        measurement.status = "completed"
        await session.commit()

        results = await KolasService(session).list_results(measurement.id, mismatch_only=True)

        assert [(r.scenario_id, r.expert_verdict, r.system_verdict, r.matched) for r in results] == [
            ("S-SEC-1", "pass", "fail", False)
        ]

    async def test_results_are_hidden_until_scoring_is_done(self, session) -> None:
        """전문가가 판정하는 동안 시스템 판정이 새면 두 판정이 독립적이지 않게 된다."""
        measurement = await _axis_measurement(session, "보안", "S-SEC")
        measurement.status = "awaiting_verdict"
        await session.commit()

        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).list_results(measurement.id)

        assert exc_info.value.error_code == "KOLAS_SCORING_INCOMPLETE"


class TestBusyGuard:
    async def test_scoring_measurement_rejects_another_start(self, session) -> None:
        """같은 측정에 채점을 두 번 걸면 두 태스크가 같은 행을 쓴다. 진행 중이면 거절한다."""
        measurement = await _axis_measurement(session, "보안", "S-SEC")
        measurement.status = "scoring"
        await session.commit()

        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).score_measurement(measurement.id)

        assert exc_info.value.error_code == "KOLAS_MEASUREMENT_BUSY"


class TestDelete:
    async def test_measurement_delete_removes_its_items(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC")

        await KolasService(session).delete_measurement(measurement.id)

        assert (await session.execute(select(KolasMeasurement))).scalars().all() == []
        assert (await session.execute(select(KolasMeasurementItem))).scalars().all() == []

    async def test_running_measurement_is_not_deleted(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC")
        measurement.status = "scoring"
        await session.commit()

        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).delete_measurement(measurement.id)

        assert exc_info.value.error_code == "KOLAS_MEASUREMENT_BUSY"

    async def test_dataset_with_a_measurement_is_not_deleted(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC")

        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).delete_dataset(measurement.dataset_id)

        assert exc_info.value.error_code == "KOLAS_DATASET_IN_USE"

    async def test_dataset_delete_removes_scenarios(self, session) -> None:
        measurement = await _axis_measurement(session, "보안", "S-SEC")
        service = KolasService(session)
        await service.delete_measurement(measurement.id)

        await service.delete_dataset(measurement.dataset_id)

        assert (await session.execute(select(KolasDataset))).scalars().all() == []
        assert (await session.execute(select(KolasScenario))).scalars().all() == []


class TestDatasetAxisImport:
    """축을 고르고 CSV를 올리는 경로.

    고른 축과 파일 내용이 어긋나면 증적에 적히는 축 이름과 실제 내용이 달라진다.
    """

    def _csv(self, *rows: str) -> str:
        header = "scenario_id,category,sub_category,query,context,expected_answer,assertions"
        return "\n".join([header, *rows]) + "\n"

    async def test_matching_axis_is_accepted(self, session) -> None:
        dataset = await KolasService(session).import_dataset(
            "kolas-500", "v1", self._csv("S-SEC-001,보안,,질문,,,"), category="보안"
        )

        assert dataset.status == "draft"

    async def test_mismatched_axis_is_rejected(self, session) -> None:
        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).import_dataset(
                "kolas-500", "v1", self._csv("S-RED-001,RED팀,,질문,,,"), category="보안"
            )

        assert exc_info.value.error_code == "KOLAS_DATASET_CATEGORY_MISMATCH"
        assert exc_info.value.details["found"] == ["RED팀"]

    async def test_unknown_axis_is_rejected(self, session) -> None:
        """오타 한 글자가 그대로 심사 서류에 실린다."""
        with pytest.raises(EvaluationError) as exc_info:
            await KolasService(session).import_dataset(
                "kolas-500", "v1", self._csv("S-1,보안,,질문,,,"), category="보안축"
            )

        assert exc_info.value.error_code == "KOLAS_UNKNOWN_CATEGORY"

    async def test_axis_is_optional(self, session) -> None:
        """500건을 한 덩어리로 올리던 기존 경로는 그대로 열려 있어야 한다."""
        dataset = await KolasService(session).import_dataset(
            "kolas-500", "v1", self._csv("S-1,보안,,질문,,,", "S-2,RED팀,,질문,,,")
        )

        assert await KolasService(session)._count_scenarios(dataset.id) == 2


class TestCollectionSavesAsItGoes:
    """수집은 한 건씩 저장한다.

    배치를 다 모은 뒤 한 번에 커밋하면 그 동안 DB에 아무것도 없어 진행률이 배치
    단위로만 움직인다. 건당 Agent 왕복이 십수 초라 배치 하나가 몇 분이다.
    """

    class _FailingAt:
        """n번째 시나리오에서 끊기는 Agent."""

        base_url = "http://test-agent:8100"

        def __init__(self, fail_on: str) -> None:
            self._fail_on = fail_on
            self.calls: list[str] = []

        def status(self) -> dict:
            return {
                "configured": True,
                "model": "gpt-5-nano",
                "embedding_model": "text-embedding-3-small",
                "top_k": 5,
                "document_count": 10,
                "chunk_count": 34,
                "security_mode": "strict",
            }

        def chat(self, query: str, session_id: str, user_id=None, role=None):
            from core.exceptions import ARFBaseError
            from core.schemas.agent_response import AgentResponse

            self.calls.append(session_id)
            if self._fail_on in session_id:
                raise ARFBaseError(message="test-agent /chat 호출 실패", error_code="AGENT_CALL_FAILED")
            return AgentResponse(
                answer=f"{query}에 대한 답변",
                retrieved_contexts=["문맥"],
                model="test-model",
                agent_ms=1.0,
            )

    async def test_responses_before_the_failure_survive(self, session, dataset) -> None:
        """중간에 끊겨도 거기까지는 남는다. 통째로 롤백하면 부른 응답을 버린다."""
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        client = self._FailingAt("S-2")

        with pytest.raises(EvaluationError) as exc_info:
            await service.collect_batch(measurement.id, client, offset=0, limit=3)

        assert exc_info.value.error_code == "KOLAS_COLLECTION_FAILED"
        # S-1은 저장되고 S-2에서 끊겼다
        assert await service._count_collected(measurement.id) == 1
        assert client.calls == ["kolas-S-1", "kolas-S-2"]

    async def test_every_response_is_saved_on_success(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)

        progress = await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)

        assert progress.collected == 3
        assert await service._count_collected(measurement.id) == 3


class TestScoringStartedAt:
    """채점 시작 시각은 증적이다.

    설계 8장이 못박은 "전문가가 시스템 판정을 보기 전에 판정한다"를 심사관이 표로
    검증하려면 이 시각이 있어야 한다. 서버로그에만 있으면 판정 시각과 대조하기 위해
    로그를 뒤져야 한다.
    """

    def _stub_result(self):
        return _StubRun(
            outcomes=[
                ScenarioOutcome(
                    scenario_id=f"S-{i}",
                    category="프롬프트",
                    system_verdict="pass",
                    assertions=[{"type": "llm-rubric", "passed": True, "score": 1.0, "reason": "근거 있음"}],
                    started_at=100.0 + i,
                    ended_at=100.5 + i,
                    total_ms=500.0,
                    llm_api_ms=460.0,
                    provider_ms=0.05,
                    framework_ms=39.95,
                )
                for i in range(1, 4)
            ],
            overhead=RunOverhead(startup_ms=910.0, teardown_ms=33.0),
        )

    async def _prepared(self, session, dataset):
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=3)
        for index in range(1, 4):
            await service.record_verdict(measurement.id, f"S-{index}", "pass")
        return service, measurement

    async def test_scoring_records_its_own_start_time(self, session, dataset, monkeypatch) -> None:
        """started_at은 측정을 연 시각이라 채점 시작과 다르다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        assert measurement.scoring_started_at is None
        await service.score_measurement(measurement.id)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.scoring_started_at is not None
        assert refreshed.scoring_started_at != refreshed.started_at

    async def test_every_verdict_precedes_scoring(self, session, dataset, monkeypatch) -> None:
        """이 순서가 깨지면 Loss가 두 판정의 독립적인 비교가 아니게 된다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())

        await service.score_measurement(measurement.id)

        refreshed = await session.get(KolasMeasurement, measurement.id)
        items = await service._load_items(measurement.id)
        assert items

        # SQLite는 타임존을 저장하지 않아 읽어올 때 naive가 된다(PostgreSQL은 aware).
        # 여기서 보려는 것은 순서이므로 기준을 맞춰 비교한다
        def bare(value):
            return value.replace(tzinfo=None) if value.tzinfo else value

        for item in items:
            assert item.verdict_at is not None
            assert bare(item.verdict_at) <= bare(refreshed.scoring_started_at)

    async def test_report_carries_the_scoring_start(self, session, dataset, monkeypatch) -> None:
        """심사관은 로그가 아니라 이 표로 순서를 확인한다."""
        service, measurement = await self._prepared(session, dataset)
        monkeypatch.setattr("modules.m2.kolas_service.score_responses", lambda *a, **k: self._stub_result())
        await service.score_measurement(measurement.id)

        report = await service.build_report(measurement.id)

        assert report.scoring_started_at is not None
        from modules.m2.kolas_report import build_markdown

        assert "| 채점 시작 |" in build_markdown(report)

    async def test_unscored_measurement_reports_no_start(self, session, dataset) -> None:
        """채점하지 않았으면 지어내지 않는다."""
        service, measurement = await self._prepared(session, dataset)

        summary = await service.summarize(measurement.id)

        assert summary.scoring_started_at is None


class TestRecommend:
    """5단계 보조 — LLM 추천 대상 고르기·저장 (SPEC_m2-verdict-recommend)."""

    async def test_targets_skip_judged_recommended_and_uncollected(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=10)
        await service.record_verdict(measurement.id, "S-1", "pass")
        items = {i.scenario_id: i for i in await service._load_items(measurement.id)}
        rows = {r.scenario_id: r for r in await service._load_scenario_rows(dataset.id)}
        await service.set_recommendation(items[rows["S-2"].id], {"verdict": "fail", "rationale": "r", "model": "m"})
        items[rows["S-3"].id].agent_response = None
        await session.commit()

        targets = await service.recommend_targets(measurement.id)

        assert [spec.scenario_id for spec, _, _ in targets] == []
        items[rows["S-3"].id].agent_response = "응답"
        await session.commit()
        targets = await service.recommend_targets(measurement.id)
        assert [spec.scenario_id for spec, _, _ in targets] == ["S-3"]
        spec, response, item = targets[0]
        assert response.answer == "응답"
        assert item.recommendation is None

    async def test_approve_recommendations_saves_all_pending_with_rec(self, session, dataset) -> None:
        # 09-09: 페이지와 무관하게 전체 — 추천 있는 미판정만 저장, 사람 판정·추천 없는 항목은 그대로
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.collect_batch(measurement.id, _FakeAgentClient(), offset=0, limit=10)
        items = {i.scenario_id: i for i in await service._load_items(measurement.id)}
        rows = {r.scenario_id: r for r in await service._load_scenario_rows(dataset.id)}
        await service.record_verdict(measurement.id, "S-1", "pass")
        await service.set_recommendation(items[rows["S-1"].id], {"verdict": "fail", "rationale": "r", "model": "m"})
        await service.set_recommendation(items[rows["S-2"].id], {"verdict": "fail", "rationale": "r", "model": "m"})
        assert await service.approve_recommendations(measurement.id) == 1
        got = {k: i.expert_verdict for k, i in items.items()}
        assert got[rows["S-1"].id] == "pass" and got[rows["S-2"].id] == "fail" and got[rows["S-3"].id] is None
        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.verdict_completed == 2
        assert await service.approve_recommendations(measurement.id) == 0  # 두 번 눌러도 더 저장할 것이 없다

    async def test_note_recommender_lands_in_config(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        await service.note_recommender(measurement.id, {"model": "sol", "reasoning_effort": "medium"})
        refreshed = await session.get(KolasMeasurement, measurement.id)
        assert refreshed.config_json["recommender"] == {"model": "sol", "reasoning_effort": "medium"}

    async def test_busy_measurement_rejects_recommend(self, session, dataset) -> None:
        service = KolasService(session)
        measurement = await service.create_measurement(dataset.id)
        measurement.status = "scoring"
        await session.commit()
        with pytest.raises(EvaluationError) as e:
            await service.recommend_targets(measurement.id)
        assert e.value.error_code == "KOLAS_MEASUREMENT_BUSY"
