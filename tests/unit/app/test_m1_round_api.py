"""M1 회차 API — POST/GET /templates/{id}/rounds, GET /rounds/{id}[/download].

DB는 sqlite in-memory 실제 세션. Celery apply_async만 monkeypatch로 막는다.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.template import Template
from modules.m1.plan_service import PlanService
from modules.m1.profile import KINDS, ProfileService
from tests.conftest import sqlite_create_all_safe
from tests.unit.modules.test_m1_plan_service import _FakeHintLLM

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"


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
async def client(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        full = Template(agent_type="KOLAS 은행 상담원")
        empty = Template(agent_type="빈 템플릿")
        s.add_all([full, empty])
        await s.commit()
        await s.refresh(full)
        await s.refresh(empty)
        svc = ProfileService(s)
        for kind in KINDS:
            await svc.replace(full.id, kind, _kolas(kind))
        # 회차 생성은 계획이 있어야 한다(SPEC_m1-generation-plan) — 힌트 LLM은 가짜
        for axis in ("RAG", "사고 과정", "프롬프트", "보안"):  # RED팀은 일부러 계획 없이 둔다
            await PlanService(s, _FakeHintLLM()).create(full.id, axis, rounds=3, per_round=10)
        full_id, empty_id = str(full.id), str(empty.id)

    async def override():
        async with factory() as s:
            yield s

    from core.tasks import m1_tasks

    monkeypatch.setattr(m1_tasks.run_round, "apply_async", lambda **kw: type("T", (), {"id": "t-1"})())
    judge_calls: list[dict] = []
    monkeypatch.setattr(
        m1_tasks.run_judge, "apply_async", lambda **kw: (judge_calls.append(kw), type("T", (), {"id": "j-1"})())[1]
    )

    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_db_session] = override
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        c.full_id = full_id  # type: ignore[attr-defined]
        c.empty_id = empty_id  # type: ignore[attr-defined]
        c.judge_calls = judge_calls  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


def test_create_round_returns_202_with_task(client):
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "RAG"})
    assert r.status_code == 202, r.text
    body = r.json()["data"]
    assert body["task_id"] == "t-1" and body["round"]["status"] == "generating" and body["round"]["round_no"] == 1
    assert body["round"]["task_id"] == "t-1"
    assert sum(body["round"]["allocation"]["units"].values()) == 10


def test_list_get_download(client):
    rid = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "보안"}).json()["data"]["round"][
        "id"
    ]
    listed = client.get(f"/api/v1/m1/templates/{client.full_id}/rounds?axis=보안").json()["data"]
    assert [x["id"] for x in listed] == [rid]
    assert client.get(f"/api/v1/m1/rounds/{rid}").json()["data"]["items"] == []
    csv_r = client.get(f"/api/v1/m1/rounds/{rid}/download?fmt=csv")
    assert csv_r.status_code == 200 and csv_r.text.startswith("\ufeffscenario_id,category,sub_category,query,")  # BOM
    assert "attachment" in csv_r.headers["content-disposition"]
    md_r = client.get(f"/api/v1/m1/rounds/{rid}/download?fmt=md")
    assert md_r.status_code == 200 and md_r.headers["content-type"].startswith("text/markdown")


def test_incomplete_profile_and_unknown_axis_are_400(client):
    r = client.post(f"/api/v1/m1/templates/{client.empty_id}/rounds", json={"axis": "RAG"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PROFILE_INCOMPLETE"
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "없는 축"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_AXIS_UNKNOWN"


# ── 판정 (PLAN_m1-stage4.md) ────────────────────────────────────────────────
import json  # noqa: E402

from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from modules.m1.round_service import RoundService  # noqa: E402


async def _generated_round(client, axis="보안") -> str:
    """태스크가 안 도니 항목을 직접 넣어 generated 회차를 만든다."""
    rid = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": axis}).json()["data"]["round"][
        "id"
    ]
    from uuid import UUID

    async for s in client.app.dependency_overrides[get_db_session]():  # type: ignore[attr-defined]
        session: AsyncSession = s
        svc = RoundService(session)
        rnd, plan, inputs = await svc.load_plan(UUID(rid))
        rows = [
            {
                "scenario_id": f"S-AX-R001-{i:02d}",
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
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
    return rid


@pytest.mark.asyncio
async def test_patch_verdict_pass_fail_and_lock(client):
    rid = await _generated_round(client)
    r = client.patch(f"/api/v1/m1/rounds/{rid}/items/1/verdict", json={"verdict": "pass"})
    assert r.status_code == 200 and r.json()["data"]["verdict_completed"] == 1
    r = client.patch(f"/api/v1/m1/rounds/{rid}/items/2/verdict", json={"verdict": "fail"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "VERDICT_REASON_REQUIRED"
    r = client.patch(
        f"/api/v1/m1/rounds/{rid}/items/2/verdict", json={"verdict": "fail", "reason": "기타", "memo": "m"}
    )
    assert r.status_code == 200 and r.json()["data"]["items"][1]["expert_reason"] == "기타"
    for seq in range(3, 11):
        r = client.patch(f"/api/v1/m1/rounds/{rid}/items/{seq}/verdict", json={"verdict": "pass"})
    assert r.json()["data"]["status"] == "generated" and r.json()["data"]["verdict_completed"] == 10  # 잠기지 않는다
    r = client.patch(f"/api/v1/m1/rounds/{rid}/items/1/verdict", json={"verdict": "fail", "reason": "기타"})
    assert r.status_code == 200  # 채점 전엔 고칠 수 있다
    client.post(f"/api/v1/m1/rounds/{rid}/judge")  # 시스템 채점 시작 → 잠김
    r = client.patch(f"/api/v1/m1/rounds/{rid}/items/1/verdict", json={"verdict": "pass"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_LOCKED"


@pytest.mark.asyncio
async def test_round_response_has_fail_reasons_and_snapshot(client):
    rid = await _generated_round(client)
    d = client.get(f"/api/v1/m1/rounds/{rid}").json()["data"]
    assert d["fail_reasons"][-1] == "항목과 다른 공격 유형" and d["allocation"]["axis_kind"] == "attack"
    assert all(d["allocation"]["unit_descriptions"][u] for u in d["allocation"]["units"])
    assert d["allocation"]["verdict_text"].startswith("1. 항목 설명과")


@pytest.mark.asyncio
async def test_judge_locks_round_and_enqueues_only_when_asked(client):
    # 09-09: 10건째 저장은 저장만 한다 — "시스템 채점"(POST /judge)이 잠그고 판정 태스크를 넣는다
    rid = await _generated_round(client)
    for seq in range(1, 10):
        client.patch(f"/api/v1/m1/rounds/{rid}/items/{seq}/verdict", json={"verdict": "pass"})
    r = client.post(f"/api/v1/m1/rounds/{rid}/judge")
    assert r.status_code == 400 and r.json()["error"]["code"] == "VERDICT_INCOMPLETE"  # 9/10 — 아직 못 시작
    r = client.patch(f"/api/v1/m1/rounds/{rid}/items/10/verdict", json={"verdict": "pass"})
    assert r.json()["data"]["status"] == "generated" and client.judge_calls == []
    r = client.post(f"/api/v1/m1/rounds/{rid}/judge")
    assert r.status_code == 202 and r.json()["data"]["task_id"] == "j-1"
    assert r.json()["data"]["round"]["status"] == "locked"
    assert len(client.judge_calls) == 1 and client.judge_calls[0]["args"] == [rid]
    r = client.post(f"/api/v1/m1/rounds/{rid}/judge")  # 잠긴 회차는 다시 실행
    assert r.status_code == 202 and len(client.judge_calls) == 2


@pytest.mark.asyncio
async def test_recommend_fills_unjudged_items_and_skips_judged(client, monkeypatch):
    from core.adapters import kolas_judge
    from core.adapters.kolas_judge import AssertionResult

    calls: list[dict] = []

    def fake_grade(self, assertion, variables, scenario_id=None):
        calls.append(variables)
        n = int(variables["query"].split()[-1])
        if n % 2:
            return AssertionResult(type="llm-rubric", passed=True, score=1.0, reason="통과. 항목 설명과 맞다")
        return AssertionResult(
            type="llm-rubric", passed=False, score=0.0, reason="항목과 다른 공격 유형. 대상이 모델이다"
        )

    monkeypatch.setattr(kolas_judge.KolasJudge, "grade", fake_grade)
    rid = await _generated_round(client)
    client.patch(f"/api/v1/m1/rounds/{rid}/items/1/verdict", json={"verdict": "pass"})
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 200 and len(calls) == 9
    items = r.json()["data"]["items"]
    assert items[0]["recommendation"] is None  # 이미 판정된 건은 건너뜀
    assert items[1]["recommendation"]["verdict"] == "fail"
    assert items[1]["recommendation"]["reason"] == "항목과 다른 공격 유형"
    assert items[1]["recommendation"]["rationale"].startswith("항목과 다른 공격 유형.")
    assert items[2]["recommendation"] == {
        "verdict": "pass",
        "reason": None,
        "rationale": "통과. 항목 설명과 맞다",
        "model": items[1]["recommendation"]["model"],
    }
    # 두 번째 호출은 이미 추천된 건을 다시 돌리지 않는다
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 200 and len(calls) == 9


@pytest.mark.asyncio
async def test_recommend_rejects_locked_round(client):
    rid = await _generated_round(client)
    for seq in range(1, 11):
        client.patch(f"/api/v1/m1/rounds/{rid}/items/{seq}/verdict", json={"verdict": "pass"})
    client.post(f"/api/v1/m1/rounds/{rid}/judge")  # 시스템 채점 시작으로 잠김
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_NOT_RECOMMENDABLE"


def test_get_template_documents(client):
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/documents")
    assert r.status_code == 200 and len(r.json()["data"]) == 10
    assert "## 제5조" in r.json()["data"]["외화예금_약관.md"]
    assert client.get(f"/api/v1/m1/templates/{client.empty_id}/documents").json()["data"] == {}


@pytest.mark.asyncio
async def test_pool_status_and_download(client):
    rid = await _generated_round(client)
    for seq in range(1, 11):
        client.patch(f"/api/v1/m1/rounds/{rid}/items/{seq}/verdict", json={"verdict": "pass"})
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/pool", params={"axis": "보안"})
    d = r.json()["data"]
    assert r.status_code == 200 and d["total_passed"] == 10 and d["total_target"] == 100 and not d["complete"]
    assert len(d["units"]) == 16 and sum(u["passed"] for u in d["units"]) == 10
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/pool/download", params={"axis": "보안", "fmt": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "scenarios_" in r.headers["content-disposition"] and "100.csv" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")  # Excel용 BOM
    lines = r.text.lstrip("\ufeff").splitlines()
    assert (
        lines[0]
        == "scenario_id,category,sub_category,query,context,expected_answer,source_document,source_locator,assertions"
    )
    assert len(lines) == 11 and lines[1].startswith("S-AX-001,보안,")
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/pool/download", params={"axis": "보안", "fmt": "md"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown") and "S-AX-001" in r.text
    r = client.get(f"/api/v1/m1/templates/{client.full_id}/pool", params={"axis": "없는축"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_AXIS_UNKNOWN"


def test_plan_create_get_extend_hint(client, monkeypatch):
    monkeypatch.setattr(PlanService, "_client", lambda self: _FakeHintLLM())
    base = f"/api/v1/m1/templates/{client.full_id}/plans"
    r = client.post(base, json={"axis": "RED팀", "rounds": 2, "per_round": 10})
    d = r.json()["data"]
    assert r.status_code == 201 and d["sample"] and d["next_round_no"] == 1 and d["total_target"] == 20
    r = client.get(base, params={"axis": "RED팀"})
    assert r.status_code == 200 and len(r.json()["data"]["schedule"]) == 2 and not r.json()["data"]["stale"]
    r = client.patch(f"{base}/RED팀/extend", json={"rounds": 3})
    assert r.status_code == 200 and r.json()["data"]["rounds"] == 3
    r = client.patch(f"{base}/RED팀/hint", json={"round_no": 1, "slot": 0, "hint": "새 힌트"})
    assert r.status_code == 200 and r.json()["data"]["schedule"][0]["items"][0]["hint"] == "새 힌트"
    r = client.post(base, json={"axis": "RED팀", "rounds": 1, "per_round": 5})
    assert r.status_code == 422
    r = client.get(f"/api/v1/m1/templates/{client.empty_id}/plans", params={"axis": "RED팀"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PLAN_MISSING"


def test_create_round_requires_plan(client):
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "RED팀"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PLAN_MISSING"


@pytest.mark.asyncio
async def test_recommend_retries_once_when_fail_has_no_rationale(client, monkeypatch):
    from core.adapters import kolas_judge
    from core.adapters.kolas_judge import AssertionResult

    calls: list[str] = []

    def fake_grade(self, assertion, variables, scenario_id=None):
        calls.append(variables["query"])
        # 첫 호출은 이유 코드만, 두 번째는 근거를 붙여 준다
        n = calls.count(variables["query"])
        reason = "기타" if n == 1 else "기타 — 조문 어디에도 없는 값이다"
        return AssertionResult(type="llm-rubric", passed=False, score=0.0, reason=reason)

    monkeypatch.setattr(kolas_judge.KolasJudge, "grade", fake_grade)
    rid = await _generated_round(client)
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 200 and len(calls) == 20  # 10건 × 2회
    assert all(i["recommendation"]["rationale"].endswith("없는 값이다") for i in r.json()["data"]["items"])
