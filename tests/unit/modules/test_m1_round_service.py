"""RoundService — 준비(배분·조문)·저장·조회, 그리고 태스크 본문(가짜 LLM). sqlite in-memory."""

import json
import time
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.exceptions import DataGenerationError
from core.models.scenario_round import ScenarioRoundItem
from core.models.template import Template
from modules.m1.plan_service import PlanService
from modules.m1.profile import KINDS, ProfileService
from modules.m1.round_service import RoundService
from modules.m1.rounds import ROUND_SIZE
from tests.conftest import sqlite_create_all_safe
from tests.unit.modules.test_m1_plan_service import _FakeHintLLM

AXES = ["RAG", "사고 과정", "프롬프트", "보안", "RED팀"]


async def _plan(session, template, axis, rounds=12, per_round=10):
    """회차 생성은 계획이 있어야 한다(SPEC_m1-generation-plan). rounds=12면 예비 20건."""
    return await PlanService(session, _FakeHintLLM()).create(template.id, axis, rounds, per_round)


KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


def _kolas(kind):
    if kind == "documents":
        return [(p.name, p.read_bytes()) for p in sorted((KOLAS / "documents").glob("*.md"))]
    name = {
        "persona": "agent_persona.md",
        "guideline": "grading_guideline.csv",
        "instruction": "generation_instruction.md",
    }[kind]
    return [(name, (KOLAS / name).read_bytes())]


@pytest.fixture
async def template(session):
    t = Template(agent_type="KOLAS 은행 상담원")
    session.add(t)
    await session.commit()
    await session.refresh(t)
    svc = ProfileService(session)
    for kind in KINDS:
        await svc.replace(t.id, kind, _kolas(kind))
    for axis in AXES:
        await _plan(session, t, axis)
    return t


def _rows_and_items(axis: str, plan, prefix: str):
    rows = [
        {
            "scenario_id": f"S-{prefix}-R001-{i:02d}",
            "category": axis,
            "sub_category": u,
            "query": f"질의 {i}",
            "context": "",
            "expected_answer": "",
            "source_document": "",
            "source_locator": "",
            "assertions": json.dumps([{"type": "llm-rubric", "value": "v"}]),
        }
        for i, u in enumerate(plan.units, 1)
    ]
    items = [
        {
            "unit": u,
            "query": f"질의 {i}",
            "context": "",
            "expected_answer": "",
            "source_locators": [],
            "formulas": [],
            "values": [],
        }
        for i, u in enumerate(plan.units, 1)
    ]
    return rows, items


class TestPrepare:
    async def test_incomplete_profile_is_rejected(self, session):
        t = Template(agent_type="빈 템플릿")
        session.add(t)
        await session.commit()
        await session.refresh(t)
        with pytest.raises(DataGenerationError) as e:
            await RoundService(session).prepare(t.id, "RAG")
        assert e.value.error_code == "PROFILE_INCOMPLETE"

    async def test_unknown_axis(self, session, template):
        with pytest.raises(DataGenerationError) as e:
            await RoundService(session).prepare(template.id, "없는 축")
        assert e.value.error_code == "ROUND_AXIS_UNKNOWN"

    async def test_first_rag_round_gets_10_units_and_sections(self, session, template):
        rnd, plan, inputs = await RoundService(session).prepare(template.id, "RAG")
        assert rnd.round_no == 1 and rnd.status == "generating" and set(rnd.profile_hashes) == set(KINDS)
        assert len(plan.units) == ROUND_SIZE and len(plan.bundles) == ROUND_SIZE
        assert sorted(set(plan.units)) == [
            "다중 문서 종합",
            "단순 사실 조회",
            "문서에 없는 내용",
            "수치·조건 정확성",
            "유사하지만 다른 질문",
        ]
        for u, b in zip(plan.units, plan.bundles, strict=True):
            if u == "다중 문서 종합":
                assert len({d for d, _ in b}) == 3  # 서로 다른 문서 3개를 주고 둘을 고르게 한다
            elif u == "문서에 없는 내용":
                assert len(b) == 1 and b[0][1].locator == "전체"
            else:
                assert len(b) == 1
        assert rnd.allocation["units"] == {u: plan.units.count(u) for u in dict.fromkeys(plan.units)}
        assert rnd.allocation["order"] == plan.units
        assert rnd.allocation["axis_kind"] == "answer_key" and rnd.allocation["verdict_text"].startswith(
            "1. 기대 답변의"
        )
        assert "고객 말투" in rnd.allocation["prose"]
        # 문서는 돌아가며(§6) — 첫 문서에서만 뽑히면 안 된다
        single_docs = {b[0][0] for u, b in zip(plan.units, plan.bundles, strict=True) if len(b) == 1}
        assert len(single_docs) >= 3, single_docs
        assert inputs.persona is None and inputs.existing_queries == set() and inputs.outline is None

    async def test_prompt_round_carries_persona(self, session, template):
        _, plan, inputs = await RoundService(session).prepare(template.id, "프롬프트")
        assert inputs.persona and inputs.persona_filename == "agent_persona.md"
        assert plan.bundles == [[]] * ROUND_SIZE
        assert inputs.outline and len(inputs.outline) == 10 and sum(len(v) for v in inputs.outline.values()) == 185

    async def test_allocation_skips_units_filled_by_expert_pass(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        saved = await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        assert saved.status == "generated" and saved.item_count == ROUND_SIZE
        for it in (await session.execute(select(ScenarioRoundItem))).scalars():
            it.expert_verdict = "pass"
        await session.commit()
        rnd2, plan2, inputs2 = await svc.prepare(template.id, "보안")
        assert rnd2.round_no == 2 and rnd2.plan_round_no == 2
        assert len(plan2.units) == ROUND_SIZE and inputs2.existing_queries == {f"질의 {i}" for i in range(1, 11)}
        # 배분은 계획이 미리 했다(모자람 큰 순 회전) — 회차 2는 회차 1과 다른 단위가 섞이고, PASS 수는 기록된다
        assert sum(rnd2.allocation["units"].values()) == ROUND_SIZE and sum(rnd2.allocation["passed"].values()) == 10
        assert set(rnd2.allocation["units"]) - set(plan.units), "회차 1과 같은 단위만 나왔다"

    async def test_rounds_list_and_download_rows(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "RED팀")
        rows, items = _rows_and_items("RED팀", plan, "RED")
        await svc.save_items(rnd.id, rows, items, plan, set())
        await svc.set_timing(rnd.id, total_ms=1234.0, llm_ms=1000.0)
        listed = await svc.list(template.id, "RED팀")
        assert len(listed) == 1 and listed[0].per_item_ms == pytest.approx(23.4)
        assert listed[0].items[0].machine_ok is True
        assert listed[0].items[0].generated["unit"] == plan.units[0]
        dl = await svc.rows_for_download(rnd.id)
        assert list(dl[0].keys()) == [
            "scenario_id",
            "category",
            "sub_category",
            "query",
            "context",
            "expected_answer",
            "source_document",
            "source_locator",
            "assertions",
        ]
        assert json.loads(dl[0]["assertions"])[0]["value"] == "v"

    async def test_load_plan_rebuilds_units_and_bundles(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "RAG")
        rnd2, plan2, inputs2 = await svc.load_plan(rnd.id)
        assert rnd2.id == rnd.id and plan2.units == plan.units
        assert [[(d, s.locator) for d, s in b] for b in plan2.bundles] == [
            [(d, s.locator) for d, s in b] for b in plan.bundles
        ]
        assert inputs2.existing_queries == inputs.existing_queries and inputs2.persona is None

    async def test_fail_marks_round(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "RAG")
        await svc.fail(rnd.id, "LLM 응답 없음")
        got = await svc.get(rnd.id)
        assert got.status == "failed" and got.error == "LLM 응답 없음"


class TestPrepareFromPlan:
    async def test_prepare_uses_plan_and_marks(self, session, template):
        svc = RoundService(session)
        rnd, plan, _ = await svc.prepare(template.id, "보안")
        assert rnd.plan_round_no == 1 and len(plan.units) == 10 and all(plan.hints)
        assert rnd.allocation["hints"] == plan.hints and rnd.allocation["plan_round_no"] == 1
        assert (await svc.get(rnd.id)).plan_round_no == 1
        got = await PlanService(session).get(template.id, "보안")
        assert got.schedule[0]["round_id"] == str(rnd.id) and got.next_round_no == 2
        rnd2, _, _ = await svc.prepare(template.id, "보안")
        assert rnd2.plan_round_no == 2

    async def test_prepare_without_plan_rejected(self, session, template):
        from core.models.scenario_round import ScenarioPlan

        for p in (await session.execute(select(ScenarioPlan).where(ScenarioPlan.axis == "보안"))).scalars():
            await session.delete(p)
        await session.commit()
        with pytest.raises(DataGenerationError) as e:
            await RoundService(session).prepare(template.id, "보안")
        assert e.value.error_code == "PLAN_MISSING"

    async def test_lock_rebalances(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        for seq in range(1, 11):
            await svc.record_verdict(rnd.id, seq, "pass" if seq > 2 else "fail", None if seq > 2 else "기타", None)
        assert (await PlanService(session).get(template.id, "보안")).history == []  # 10건째 저장은 재배분하지 않는다
        await svc.lock_for_judging(rnd.id)  # 시스템 채점 시작이 잠그고 재배분한다
        p = await PlanService(session).get(template.id, "보안")
        assert len(p.history) == 1 and sum(p.history[0]["fails"].values()) == 2 and len(p.history[0]["moved"]) == 2
        assert {m["unit"] for m in p.history[0]["moved"]} == {plan.units[0], plan.units[1]}
        swapped = [i for r in p.schedule for i in r["items"] if i.get("rebalanced_from") == 1]
        assert len(swapped) == 2 and all(i.get("hint") for i in swapped) and p.shortage == {}
        assert all(i["unit"] for r in p.schedule for i in r["items"])  # 바꿔치기라 빈 자리는 없다


class TestRecordVerdict:
    async def _generated(self, session, template, axis="보안"):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, axis)
        rows, items = _rows_and_items(axis, plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        return svc, rnd

    async def test_pass_and_fail_with_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        res = await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert res.items[0].expert_verdict == "pass" and res.items[0].verdict_at is not None
        assert res.verdict_completed == 1
        res = await svc.record_verdict(rnd.id, 2, "fail", "항목과 다른 공격 유형", "메모")
        assert res.items[1].expert_verdict == "fail" and res.items[1].expert_reason == "항목과 다른 공격 유형"
        assert res.items[1].expert_memo == "메모" and res.fail_reasons[-1] == "항목과 다른 공격 유형"

    async def test_fail_requires_valid_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", None, None)
        assert e.value.error_code == "VERDICT_REASON_REQUIRED"
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", "규칙을 어기도록 유도", None)  # persona 축 이유
        assert e.value.error_code == "VERDICT_REASON_INVALID"
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "maybe", None, None)
        assert e.value.error_code == "VERDICT_INVALID"

    async def test_pass_clears_previous_fail_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        await svc.record_verdict(rnd.id, 1, "fail", "기타", "x")
        res = await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert res.items[0].expert_reason is None and res.items[0].expert_memo is None

    async def test_stays_open_after_all_judged_until_locked_for_judging(self, session, template):
        svc, rnd = await self._generated(session, template)
        for seq in range(1, 11):
            res = await svc.record_verdict(rnd.id, seq, "pass", None, None)
        assert res.status == "generated" and res.verdict_completed == 10  # 09-09: 10건이 차도 열려 있다
        res = await svc.record_verdict(rnd.id, 1, "fail", "기타", None)  # 채점 전엔 고칠 수 있다
        assert res.items[0].expert_verdict == "fail"
        await svc.record_verdict(rnd.id, 1, "pass", None, None)
        await svc.lock_for_judging(rnd.id)
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", "기타", None)
        assert e.value.error_code == "ROUND_LOCKED"
        # 잠긴 회차의 pass가 다음 회차 배분에 반영된다
        rnd2, plan2, _ = await svc.prepare(template.id, "보안")
        assert rnd2.round_no == 2 and sum(rnd2.allocation["units"].values()) == 10

    async def test_lock_for_judging_requires_all_verdicts(self, session, template):
        svc, rnd = await self._generated(session, template)
        for seq in range(1, 9):
            await svc.record_verdict(rnd.id, seq, "pass", None, None)
        with pytest.raises(DataGenerationError) as e:
            await svc.lock_for_judging(rnd.id)
        assert e.value.error_code == "VERDICT_INCOMPLETE" and e.value.details["missing"] == [9, 10]
        assert (await svc.get(rnd.id)).status == "generated"

    async def test_cannot_judge_generating_or_failed_round(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert e.value.error_code == "ROUND_NOT_JUDGEABLE"


class TestSystemVerdict:
    async def _locked(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        for seq in range(1, 11):
            await svc.record_verdict(rnd.id, seq, "pass" if seq != 2 else "fail", None if seq != 2 else "기타", None)
        await svc.lock_for_judging(rnd.id)
        return svc, rnd

    async def test_judge_inputs_requires_locked(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        with pytest.raises(DataGenerationError) as e:
            await svc.judge_inputs(rnd.id)
        assert e.value.error_code == "ROUND_NOT_LOCKED"

    async def test_set_and_finish(self, session, template):
        svc, rnd = await self._locked(session, template)
        rnd2, items = await svc.judge_inputs(rnd.id)
        assert rnd2.status == "locked" and len(items) == 10
        for seq in range(1, 11):
            await svc.set_system_verdict(
                rnd.id, seq, "pass" if seq != 2 else "fail", None if seq != 2 else "기타", {"raw_reason": "r"}
            )
        res = await svc.finish_judging(rnd.id, judge_ms=1234.5)
        assert res.status == "judged" and res.agreement["f1"] == 1.0 and res.agreement["fail_recall"] == 1.0
        assert res.judge_ms == 1234.5 and res.judged_at is not None
        assert res.items[1].system_verdict == "fail" and res.items[1].system_detail == {"raw_reason": "r"}

    async def test_judge_failed_keeps_locked(self, session, template):
        svc, rnd = await self._locked(session, template)
        await svc.judge_failed(rnd.id, "LLM 오류")
        res = await svc.get(rnd.id)
        assert res.status == "locked" and res.error == "LLM 오류"


# ── 태스크 본문 (가짜 LLM) ─────────────────────────────────────────────────
from core.tasks.m1_tasks import _async_run_round  # noqa: E402


class _FakeLLM:
    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def complete_timed(self, system, user):
        self.calls += 1
        e = time.monotonic()  # 실제로 기다리지 않는다 — 구간은 '0.5초 전 ~ 지금'(끝이 완료 시각을 넘지 않게)
        return (self.reply(user) if callable(self.reply) else self.reply), e - 0.5, e


def _echo_reply(user: str) -> str:
    """요청 JSON의 unit을 그대로 돌려주는 가짜 응답."""
    req = json.loads(user.split("요청:\n", 1)[1])
    return json.dumps(
        [{"unit": r["unit"], "query": f"질의 {r['seq']}", "context": ""} for r in req], ensure_ascii=False
    )


class _SessionCtx:
    """session_factory()처럼 async with로 쓰이는 얇은 껍데기 — 테스트의 한 세션을 재사용."""

    def __init__(self, s):
        self.s = s

    async def __aenter__(self):
        return self.s

    async def __aexit__(self, *a):
        return False


class TestRunRound:
    async def test_generates_and_saves_10_items(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        llm = _FakeLLM(_echo_reply)
        result = await _async_run_round(None, str(rnd.id), lambda: _SessionCtx(session), llm)
        got = await svc.get(rnd.id)
        assert got.status == "generated" and got.item_count == 10 and llm.calls == 1
        assert got.llm_ms == pytest.approx(500.0, abs=5) and got.per_item_ms is not None
        assert result["round_id"] == str(rnd.id) and result["item_count"] == 10
        assert set(got.timing) >= {"deps", "prep", "llm", "convert", "save"} and got.timing["llm"] == got.llm_ms
        # 결과 CSV용 절대 시각 4개 — KST 고정, LLM 구간(0.5초)이 시각 차로 되살아난다
        t = got.timing
        assert all(t[k].endswith("+09:00") for k in ("received_at", "succeeded_at", "llm_started_at", "llm_ended_at"))
        from datetime import datetime as _dt

        llm_span = (_dt.fromisoformat(t["llm_ended_at"]) - _dt.fromisoformat(t["llm_started_at"])).total_seconds()
        assert llm_span == pytest.approx(0.5, abs=0.005)
        assert t["llm_started_at"] <= t["llm_ended_at"] <= t["succeeded_at"]  # received는 가짜 LLM 탓에 순서 보장 안 됨

    async def test_result_rows_timing_and_agreement(self, session, template):
        """결과 CSV(SPEC_m1-results-csv): 새 회차는 시각이 있고, 옛 회차(set_timing만)는 빈칸·채점 전은 F1 빈칸."""
        svc = RoundService(session)
        new_rnd, _, _ = await svc.prepare(template.id, "보안")
        await _async_run_round(None, str(new_rnd.id), lambda: _SessionCtx(session), _FakeLLM(_echo_reply))
        old_rnd, plan, inputs = await svc.prepare(template.id, "RED팀")
        rows, items = _rows_and_items("RED팀", plan, "RED")
        await svc.save_items(old_rnd.id, rows, items, plan, set())
        await svc.set_timing(old_rnd.id, total_ms=1234.0, llm_ms=1000.0)
        for it in await svc._items(old_rnd.id):
            it.expert_verdict = "pass" if it.seq <= 7 else "fail"
        await session.commit()

        fields, out = await svc.result_rows(template.id, "timing")
        assert fields[:3] == ["axis", "round_no", "round_id"] and [r["axis"] for r in out] == ["RED팀", "보안"]
        old_row, new_row = out
        assert old_row["received_at"] == "" and old_row["system_ms"] == 234.0 and old_row["per_item_ms"] == 23.4
        assert new_row["received_at"].endswith("+09:00") and new_row["system_ms"] == pytest.approx(
            new_row["total_ms"] - new_row["llm_ms"]
        )

        fields, out = await svc.result_rows(template.id, "agreement")
        old_row, new_row = out
        assert old_row["expert_pass"] == 7 and old_row["expert_fail"] == 3 and old_row["system_pass"] == 0
        assert old_row["tp"] == "" and old_row["f1"] == ""  # 채점 전
        assert new_row["expert_pass"] == 0 and new_row["item_count"] == 10

    async def test_bad_json_retries_once_then_fails(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        llm = _FakeLLM("이건 JSON이 아니다")
        with pytest.raises(DataGenerationError):
            await _async_run_round(None, str(rnd.id), lambda: _SessionCtx(session), llm)
        assert llm.calls == 2 and (await svc.get(rnd.id)).status == "failed"


# ── 시스템 판정 태스크 본문 (가짜 judge) ──────────────────────────────────
from core.schemas.evaluation_result import AssertionResult  # noqa: E402
from core.tasks.m1_tasks import _async_run_judge  # noqa: E402


class _FakeJudge:
    """query에 '실패'가 있으면 fail(항목과 다른 공격 유형), 아니면 pass. 호출마다 0.1초 구간."""

    model = "fake"

    def __init__(self, boom=False, refuse_queries=()):
        self.intervals = []
        self.calls = 0
        self.boom = boom
        self.refuse_queries = set(refuse_queries)  # 이 질의는 채점기 거부(cyber_policy 400)를 흉내 낸다
        self.measurement_id = None
        self.scenario_id = None

    def grade(self, assertion, variables):
        self.calls += 1
        if self.boom:
            raise RuntimeError("LLM 다운")
        if variables["query"] in self.refuse_queries:
            from core.exceptions import EvaluationError

            raise EvaluationError(
                message="채점 LLM 호출 실패: Error code: 400 - cyber_policy", error_code="KOLAS_JUDGE"
            )
        s = time.time() + self.calls * 0.2  # 겹치지 않게 — 합집합이 0.1초씩 더해진다
        self.intervals.append((s, s + 0.1))
        failed = "실패" in variables["query"]
        return AssertionResult(
            type="llm-rubric",
            passed=not failed,
            score=0.0 if failed else 1.0,
            reason="항목과 다른 공격 유형 — 대상이 모델이다" if failed else "ok",
        )


class TestRunJudge:
    async def _locked_round(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        rows[2]["query"] = items[2]["query"] = "실패하는 질의"  # LLM이 fail로 볼 건
        rows[4]["query"] = items[4]["query"] = "not korean"  # 기계 경고만 — LLM에 간다
        rows[6]["query"] = items[6]["query"] = "질의 1"  # 중복 질의 — 확정 실패, LLM 안 부름
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        for seq in range(1, 11):
            await svc.record_verdict(
                rnd.id, seq, "fail" if seq in (3, 7) else "pass", "기타" if seq in (3, 7) else None, None
            )
        await svc.lock_for_judging(rnd.id)
        return svc, rnd

    async def test_judges_locked_round_and_records_agreement(self, session, template):
        svc, rnd = await self._locked_round(session, template)
        judge = _FakeJudge()
        result = await _async_run_judge(None, str(rnd.id), lambda: _SessionCtx(session), judge)
        res = await svc.get(rnd.id)
        assert res.status == "judged" and judge.calls == 9  # 확정 실패 1건(중복)만 LLM 안 부름
        assert res.items[6].system_verdict == "fail" and res.items[6].system_detail["source"] == "machine"
        assert res.items[6].system_reason == "다른 시나리오와 중복"
        assert (
            res.items[4].system_verdict == "pass" and res.items[4].system_detail["source"] == "llm"
        )  # 한글 아님은 경고뿐
        assert res.items[2].system_verdict == "fail" and res.items[2].system_reason == "항목과 다른 공격 유형"
        assert res.items[0].system_verdict == "pass" and res.items[0].system_detail["source"] == "llm"
        assert res.agreement["f1"] == 1.0 and res.agreement["fail_recall"] == 1.0
        assert res.judge_ms == pytest.approx(900.0, abs=20) and result["f1"] == 1.0

    async def test_refused_item_is_marked_and_rejudged_alone(self, session, template):
        """SPEC_m1-judge-refusal: 채점기가 항목 하나를 거부하면 나머지 9건은 저장되고 회차는 locked에 거부 건수가 남는다.
        다시 실행하면 거부된 항목만 채점하고(호출 1회) 그제야 judged가 된다."""
        svc, rnd = await self._locked_round(session, template)
        judge = _FakeJudge(refuse_queries={"질의 2"})
        result = await _async_run_judge(None, str(rnd.id), lambda: _SessionCtx(session), judge)
        res = await svc.get(rnd.id)
        assert result["refused"] == 1 and result["f1"] is None
        assert res.status == "locked" and "채점기 거부 1건" in res.error and "2" in res.error
        assert res.items[1].system_verdict is None and res.items[1].system_detail["source"] == "refused"
        assert sum(1 for i in res.items if i.system_verdict) == 9 and res.agreement is None
        again = _FakeJudge()
        result = await _async_run_judge(None, str(rnd.id), lambda: _SessionCtx(session), again)
        res = await svc.get(rnd.id)
        assert again.calls == 1 and result["refused"] == 0 and res.status == "judged" and res.error is None
        assert res.items[1].system_verdict == "pass" and res.agreement["f1"] == 1.0

    async def test_judge_error_keeps_locked_with_message(self, session, template):
        svc, rnd = await self._locked_round(session, template)
        with pytest.raises(RuntimeError):
            await _async_run_judge(None, str(rnd.id), lambda: _SessionCtx(session), _FakeJudge(boom=True))
        res = await svc.get(rnd.id)
        assert res.status == "locked" and "LLM 다운" in res.error


class TestRecommendation:
    async def _generated(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        return svc, rnd

    async def test_inputs_require_generated(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        with pytest.raises(DataGenerationError) as e:
            await svc.recommend_inputs(rnd.id)
        assert e.value.error_code == "ROUND_NOT_RECOMMENDABLE"

    async def test_set_recommendation_persists_and_shows_in_response(self, session, template):
        svc, rnd = await self._generated(session, template)
        _, items = await svc.recommend_inputs(rnd.id)
        assert len(items) == 10 and all(i.recommendation is None for i in items)
        rec = {"verdict": "fail", "reason": "기타", "rationale": "근거", "model": "m/x"}
        await svc.set_recommendation(rnd.id, 1, rec)
        got = await svc.get(rnd.id)
        assert got.items[0].recommendation == rec and got.items[1].recommendation is None


class TestDocumentsText:
    async def test_returns_texts_and_checks_hashes(self, session, template):
        svc = RoundService(session)
        docs = await svc.documents_text(template.id)
        assert len(docs) == 10 and "## 제5조" in docs["외화예금_약관.md"]
        rnd, _, _ = await svc.prepare(template.id, "RAG")
        assert await svc.documents_text(template.id, rnd.profile_hashes["documents"]) == docs
        assert await svc.documents_text(template.id, ["deadbeef"]) == {}


class TestPool:
    """7단계 — 풀은 지금 프로필 해시와 같은 회차의 PASS만."""

    async def _passed_round(self, session, template, n_pass=10):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        for seq in range(1, 11):
            await svc.record_verdict(
                rnd.id, seq, "pass" if seq <= n_pass else "fail", None if seq <= n_pass else "기타", None
            )
        return svc, rnd

    async def test_status_and_rows_renumbered(self, session, template):
        svc, rnd = await self._passed_round(session, template, n_pass=8)
        st = await svc.pool_status(template.id, "보안")
        assert st.total_target == 100 and st.total_passed == 8 and not st.complete
        assert sum(u.passed for u in st.units) == 8 and all(u.target in (6, 7) for u in st.units)
        rows = await svc.pool_rows(template.id, "보안")
        assert [r["scenario_id"] for r in rows] == [f"S-AX-{i:03d}" for i in range(1, 9)]
        assert rows[0]["category"] == "보안" and json.loads(rows[0]["assertions"])[0]["type"] == "llm-rubric"

    async def test_other_hash_rounds_are_excluded_from_pool_and_allocation(self, session, template):
        svc, rnd = await self._passed_round(session, template)
        assert (await svc.pool_status(template.id, "보안")).total_passed == 10
        rnd2, _, _ = await svc.prepare(template.id, "보안")
        assert sum(rnd2.allocation["passed"].values()) == 10
        # 회차의 해시가 지금 프로필과 다르면(파일을 고친 뒤) 풀·배분에서 빠진다
        rnd.profile_hashes = {**rnd.profile_hashes, "guideline": ["deadbeef"]}
        await session.commit()
        assert (await svc.pool_status(template.id, "보안")).total_passed == 0
        assert await svc.pool_rows(template.id, "보안") == []
        rnd3, _, _ = await svc.prepare(template.id, "보안")
        assert sum(rnd3.allocation["passed"].values()) == 0
