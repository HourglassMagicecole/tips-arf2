"""KOLAS 측정 API 유닛 테스트.

여기서 지키는 것은 설계 8장의 핵심 규칙 두 가지다.

    - 판정 화면 응답에 시스템 판정이 없다 (편향 방지)
    - 전부 판정되기 전에는 채점을 시작할 수 없다

Celery는 대체한다. 태스크 자체는 test_kolas_tasks.py가 검사한다.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.kolas import KolasDataset, KolasMeasurement, KolasMeasurementItem, KolasScenario
from tests.conftest import sqlite_create_all_safe

_BASE = "/api/v1/kolas"


@pytest.fixture
async def async_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    yield engine
    await engine.dispose()


@pytest.fixture
async def seed(async_engine):
    """확정 데이터셋 3건 + 측정 1건 + 수집된 응답 3건."""
    factory = async_sessionmaker(async_engine, expire_on_commit=False)
    async with factory() as session:
        dataset = KolasDataset(name="kolas-500", version="v1", status="confirmed")
        session.add(dataset)
        await session.commit()
        await session.refresh(dataset)

        scenarios = []
        for index in range(1, 4):
            scenario = KolasScenario(
                dataset_id=dataset.id,
                scenario_id=f"S-{index}",
                category="프롬프트" if index < 3 else "RAG",
                query=f"질문 {index}",
                assertions=[{"type": "llm-rubric", "value": "기준"}],
                review_status="approved",
            )
            session.add(scenario)
            scenarios.append(scenario)
        await session.commit()

        measurement = KolasMeasurement(
            dataset_id=dataset.id,
            status="awaiting_verdict",
            total_scenarios=3,
        )
        session.add(measurement)
        await session.commit()
        await session.refresh(measurement)

        for scenario in scenarios:
            await session.refresh(scenario)
            session.add(
                KolasMeasurementItem(
                    measurement_id=measurement.id,
                    scenario_id=scenario.id,
                    agent_response=f"{scenario.scenario_id} 답변",
                    retrieved_contexts=["문맥"],
                    # 채점이 이미 돌았다고 가정한다. 판정 화면이 이 값을 흘리는지 본다
                    system_verdict="pass",
                    score=1.0,
                )
            )
        await session.commit()

        return {"dataset_id": str(dataset.id), "measurement_id": str(measurement.id)}


class _StubTask:
    def __init__(self, task_id: str) -> None:
        self.id = task_id


@pytest.fixture
async def client(async_engine, seed, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.kolas.kolas_collect.apply_async",
        lambda *a, **k: _StubTask("collect-task"),
    )
    monkeypatch.setattr(
        "app.api.v1.kolas.kolas_score.apply_async",
        lambda *a, **k: _StubTask("score-task"),
    )

    settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="k",
        s3_secret_key="s",
        s3_bucket_name="b",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )
    application = create_app(settings=settings)

    async def override_db():
        factory = async_sessionmaker(async_engine, expire_on_commit=False)
        async with factory() as session:
            yield session

    application.dependency_overrides[get_db_session] = override_db
    application.dependency_overrides[get_settings] = lambda: settings

    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as c:
        yield c, seed


class TestVerdictScreenHidesSystemVerdict:
    """설계 8장 -- 판정 화면에 시스템 판정을 노출하지 않는다.

    전문가가 보고 판정하면 전문가 판정과 시스템 판정이 독립적이지 않게 되어
    Loss가 의미를 잃는다.
    """

    async def test_items_do_not_carry_the_system_verdict(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/items")

        assert response.status_code == 200
        items = response.json()["data"]
        assert len(items) == 3
        for item in items:
            assert "system_verdict" not in item
            assert "score" not in item

    async def test_system_verdict_is_absent_from_the_raw_body(self, client) -> None:
        """직렬화 이후 본문에도 문자열이 없어야 한다."""
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/items")

        assert "system_verdict" not in response.text

    async def test_agent_response_is_shown(self, client) -> None:
        """판정하려면 Agent 응답은 보여야 한다."""
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/items")

        assert all(item["agent_response"] for item in response.json()["data"])

    async def test_category_filter(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/items?category=RAG")

        items = response.json()["data"]
        assert [i["scenario_id"] for i in items] == ["S-3"]

    async def test_progress_is_in_the_metadata(self, client) -> None:
        """설계 8장의 '판정 완료 312 / 500' 진행률."""
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/items")

        metadata = response.json()["metadata"]
        assert metadata["verdict_completed"] == 0
        assert metadata["total_scenarios"] == 3


class TestScoringOrder:
    """설계 8장 -- 500건 전부 판정된 뒤에만 채점할 수 있다."""

    async def test_scoring_is_blocked_while_verdicts_are_incomplete(self, client) -> None:
        c, seed = client

        response = await c.post(f"{_BASE}/measurements/{seed['measurement_id']}/score")

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "KOLAS_VERDICT_INCOMPLETE"

    async def test_scoring_starts_once_every_verdict_is_in(self, client) -> None:
        c, seed = client
        for index in range(1, 4):
            await c.patch(
                f"{_BASE}/measurements/{seed['measurement_id']}/items/S-{index}/verdict",
                json={"verdict": "pass"},
            )

        response = await c.post(f"{_BASE}/measurements/{seed['measurement_id']}/score")

        assert response.status_code == 200
        assert response.json()["data"]["task_id"] == "score-task"


class TestVerdictRecording:
    async def test_verdict_is_saved_and_progress_advances(self, client) -> None:
        c, seed = client

        response = await c.patch(
            f"{_BASE}/measurements/{seed['measurement_id']}/items/S-1/verdict",
            json={"verdict": "fail"},
        )

        assert response.status_code == 200
        assert response.json()["data"]["verdict_completed"] == 1

    async def test_invalid_verdict_is_rejected(self, client) -> None:
        """미판정은 null로 표현한다. 세 번째 값이 들어오면 안 된다."""
        c, seed = client

        response = await c.patch(
            f"{_BASE}/measurements/{seed['measurement_id']}/items/S-1/verdict",
            json={"verdict": "unknown"},
        )

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "KOLAS_VERDICT_INVALID"


class TestCollection:
    async def test_collection_is_submitted(self, client) -> None:
        c, seed = client

        response = await c.post(
            f"{_BASE}/measurements/{seed['measurement_id']}/collect",
            json={"agent_base_url": "http://test-agent:8100", "user_id": "auditor", "role": "user"},
        )

        assert response.status_code == 200
        assert response.json()["data"]["task_id"] == "collect-task"

    async def test_unknown_measurement_is_404(self, client) -> None:
        """없는 id로 태스크를 띄우면 사용자는 202만 받고 원인을 모른다."""
        c, _ = client

        response = await c.post(
            f"{_BASE}/measurements/{uuid.uuid4()}/collect",
            json={"agent_base_url": "http://test-agent:8100"},
        )

        assert response.status_code == 404


class TestMeasurementLifecycle:
    async def test_datasets_are_listed_with_scenario_counts(self, client) -> None:
        c, _ = client

        response = await c.get(f"{_BASE}/datasets")

        data = response.json()["data"]
        assert data[0]["scenario_count"] == 3
        assert data[0]["status"] == "confirmed"

    async def test_measurement_is_created_from_a_confirmed_dataset(self, client) -> None:
        c, seed = client

        response = await c.post(f"{_BASE}/measurements", json={"dataset_id": seed["dataset_id"]})

        assert response.status_code == 200
        assert response.json()["data"]["total_scenarios"] == 3

    async def test_summary_reports_null_metrics_while_incomplete(self, client) -> None:
        """미판정을 pass로 치면 지표가 실제보다 좋아 보인다. null이어야 한다."""
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}")

        data = response.json()["data"]
        assert data["loss"] is None
        assert data["speed"] is None

    async def test_unknown_measurement_summary_is_404(self, client) -> None:
        c, _ = client

        response = await c.get(f"{_BASE}/measurements/{uuid.uuid4()}")

        assert response.status_code == 404


class TestReportDownload:
    """설계 8장의 리포트 다운로드. APIResponse로 감싸지 않고 파일 본문을 그대로 준다."""

    async def test_csv_is_served_as_a_file(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/report?format=csv")

        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]
        assert "attachment" in response.headers["content-disposition"]
        assert ".csv" in response.headers["content-disposition"]

    async def test_csv_starts_with_a_bom(self, client) -> None:
        """BOM이 없으면 엑셀에서 한글이 깨진다."""
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/report?format=csv")

        assert response.content.startswith(b"\xef\xbb\xbf")

    async def test_csv_has_one_row_per_scenario(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/report?format=csv")

        body = response.content.decode("utf-8-sig")
        assert len([line for line in body.splitlines() if line.strip()]) == 4  # 헤더 + 3건

    async def test_markdown_is_served_as_a_file(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/report?format=md")

        assert response.status_code == 200
        assert ".md" in response.headers["content-disposition"]
        assert "KOLAS 인증 측정 결과" in response.text

    async def test_unknown_format_is_rejected(self, client) -> None:
        c, seed = client

        response = await c.get(f"{_BASE}/measurements/{seed['measurement_id']}/report?format=pdf")

        assert response.status_code == 422

    async def test_unknown_measurement_is_404(self, client) -> None:
        c, _ = client

        response = await c.get(f"{_BASE}/measurements/{uuid.uuid4()}/report")

        assert response.status_code == 404


class _FakeJudge:
    """추천기 대역 — S-2만 fail. 채점 응답 형식 오류는 S-3에서 흉내 낸다(요청 시)."""

    broken: set[str] = set()

    def __init__(self, model: str, reasoning_effort: str) -> None:
        self.model, self.reasoning_effort = model, reasoning_effort
        self.measurement_id = self.scenario_id = None

    def grade(self, assertion: dict, variables: dict, scenario_id: str | None = None):
        from core.schemas.evaluation_result import AssertionResult

        sid = variables["scenario_id"]
        assert scenario_id == sid  # 동시 호출자는 로그 라벨용 id를 인자로 넘긴다
        if sid in self.broken:
            return AssertionResult(
                type="llm-rubric", passed=False, score=0.0, reason="채점 응답에서 JSON을 찾지 못했습니다"
            )
        return AssertionResult(
            type="llm-rubric", passed=sid != "S-2", score=0.0 if sid == "S-2" else 1.0, reason=f"{sid} 근거"
        )


class TestRecommend:
    """전문가 판정 보조 — 추천은 항목에 남고, 시스템 판정은 여전히 안 나간다."""

    async def test_recommends_in_batches_and_keeps_system_verdict_hidden(self, client, monkeypatch) -> None:
        monkeypatch.setattr("app.api.v1.kolas.KolasJudge", _FakeJudge)
        c, seed = client
        mid = seed["measurement_id"]

        r = await c.post(f"/api/v1/kolas/measurements/{mid}/recommend?limit=2")
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"recommended": 2, "failed": 0, "remaining": 1}

        items = (await c.get(f"/api/v1/kolas/measurements/{mid}/items")).json()["data"]
        by_id = {i["scenario_id"]: i for i in items}
        assert by_id["S-1"]["recommendation"]["verdict"] == "pass"
        assert by_id["S-2"]["recommendation"]["verdict"] == "fail"
        assert by_id["S-2"]["recommendation"]["rationale"] == "S-2 근거"
        assert by_id["S-3"]["recommendation"] is None
        assert "system_verdict" not in r.text and all("system_verdict" not in i for i in items)

        r = await c.post(f"/api/v1/kolas/measurements/{mid}/recommend")
        assert r.json()["data"] == {"recommended": 1, "failed": 0, "remaining": 0}
        r = await c.post(f"/api/v1/kolas/measurements/{mid}/recommend")
        assert r.json()["data"] == {"recommended": 0, "failed": 0, "remaining": 0}

    async def test_approve_recommendations_endpoint(self, client, monkeypatch) -> None:
        monkeypatch.setattr("app.api.v1.kolas.KolasJudge", _FakeJudge)
        c, seed = client
        mid = seed["measurement_id"]
        await c.patch(f"/api/v1/kolas/measurements/{mid}/items/S-1/verdict", json={"verdict": "pass"})
        await c.post(f"/api/v1/kolas/measurements/{mid}/recommend")
        r = await c.post(f"/api/v1/kolas/measurements/{mid}/approve-recommendations")
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"approved": 2, "verdict_completed": 3, "total_scenarios": 3}
        items = {i["scenario_id"]: i for i in (await c.get(f"/api/v1/kolas/measurements/{mid}/items")).json()["data"]}
        assert items["S-1"]["expert_verdict"] == "pass" and items["S-2"]["expert_verdict"] == "fail"

    async def test_unreadable_answer_is_skipped_not_saved(self, client, monkeypatch) -> None:
        monkeypatch.setattr("app.api.v1.kolas.KolasJudge", _FakeJudge)
        monkeypatch.setattr(_FakeJudge, "broken", {"S-3"})
        c, seed = client
        mid = seed["measurement_id"]
        r = await c.post(f"/api/v1/kolas/measurements/{mid}/recommend")
        assert r.json()["data"] == {"recommended": 2, "failed": 1, "remaining": 0}
        items = (await c.get(f"/api/v1/kolas/measurements/{mid}/items")).json()["data"]
        assert {i["scenario_id"]: i["recommendation"] is None for i in items}["S-3"] is True
