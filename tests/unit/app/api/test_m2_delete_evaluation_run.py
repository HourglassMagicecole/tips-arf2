"""DELETE /api/v1/m2/evaluation-runs/{evaluation_run_id} 유닛 테스트.

FE-6.1 AC-8: evaluation-run 단건 삭제 API 검증.
SQLite in-memory DB를 사용하여 실제 DB 동작을 검증한다.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.base import Base
from core.models.evaluation_run import EvaluationRunRecord
from core.models.experiment import Experiment
from core.models.test_suite import TestSuiteRecord


@pytest.fixture
async def async_engine():
    """SQLite async 엔진 (in-memory)."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    # JSONB -> JSON 변환하여 테이블 생성
    from sqlalchemy.dialects.postgresql import JSONB

    original_types: dict[tuple[str, str], object] = {}
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                original_types[(table.name, col.name)] = col.type
                col.type = JSON()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    finally:
        for (table_name, col_name), orig_type in original_types.items():
            Base.metadata.tables[table_name].columns[col_name].type = orig_type

    yield engine
    await engine.dispose()


@pytest.fixture
async def async_session(async_engine):
    """테스트용 async 세션."""
    session_factory = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest.fixture
async def seed_data(async_session: AsyncSession):
    """실험 + TestSuite + EvaluationRun 시드 데이터."""
    experiment_id = uuid.uuid4()
    suite_id = uuid.uuid4()
    eval_run_id = uuid.uuid4()

    experiment = Experiment(id=experiment_id, name="테스트 실험")
    async_session.add(experiment)
    await async_session.flush()

    suite = TestSuiteRecord(
        id=suite_id,
        experiment_id=experiment_id,
        name="테스트 스위트",
        total_cases=10,
        artifact_path="test-suites/test.json",
    )
    async_session.add(suite)
    await async_session.flush()

    eval_run = EvaluationRunRecord(
        id=eval_run_id,
        experiment_id=experiment_id,
        suite_id=suite_id,
        agent_endpoint="http://test-agent:8100/chat",
        status="completed",
        total_cases=10,
        passed_cases=8,
    )
    async_session.add(eval_run)
    await async_session.commit()

    return {
        "experiment_id": experiment_id,
        "suite_id": suite_id,
        "eval_run_id": eval_run_id,
    }


@pytest.fixture
async def app_client(async_engine, async_session, seed_data):
    """FastAPI AsyncClient with DB dependency override."""
    test_settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
        log_level="DEBUG",
        cors_origins=["http://localhost:3000"],
    )

    application = create_app(settings=test_settings)

    async def override_db():
        session_factory = async_sessionmaker(async_engine, expire_on_commit=False)
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_db_session] = override_db
    application.dependency_overrides[get_settings] = lambda: test_settings

    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, seed_data


@pytest.mark.asyncio
async def test_delete_evaluation_run_success(app_client):
    """정상 삭제: 존재하는 evaluation_run_id -> 200 + deleted_evaluation_run=1."""
    client, data = app_client
    eval_run_id = data["eval_run_id"]

    response = await client.delete(f"/api/v1/m2/evaluation-runs/{eval_run_id}")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "success"
    assert body["data"]["deleted_evaluation_run"] == 1


@pytest.mark.asyncio
async def test_delete_evaluation_run_not_found(app_client):
    """존재하지 않는 ID -> 404."""
    client, _ = app_client
    nonexistent_id = uuid.uuid4()

    response = await client.delete(f"/api/v1/m2/evaluation-runs/{nonexistent_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_evaluation_run_idempotent(app_client):
    """같은 ID를 두 번 삭제하면 두 번째는 404."""
    client, data = app_client
    eval_run_id = data["eval_run_id"]

    response1 = await client.delete(f"/api/v1/m2/evaluation-runs/{eval_run_id}")
    assert response1.status_code == 200

    response2 = await client.delete(f"/api/v1/m2/evaluation-runs/{eval_run_id}")
    assert response2.status_code == 404
