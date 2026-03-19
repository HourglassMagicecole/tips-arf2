"""M2 평가 실행 기록 API 통합 테스트.

POST /evaluation-runs, GET /evaluation-runs, GET /evaluation-runs/{run_id},
GET /suites 엔드포인트를 FastAPI TestClient로 검증한다.
DI override: StorageAdapter, AsyncSession.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_storage_adapter
from app.main import create_app
from core.adapters.storage_adapter import StorageAdapter
from core.models.evaluation_run import EvaluationRunRecord

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock for DI override."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def mock_db_session():
    """AsyncSession mock for DI override."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.fixture
def test_client(mock_storage_adapter, mock_db_session):
    """FastAPI TestClient with DI overrides."""
    app = create_app()

    async def override_session():
        yield mock_db_session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter

    return TestClient(app, raise_server_exceptions=False)


# ==============================================================================
# POST /evaluation-runs — 평가 실행 기록 생성
# ==============================================================================


class TestCreateEvaluationRunAPI:
    """POST /api/v1/m2/evaluation-runs 통합 테스트."""

    def test_create_success(self, test_client, mock_db_session) -> None:
        """정상 생성 -> 200 + evaluation run 데이터."""
        exp_id = uuid4()
        suite_id = uuid4()

        # Experiment, Suite 존재
        mock_db_session.get = AsyncMock(side_effect=[MagicMock(), MagicMock()])

        # refresh 시 record 속성 설정
        run_record = MagicMock(spec=EvaluationRunRecord)
        run_record.id = uuid4()
        run_record.experiment_id = exp_id
        run_record.suite_id = suite_id
        run_record.agent_endpoint = "https://agent.example.com"
        run_record.status = "pending"
        run_record.aggregate_metrics = None
        run_record.total_cases = 0
        run_record.passed_cases = 0
        run_record.security_findings_count = 0
        run_record.artifact_path = None
        run_record.started_at = None
        run_record.completed_at = None
        run_record.created_at = datetime.now(timezone.utc)

        async def mock_refresh(record):
            for attr in [
                "id",
                "experiment_id",
                "suite_id",
                "agent_endpoint",
                "status",
                "aggregate_metrics",
                "total_cases",
                "passed_cases",
                "security_findings_count",
                "artifact_path",
                "started_at",
                "completed_at",
                "created_at",
            ]:
                setattr(record, attr, getattr(run_record, attr))

        mock_db_session.refresh = mock_refresh

        payload = {
            "experiment_id": str(exp_id),
            "suite_id": str(suite_id),
            "agent_endpoint": "https://agent.example.com",
        }
        response = test_client.post("/api/v1/m2/evaluation-runs", json=payload)
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["status"] == "pending"

    def test_create_experiment_not_found(self, test_client, mock_db_session) -> None:
        """Experiment 미존재 -> 400 + EXPERIMENT_NOT_FOUND."""
        mock_db_session.get = AsyncMock(return_value=None)

        payload = {
            "experiment_id": str(uuid4()),
            "suite_id": str(uuid4()),
            "agent_endpoint": "https://agent.example.com",
        }
        response = test_client.post("/api/v1/m2/evaluation-runs", json=payload)
        assert response.status_code == 400

        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "EXPERIMENT_NOT_FOUND"

    def test_create_missing_agent_endpoint(self, test_client) -> None:
        """agent_endpoint 누락 -> 422."""
        payload = {
            "experiment_id": str(uuid4()),
            "suite_id": str(uuid4()),
        }
        response = test_client.post("/api/v1/m2/evaluation-runs", json=payload)
        assert response.status_code == 422


# ==============================================================================
# GET /evaluation-runs — 목록 조회
# ==============================================================================


class TestListEvaluationRunsAPI:
    """GET /api/v1/m2/evaluation-runs 통합 테스트."""

    def test_list_success(self, test_client, mock_db_session) -> None:
        """정상 목록 조회 -> 200."""
        now = datetime.now(timezone.utc)
        record1 = MagicMock()
        record1.id = uuid4()
        record1.experiment_id = uuid4()
        record1.suite_id = uuid4()
        record1.agent_endpoint = "https://agent1.example.com"
        record1.status = "completed"
        record1.aggregate_metrics = {"context_precision": 0.85}
        record1.total_cases = 10
        record1.passed_cases = 8
        record1.security_findings_count = 1
        record1.artifact_path = "results/r1.json"
        record1.started_at = now
        record1.completed_at = now
        record1.created_at = now

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [record1]
        mock_db_session.execute = AsyncMock(return_value=mock_result)

        response = test_client.get("/api/v1/m2/evaluation-runs")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert len(body["data"]) == 1
        assert body["data"][0]["status"] == "completed"

    def test_list_with_experiment_filter(self, test_client, mock_db_session) -> None:
        """experiment_id 필터 -> 200."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)

        exp_id = uuid4()
        response = test_client.get(f"/api/v1/m2/evaluation-runs?experiment_id={exp_id}")
        assert response.status_code == 200

        body = response.json()
        assert body["data"] == []


# ==============================================================================
# GET /evaluation-runs/{run_id} — 단일 조회
# ==============================================================================


class TestGetEvaluationRunAPI:
    """GET /api/v1/m2/evaluation-runs/{run_id} 통합 테스트."""

    def test_get_success(self, test_client, mock_db_session) -> None:
        """정상 조회 -> 200."""
        now = datetime.now(timezone.utc)
        run_id = uuid4()
        record = MagicMock()
        record.id = run_id
        record.experiment_id = uuid4()
        record.suite_id = uuid4()
        record.agent_endpoint = "https://agent.example.com"
        record.status = "completed"
        record.aggregate_metrics = {"context_precision": 0.9}
        record.total_cases = 5
        record.passed_cases = 5
        record.security_findings_count = 0
        record.artifact_path = "results/run.json"
        record.started_at = now
        record.completed_at = now
        record.created_at = now

        mock_db_session.get = AsyncMock(return_value=record)

        response = test_client.get(f"/api/v1/m2/evaluation-runs/{run_id}")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["id"] == str(run_id)
        assert body["data"]["total_cases"] == 5

    def test_get_not_found(self, test_client, mock_db_session) -> None:
        """존재하지 않는 run_id -> 400 + EVALUATION_RUN_NOT_FOUND."""
        mock_db_session.get = AsyncMock(return_value=None)

        response = test_client.get(f"/api/v1/m2/evaluation-runs/{uuid4()}")
        assert response.status_code == 400

        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "EVALUATION_RUN_NOT_FOUND"


# ==============================================================================
# POST /evaluation-runs/{run_id}/complete — 완료 상태 반영
# ==============================================================================


class TestCompleteEvaluationRunAPI:
    """POST /api/v1/m2/evaluation-runs/{run_id}/complete 통합 테스트."""

    def test_complete_success(self, test_client, mock_db_session) -> None:
        """정상 완료 반영 -> 200 + completed 상태."""
        now = datetime.now(timezone.utc)
        run_id = uuid4()
        record = MagicMock()
        record.id = run_id
        record.experiment_id = uuid4()
        record.suite_id = uuid4()
        record.agent_endpoint = "https://agent.example.com"
        record.status = "pending"
        record.aggregate_metrics = None
        record.total_cases = 0
        record.passed_cases = 0
        record.security_findings_count = 0
        record.artifact_path = None
        record.started_at = None
        record.completed_at = None
        record.created_at = now

        async def mock_get(model, lookup_id):
            if lookup_id == run_id:
                return record
            return None

        async def mock_refresh(refreshed_record):
            refreshed_record.status = "completed"
            refreshed_record.aggregate_metrics = {"context_precision": 0.91}
            refreshed_record.total_cases = 3
            refreshed_record.passed_cases = 2
            refreshed_record.completed_at = now

        mock_db_session.get = AsyncMock(side_effect=mock_get)
        mock_db_session.refresh = mock_refresh

        payload = {
            "aggregate_metrics": {
                "context_precision": 0.91,
                "context_recall": 0.72,
                "answer_relevancy": 0.88,
                "faithfulness": 0.94,
            },
            "total_cases": 3,
            "passed_cases": 2,
        }
        response = test_client.post(f"/api/v1/m2/evaluation-runs/{run_id}/complete", json=payload)
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["id"] == str(run_id)
        assert body["data"]["status"] == "completed"
        assert body["data"]["total_cases"] == 3
        assert body["data"]["passed_cases"] == 2

    def test_complete_not_found(self, test_client, mock_db_session) -> None:
        """존재하지 않는 run_id -> 400 + EVALUATION_RUN_NOT_FOUND."""
        mock_db_session.get = AsyncMock(return_value=None)

        payload = {
            "aggregate_metrics": {
                "context_precision": 0.91,
                "context_recall": 0.72,
                "answer_relevancy": 0.88,
                "faithfulness": 0.94,
            },
            "total_cases": 3,
            "passed_cases": 2,
        }
        response = test_client.post(f"/api/v1/m2/evaluation-runs/{uuid4()}/complete", json=payload)
        assert response.status_code == 400

        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "EVALUATION_RUN_NOT_FOUND"


# ==============================================================================
# GET /suites — TestSuite 목록 조회
# ==============================================================================


class TestListSuitesAPI:
    """GET /api/v1/m2/suites 통합 테스트."""

    def test_list_suites_success(self, test_client, mock_db_session) -> None:
        """정상 목록 조회 -> 200 + TestSuiteListItem 리스트."""
        now = datetime.now(timezone.utc)
        record1 = MagicMock()
        record1.id = uuid4()
        record1.name = "Suite A"
        record1.total_cases = 10
        record1.created_at = now
        record1.system_prompt = None
        record1.source_document_path = None

        record2 = MagicMock()
        record2.id = uuid4()
        record2.name = "Suite B"
        record2.total_cases = 5
        record2.created_at = now
        record2.system_prompt = "테스트 프롬프트"
        record2.source_document_path = "datasets/exp1/docs.pdf"

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [record1, record2]
        mock_db_session.execute = AsyncMock(return_value=mock_result)

        response = test_client.get("/api/v1/m2/suites")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert len(body["data"]) == 2
        assert body["data"][0]["name"] == "Suite A"
        assert body["data"][0]["source_document_path"] is None
        assert body["data"][1]["total_cases"] == 5
        assert body["data"][1]["source_document_path"] == "datasets/exp1/docs.pdf"

    def test_list_suites_empty(self, test_client, mock_db_session) -> None:
        """빈 목록 -> 200 + 빈 리스트."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)

        response = test_client.get("/api/v1/m2/suites")
        assert response.status_code == 200

        body = response.json()
        assert body["data"] == []


# ==============================================================================
# APIResponse 형식 검증
# ==============================================================================


class TestEvaluationRunAPIResponseFormat:
    """evaluation-runs 관련 응답이 APIResponse 형식을 따르는지 검증."""

    def test_success_response_format(self, test_client, mock_db_session) -> None:
        """성공 응답: status, data, metadata 키 포함."""
        now = datetime.now(timezone.utc)
        record = MagicMock()
        record.id = uuid4()
        record.experiment_id = uuid4()
        record.suite_id = uuid4()
        record.agent_endpoint = "https://agent.example.com"
        record.status = "pending"
        record.aggregate_metrics = None
        record.total_cases = 0
        record.passed_cases = 0
        record.security_findings_count = 0
        record.artifact_path = None
        record.started_at = None
        record.completed_at = None
        record.created_at = now

        mock_db_session.get = AsyncMock(return_value=record)

        response = test_client.get(f"/api/v1/m2/evaluation-runs/{record.id}")
        body = response.json()

        assert "status" in body
        assert "data" in body
        assert "metadata" in body

    def test_error_response_format(self, test_client, mock_db_session) -> None:
        """에러 응답: status, error 키 포함."""
        mock_db_session.get = AsyncMock(return_value=None)

        response = test_client.get(f"/api/v1/m2/evaluation-runs/{uuid4()}")
        body = response.json()

        assert "status" in body
        assert "error" in body
        assert body["status"] == "error"
