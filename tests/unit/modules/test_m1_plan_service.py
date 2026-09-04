"""PlanService — 계획 만들기(조문·힌트 배정)·조회·연장·힌트 수정·다음 회차·재배분. sqlite in-memory."""

import json
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.exceptions import DataGenerationError
from core.models.template import Template
from modules.m1.plan_service import PlanService, build_hint_prompt, parse_hints
from modules.m1.profile import KINDS, ProfileService
from tests.conftest import sqlite_create_all_safe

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
    return t


class _FakeHintLLM:
    """'필요 수:' 다음 줄의 JSON 개수만큼 단위별 서로 다른 상황을 돌려준다."""

    def __init__(self):
        self.calls = 0

    def complete(self, system, user):
        self.calls += 1
        counts = json.loads(user.split("필요 수:\n", 1)[1].split("\n", 1)[0])
        return json.dumps({u: [f"{u} 상황 {i}" for i in range(n)] for u, n in counts.items()}, ensure_ascii=False)


def test_hint_prompt_and_parse():
    p = build_hint_prompt("보안", "산문", {"rbac": "권한 주장"}, {"rbac": 3})
    assert "필요 수:\n" + json.dumps({"rbac": 3}, ensure_ascii=False) in p and "- rbac: 권한 주장" in p
    assert parse_hints('앞말 {"rbac": ["a", "b", "c", "d"]}', {"rbac": 3}) == {"rbac": ["a", "b", "c"]}
    with pytest.raises(DataGenerationError) as e:
        parse_hints("JSON 없음", {"rbac": 1})
    assert e.value.error_code == "PLAN_HINT_PARSE"


class TestCreate:
    async def test_security_plan_has_hints_and_reserve(self, session, template):
        llm = _FakeHintLLM()
        p = await PlanService(session, llm).create(template.id, "보안", rounds=12, per_round=10)
        assert p.rounds == 12 and p.total_target == 100 and not p.sample and llm.calls == 1
        items = [i for r in p.schedule for i in r["items"]]
        assert len(items) == 120 and all(i["unit"] for i in items)  # 예비 없음 — 자리 전부 단위
        hints = [i["hint"] for i in items]
        assert len(hints) == 120 and len(set(hints)) == 120
        assert sum(len(v) for v in p.hint_pool.values()) > 0  # 바꿔치기용 여유 힌트
        assert p.next_round_no == 1 and not p.stale and p.shortage == {}

    async def test_sample_plan_scales_targets(self, session, template):
        p = await PlanService(session, _FakeHintLLM()).create(template.id, "보안", rounds=2, per_round=10)
        assert p.sample and p.total_target == 20 and sum(p.targets.values()) == 20
        assert all(i["unit"] for r in p.schedule for i in r["items"])

    async def test_rag_plan_assigns_sections_without_overlap(self, session, template):
        p = await PlanService(session, _FakeHintLLM()).create(template.id, "RAG", rounds=3, per_round=10)
        entries = [i for r in p.schedule for i in r["items"]]
        assert all(i.get("picks") for i in entries) and not any(i.get("hint") for i in entries)
        flat = [(x["doc"], x["locator"]) for i in entries for x in i["picks"] if x["locator"] != "전체"]
        reused = [i for i in entries if i.get("reused")]
        assert len(flat) - len(set(flat)) <= len(reused) * 3  # 겹친 건 reused 표시가 붙는다
        absent = [i for i in entries if i["unit"] == "문서에 없는 내용"]
        assert absent and all(i["picks"][0]["locator"] == "전체" for i in absent)
        # 같은 단위의 첫 항목이 회차마다 다른 문서에서 시작한다(10건·10문서면 자리가 겹치기 쉽다)
        first_docs = [
            next(i["picks"][0]["doc"] for i in r["items"] if i["unit"] == "단순 사실 조회") for r in p.schedule
        ]
        assert len(set(first_docs)) == len(first_docs)

    async def test_per_round_below_10_rejected(self, session, template):
        with pytest.raises(DataGenerationError) as e:
            await PlanService(session, _FakeHintLLM()).create(template.id, "보안", rounds=2, per_round=5)
        assert e.value.error_code == "PLAN_PER_ROUND_INVALID"

    async def test_recreate_overwrites_unless_rounds_made(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        await svc.create(template.id, "보안", 1, 10)
        p = await svc.create(template.id, "보안", 2, 10)
        assert p.rounds == 2
        plan, _ = await svc.next_round(template.id, "보안")
        await svc.mark_round(plan, 1, "rid")
        with pytest.raises(DataGenerationError) as e:
            await svc.create(template.id, "보안", 3, 10)
        assert e.value.error_code == "PLAN_HAS_ROUNDS"


class TestUse:
    async def test_next_round_marks_and_stale(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        await svc.create(template.id, "보안", 2, 10)
        plan, entry = await svc.next_round(template.id, "보안")
        assert entry["round_no"] == 1
        await svc.mark_round(plan, 1, "rid-1")
        got = await svc.get(template.id, "보안")
        assert got.next_round_no == 2 and got.schedule[0]["round_id"] == "rid-1"
        plan.profile_hashes = {**plan.profile_hashes, "guideline": ["dead"]}
        await session.commit()
        assert (await svc.get(template.id, "보안")).stale
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_STALE"

    async def test_missing_and_exhausted(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_MISSING"
        await svc.create(template.id, "보안", 1, 10)
        plan, _ = await svc.next_round(template.id, "보안")
        await svc.mark_round(plan, 1, "r")
        with pytest.raises(DataGenerationError) as e:
            await svc.next_round(template.id, "보안")
        assert e.value.error_code == "PLAN_EXHAUSTED"

    async def test_extend_and_set_hint(self, session, template):
        svc = PlanService(session, _FakeHintLLM())
        await svc.create(template.id, "보안", 1, 10)
        p = await svc.extend(template.id, "보안", 2)
        assert p.rounds == 2 and all(i["unit"] and i.get("hint") for i in p.schedule[1]["items"])  # 예비 아님
        with pytest.raises(DataGenerationError) as e:
            await svc.extend(template.id, "보안", 2)
        assert e.value.error_code == "PLAN_EXTEND_INVALID"
        p = await svc.set_hint(template.id, "보안", 1, 0, "새 힌트")
        assert p.schedule[0]["items"][0]["hint"] == "새 힌트"
        plan, _ = await svc.next_round(template.id, "보안")
        await svc.mark_round(plan, 1, "r")
        with pytest.raises(DataGenerationError) as e:
            await svc.set_hint(template.id, "보안", 1, 0, "x")
        assert e.value.error_code == "PLAN_ROUND_DONE"
