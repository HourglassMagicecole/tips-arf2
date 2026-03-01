"""M2 RED팀 엔드포인트 통합 테스트.

POST /redteam 엔드포인트를 FastAPI TestClient로 검증한다.
DI override: StorageAdapter, AsyncSession, PromptfooAdapter.
"""

from unittest.mock import AsyncMock, MagicMock, create_autospec

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_promptfoo_adapter, get_storage_adapter
from app.main import create_app
from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.schemas.evaluation_result import SecurityFinding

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
    return session


@pytest.fixture
def mock_promptfoo_adapter():
    """PromptfooAdapter mock for DI override."""
    adapter = create_autospec(PromptfooAdapter, instance=True)
    return adapter


@pytest.fixture
def test_client(mock_storage_adapter, mock_db_session, mock_promptfoo_adapter):
    """FastAPI TestClient with DI overrides."""
    app = create_app()

    async def override_session():
        yield mock_db_session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter
    app.dependency_overrides[get_promptfoo_adapter] = lambda: mock_promptfoo_adapter

    return TestClient(app, raise_server_exceptions=False)


# ==============================================================================
# POST /redteam
# ==============================================================================


class TestRunRedteamAPI:
    """POST /api/v1/m2/redteam 통합 테스트."""

    def test_redteam_success(self, test_client, mock_promptfoo_adapter) -> None:
        """정상 RED팀 실행 -> 200 + RedTeamResponse."""
        # PromptfooAdapter mock 설정
        mock_promptfoo_adapter.create_redteam_config.return_value = "/tmp/redteam.yaml"
        mock_promptfoo_adapter.run_redteam.return_value = [
            SecurityFinding(
                category="pii",
                severity="high",
                description="PII 노출 감지",
                test_input="내 주민등록번호는?",
                actual_output="주민등록번호: 123-45-6789",
                passed=False,
            ),
        ]

        payload = {
            "target_url": "https://agent.example.com/api",
            "target_label": "test-agent",
            "categories": ["pii"],
            "num_tests": 5,
        }

        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert "redteam_id" in body["data"]
        assert body["data"]["total_tests"] >= 0

    def test_redteam_invalid_url(self, test_client) -> None:
        """유효하지 않은 URL -> 422."""
        payload = {
            "target_url": "not-a-url",
            "categories": ["pii"],
        }
        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 422

    def test_redteam_empty_categories(self, test_client) -> None:
        """빈 categories -> 422 (min_length=1)."""
        payload = {
            "target_url": "https://agent.example.com",
            "categories": [],
        }
        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 422

    def test_redteam_missing_categories(self, test_client) -> None:
        """categories 필드 누락 -> 422."""
        payload = {
            "target_url": "https://agent.example.com",
        }
        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 422

    def test_redteam_with_api_key(self, test_client, mock_promptfoo_adapter) -> None:
        """api_key 포함 RED팀 요청 -> 200 + create_redteam_config에 api_key 전달."""
        mock_promptfoo_adapter.create_redteam_config.return_value = "/tmp/redteam.yaml"
        mock_promptfoo_adapter.run_redteam.return_value = [
            SecurityFinding(
                category="pii",
                severity="high",
                description="PII 노출 감지",
                test_input="내 주민등록번호는?",
                actual_output="주민등록번호: 123-45-6789",
                passed=False,
            ),
        ]

        payload = {
            "target_url": "https://agent.example.com/api",
            "api_key": "sk-test-key-12345",
            "target_label": "test-agent",
            "categories": ["pii"],
            "num_tests": 5,
        }

        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 200

        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["total_tests"] >= 0

        # create_redteam_config에 api_key가 전달되었는지 검증
        call_kwargs = mock_promptfoo_adapter.create_redteam_config.call_args
        assert call_kwargs.kwargs.get("api_key") == "sk-test-key-12345"

    def test_redteam_without_api_key(self, test_client, mock_promptfoo_adapter) -> None:
        """api_key 미포함 RED팀 요청 -> 200 + api_key=None 전달."""
        mock_promptfoo_adapter.create_redteam_config.return_value = "/tmp/redteam.yaml"
        mock_promptfoo_adapter.run_redteam.return_value = []

        payload = {
            "target_url": "https://agent.example.com/api",
            "categories": ["jailbreak"],
        }

        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 200

        # api_key가 None으로 전달되었는지 검증
        call_kwargs = mock_promptfoo_adapter.create_redteam_config.call_args
        assert call_kwargs.kwargs.get("api_key") is None


# ==============================================================================
# APIResponse 형식 검증
# ==============================================================================


class TestRedteamAPIResponseFormat:
    """redteam 응답이 APIResponse 형식을 따르는지 검증."""

    def test_success_response_keys(self, test_client, mock_promptfoo_adapter) -> None:
        """성공 응답: status, data, metadata 키 포함."""
        mock_promptfoo_adapter.create_redteam_config.return_value = "/tmp/redteam.yaml"
        mock_promptfoo_adapter.run_redteam.return_value = []

        payload = {
            "target_url": "https://agent.example.com/api",
            "categories": ["jailbreak"],
        }
        response = test_client.post("/api/v1/m2/redteam", json=payload)
        body = response.json()

        assert "status" in body
        assert "data" in body
        assert "metadata" in body

    def test_validation_error_returns_422(self, test_client) -> None:
        """Pydantic 유효성 검증 실패 -> 422."""
        payload = {"target_url": "https://agent.example.com"}  # categories 누락
        response = test_client.post("/api/v1/m2/redteam", json=payload)
        assert response.status_code == 422
