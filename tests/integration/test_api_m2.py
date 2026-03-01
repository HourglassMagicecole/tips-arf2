"""M2 API 통합 테스트.

Task 8: FastAPI TestClient를 사용한 M2 엔드포인트 통합 테스트.
StorageAdapter와 DB 세션은 dependency_overrides로 교체.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_storage_adapter
from app.main import create_app
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestSuite,
    TestType,
    ValidationStatus,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock for DI override."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "tips-arf2"
    adapter.upload.return_value = None
    adapter.delete.return_value = None
    return adapter


@pytest.fixture
def mock_db_session():
    """AsyncSession mock for DI override."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def sample_suite():
    """테스트용 TestSuite."""
    return TestSuite(
        name="API Test Suite",
        test_cases=[
            TestCase(
                input=TestCaseInput(query="질문1", context=["문서1"]),
                expected_output=TestCaseExpectedOutput(response="응답1"),
                test_type=TestType.TESTING,
                validation_status=ValidationStatus.PASSED,
                metadata=TestCaseMetadata(domain="교육"),
            ),
            TestCase(
                input=TestCaseInput(query="질문2", context=["문서2"]),
                expected_output=TestCaseExpectedOutput(response="응답2"),
                test_type=TestType.SECURITY,
                validation_status=ValidationStatus.FAILED,
                metadata=TestCaseMetadata(domain="금융"),
            ),
        ],
    )


@pytest.fixture
def suite_record():
    """TestSuiteRecord mock."""
    record = MagicMock()
    record.id = uuid4()
    record.name = "API Test Suite"
    record.artifact_path = f"test-suites/{record.id}.json"
    record.total_cases = 2
    record.created_at = MagicMock()
    return record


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
# GET /suites/{suite_id}
# ==============================================================================


class TestGetSuiteAPI:
    """GET /api/v1/m2/suites/{suite_id} 통합 테스트."""

    def test_get_suite_success(self, test_client, mock_db_session, mock_storage_adapter, sample_suite, suite_record):
        """정상 로딩 -> 200."""
        mock_db_session.get = AsyncMock(return_value=suite_record)
        mock_storage_adapter.download.return_value = sample_suite.model_dump_json().encode()

        response = test_client.get(f"/api/v1/m2/suites/{suite_record.id}")
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["suite_id"] == str(suite_record.id)
        assert body["data"]["total_cases"] == 2

    def test_get_suite_not_found(self, test_client, mock_db_session):
        """DB 레코드 없음 -> 400 + SUITE_NOT_FOUND."""
        mock_db_session.get = AsyncMock(return_value=None)

        response = test_client.get(f"/api/v1/m2/suites/{uuid4()}")
        assert response.status_code == 400

        body = response.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "SUITE_NOT_FOUND"


# ==============================================================================
# GET /suites/{suite_id}/summary
# ==============================================================================


class TestGetSuiteSummaryAPI:
    """GET /api/v1/m2/suites/{suite_id}/summary 통합 테스트."""

    def test_get_suite_summary(self, test_client, mock_db_session, mock_storage_adapter, sample_suite, suite_record):
        """요약 정보 -> 200 + type_distribution."""
        mock_db_session.get = AsyncMock(return_value=suite_record)
        mock_storage_adapter.download.return_value = sample_suite.model_dump_json().encode()

        response = test_client.get(f"/api/v1/m2/suites/{suite_record.id}/summary")
        assert response.status_code == 200

        body = response.json()
        assert body["data"]["total_cases"] == 2
        assert "type_distribution" in body["data"]


# ==============================================================================
# POST /suites/upload
# ==============================================================================


class TestUploadSuiteAPI:
    """POST /api/v1/m2/suites/upload 통합 테스트."""

    def test_upload_suite_success(self, test_client, mock_db_session, mock_storage_adapter):
        """유효한 업로드 -> 200."""
        mock_db_session.get = AsyncMock(return_value=MagicMock())  # Experiment 존재

        payload = {
            "experiment_id": str(uuid4()),
            "suite_name": "Upload Test",
            "test_suite": {
                "name": "Upload Test",
                "test_cases": [
                    {
                        "input": {"query": "q", "context": ["c"]},
                        "expected_output": {"response": "r"},
                        "test_type": "testing",
                    }
                ],
            },
        }

        response = test_client.post("/api/v1/m2/suites/upload", json=payload)
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["suite_id"] is not None
        assert "test-suites/" in body["data"]["artifact_path"]

    def test_upload_suite_empty_test_cases(self, test_client):
        """빈 test_cases -> 422."""
        payload = {
            "experiment_id": str(uuid4()),
            "suite_name": "Empty",
            "test_suite": {
                "name": "Empty",
                "test_cases": [],
            },
        }

        response = test_client.post("/api/v1/m2/suites/upload", json=payload)
        assert response.status_code == 422


# ==============================================================================
# POST /agent/test-connection
# ==============================================================================


class TestAgentConnectionAPI:
    """POST /api/v1/m2/agent/test-connection 통합 테스트."""

    def test_agent_connection_success(self, test_client):
        """httpx Mock -> 200 + reachable."""
        import httpx

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            response = test_client.post(
                "/api/v1/m2/agent/test-connection",
                json={
                    "url": "https://agent.example.com/api",
                    "api_key": "sk-1234abcdefgh",
                    "timeout_seconds": 10,
                },
            )

        assert response.status_code == 200
        body = response.json()
        assert body["data"]["reachable"] is True

    def test_agent_connection_invalid_url(self, test_client):
        """유효하지 않은 URL -> 422."""
        response = test_client.post(
            "/api/v1/m2/agent/test-connection",
            json={
                "url": "not-a-url",
                "api_key": "sk-test",
            },
        )
        assert response.status_code == 422


# ==============================================================================
# APIResponse 형식 검증
# ==============================================================================


class TestAPIResponseFormat:
    """모든 응답이 APIResponse 형식을 따르는지 검증."""

    def test_api_response_format_success(
        self, test_client, mock_db_session, mock_storage_adapter, sample_suite, suite_record
    ):
        """성공 응답: status, data, metadata 키 포함."""
        mock_db_session.get = AsyncMock(return_value=suite_record)
        mock_storage_adapter.download.return_value = sample_suite.model_dump_json().encode()

        response = test_client.get(f"/api/v1/m2/suites/{suite_record.id}")
        body = response.json()

        assert "status" in body
        assert "data" in body
        assert "metadata" in body

    def test_api_response_format_error(self, test_client, mock_db_session):
        """에러 응답: status, error 키 포함."""
        mock_db_session.get = AsyncMock(return_value=None)

        response = test_client.get(f"/api/v1/m2/suites/{uuid4()}")
        body = response.json()

        assert "status" in body
        assert "error" in body
        assert body["status"] == "error"
