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
from modules.m1.profile import KINDS, ProfileService
from tests.conftest import sqlite_create_all_safe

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
        full_id, empty_id = str(full.id), str(empty.id)

    async def override():
        async with factory() as s:
            yield s

    from core.tasks import m1_tasks

    monkeypatch.setattr(m1_tasks.run_round, "apply_async", lambda **kw: type("T", (), {"id": "t-1"})())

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
    csv_r = client.get(f"/api/v1/m1/rounds/{rid}/download?format=csv")
    assert csv_r.status_code == 200 and csv_r.text.startswith("scenario_id,category,sub_category,query,")
    assert "attachment" in csv_r.headers["content-disposition"]
    md_r = client.get(f"/api/v1/m1/rounds/{rid}/download?format=md")
    assert md_r.status_code == 200 and md_r.headers["content-type"].startswith("text/markdown")


def test_incomplete_profile_and_unknown_axis_are_400(client):
    r = client.post(f"/api/v1/m1/templates/{client.empty_id}/rounds", json={"axis": "RAG"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "PROFILE_INCOMPLETE"
    r = client.post(f"/api/v1/m1/templates/{client.full_id}/rounds", json={"axis": "없는 축"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_AXIS_UNKNOWN"
