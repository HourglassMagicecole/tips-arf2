"""Transfer API 엔드포인트 단위 테스트.

POST /api/v1/transfer/testcases를 검증한다.
라우터 등록 검증도 이 파일에서 수행한다.

Mock 사용: get_db_session, get_autorag_adapter, get_cost_tracker, get_storage_adapter,
           get_settings (외부 서비스).
내부 모듈 (M1Service, TransferTestCasesRequest/Response, APIResponse) — 실제 객체 사용.
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_settings,
    get_storage_adapter,
)
from app.main import create_app
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


@pytest.fixture
def test_settings():
    """테스트용 Settings."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="test",
        s3_secret_key="test",
        s3_bucket_name="test-bucket",
    )


@pytest.fixture
def mock_db_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    # experiment_id 검증: 기본적으로 존재하는 것으로 설정
    s.get = AsyncMock(return_value=MagicMock())
    return s


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter mock."""
    return MagicMock(spec=AutoRAGAdapter)


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock."""
    return AsyncMock(spec=LLMCostTracker)


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock."""
    a = MagicMock(spec=StorageAdapter)
    a.upload.return_value = None
    a.default_bucket = "test-bucket"
    return a


@pytest.fixture
def client(test_settings, mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
    """FastAPI TestClient (DI override)."""
    app = create_app()

    async def override_db():
        yield mock_db_session

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag_adapter
    app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter
    return TestClient(app)


def _make_test_case(status: ValidationStatus = ValidationStatus.PASSED) -> dict:
    """TestCase JSON 직렬화 가능한 dict를 생성한다."""
    tc = TestCase(
        input=TestCaseInput(query="테스트 질문", context=["컨텍스트"]),
        expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
        test_type=TestType.TESTING,
        validation_status=status,
    )
    return tc.model_dump(mode="json")


class TestTransferTestcasesEndpoint:
    """POST /api/v1/transfer/testcases 엔드포인트 검증."""

    def test_success_mixed_cases(self, client) -> None:
        """정상 요청 (PASSED/FAILED 혼합) → 200 + TransferTestCasesResponse."""
        body = {
            "experiment_id": str(uuid4()),
            "suite_name": "테스트 전달",
            "test_cases": [
                _make_test_case(ValidationStatus.PASSED),
                _make_test_case(ValidationStatus.FAILED),
                _make_test_case(ValidationStatus.PASSED),
            ],
        }
        response = client.post("/api/v1/transfer/testcases", json=body)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["total_received"] == 3
        assert data["data"]["total_passed"] == 2
        assert data["data"]["total_excluded"] == 1

    def test_empty_test_cases_422(self, client) -> None:
        """빈 test_cases → 422 Validation Error."""
        body = {
            "experiment_id": str(uuid4()),
            "suite_name": "빈 리스트",
            "test_cases": [],
        }
        response = client.post("/api/v1/transfer/testcases", json=body)
        assert response.status_code == 422

    def test_all_failed_returns_error(self, client) -> None:
        """전부 FAILED → 400 에러 (NO_PASSED_TESTCASES)."""
        body = {
            "experiment_id": str(uuid4()),
            "suite_name": "전부 실패",
            "test_cases": [
                _make_test_case(ValidationStatus.FAILED),
                _make_test_case(ValidationStatus.FAILED),
            ],
        }
        response = client.post("/api/v1/transfer/testcases", json=body)
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NO_PASSED_TESTCASES"

    def test_experiment_not_found(self, client, mock_db_session) -> None:
        """experiment_id 미존재 → 400 에러 (EXPERIMENT_NOT_FOUND)."""
        mock_db_session.get = AsyncMock(return_value=None)
        body = {
            "experiment_id": str(uuid4()),
            "suite_name": "미존재 실험",
            "test_cases": [_make_test_case(ValidationStatus.PASSED)],
        }
        response = client.post("/api/v1/transfer/testcases", json=body)
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "EXPERIMENT_NOT_FOUND"

    def test_api_response_format(self, client) -> None:
        """APIResponse 형식 (status, data, metadata) 준수 검증."""
        body = {
            "experiment_id": str(uuid4()),
            "suite_name": "포맷 검증",
            "test_cases": [_make_test_case(ValidationStatus.PASSED)],
        }
        response = client.post("/api/v1/transfer/testcases", json=body)
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "data" in data
        assert "suite_id" in data["data"]
        assert "artifact_path" in data["data"]


class TestTransferRouterRegistration:
    """Transfer 라우터 등록 검증."""

    def test_transfer_router_registered(self) -> None:
        """transfer_router가 v1_router에 include되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        # 주석이 아닌 줄에서 transfer 포함 확인
        active_lines = [
            line for line in content.splitlines() if "transfer" in line.lower() and not line.strip().startswith("#")
        ]
        assert len(active_lines) > 0

    def test_transfer_endpoint_exists(self, client) -> None:
        """POST /api/v1/transfer/testcases 엔드포인트에 접근 가능하다."""
        # 빈 body로 422가 오더라도 엔드포인트는 존재하는 것
        response = client.post("/api/v1/transfer/testcases", json={})
        assert response.status_code != 404
