"""M1 프로필 API — PUT/GET /templates/{id}/profile[/{kind}].

DB는 sqlite in-memory 실제 세션(get_db_session 오버라이드). Mock 없음.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.template import Template
from tests.conftest import sqlite_create_all_safe

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        t = Template(agent_type="KOLAS 은행 상담원")
        s.add(t)
        await s.commit()
        await s.refresh(t)
        template_id = str(t.id)

    async def override():
        async with factory() as s:
            yield s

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
        c.template_id = template_id  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


def _files(kind: str):
    if kind == "documents":
        return [
            ("files", (p.name, p.read_bytes(), "text/markdown")) for p in sorted((KOLAS / "documents").glob("*.md"))
        ]
    name = {
        "persona": "agent_persona.md",
        "guideline": "grading_guideline.csv",
        "instruction": "generation_instruction.md",
    }[kind]
    return [("files", (name, (KOLAS / name).read_bytes(), "text/plain"))]


def test_get_empty_profile(client):
    r = client.get(f"/api/v1/m1/templates/{client.template_id}/profile")
    assert r.status_code == 200
    body = r.json()["data"]
    assert body["complete"] is False and set(body["kinds"]) == {"documents", "persona", "guideline", "instruction"}


def test_put_each_kind_then_complete(client):
    for kind in ("documents", "persona", "guideline", "instruction"):
        r = client.put(f"/api/v1/m1/templates/{client.template_id}/profile/{kind}", files=_files(kind))
        assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["complete"] is True
    assert body["kinds"]["persona"]["summary"]["rules"] == 25
    assert len(body["kinds"]["persona"]["files"][0]["sha256"]) == 64


def test_put_rejected_returns_400_with_details(client):
    client.put(f"/api/v1/m1/templates/{client.template_id}/profile/persona", files=_files("persona"))
    broken = (
        (KOLAS / "grading_guideline.csv")
        .read_bytes()
        .replace("모든 문장을 존댓말로 씁니다".encode(), "모든 문장을 높임말로 씁니다".encode())
    )
    r = client.put(
        f"/api/v1/m1/templates/{client.template_id}/profile/guideline",
        files=[("files", ("grading_guideline.csv", broken, "text/csv"))],
    )
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "PROFILE_FILE_INVALID" and err["details"]["closest_description"]
    assert client.get(f"/api/v1/m1/templates/{client.template_id}/profile").json()["data"]["kinds"]["guideline"] is None


def test_unknown_kind_and_missing_template_are_400(client):
    """없는 템플릿은 프로젝트 관례대로 400 + TEMPLATE_NOT_FOUND (test_story_2_8이 그 관례를 단정한다)."""
    r = client.put(f"/api/v1/m1/templates/{client.template_id}/profile/rubric", files=_files("persona"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "PROFILE_KIND_INVALID"
    r = client.get(f"/api/v1/m1/templates/{uuid4()}/profile")
    assert r.status_code == 400 and r.json()["error"]["code"] == "TEMPLATE_NOT_FOUND"
