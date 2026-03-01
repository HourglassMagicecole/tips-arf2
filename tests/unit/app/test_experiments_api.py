"""간이 실험 관리 API 단위 테스트.

GET /api/v1/experiments 목록 조회, POST /api/v1/experiments 생성,
빈 이름 시 422 에러를 검증한다.

Mock: DB 세션 (외부 인프라). 내부 스키마는 실제 객체 사용.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db_session, get_settings
from core.config import Settings


@pytest.fixture
def _test_settings(test_settings: Settings):
    """테스트용 Settings fixture를 반환한다."""
    return test_settings


@pytest.fixture
def mock_session():
    """Mock AsyncSession을 반환한다."""
    session = AsyncMock()
    return session


@pytest.fixture
def test_client(mock_session, _test_settings):
    """Experiments API용 TestClient를 반환한다."""
    from app.main import create_app

    application = create_app(settings=_test_settings)
    application.dependency_overrides[get_settings] = lambda: _test_settings

    async def _override_session():
        yield mock_session

    application.dependency_overrides[get_db_session] = _override_session
    return TestClient(application)


class TestListExperiments:
    """GET /api/v1/experiments 테스트."""

    def test_list_experiments_empty(self, test_client, mock_session) -> None:
        """빈 목록을 정상 조회한다."""
        # scalars().all() 체인 Mock
        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = []
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute.return_value = mock_result

        response = test_client.get("/api/v1/experiments")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["total"] == 0
        assert data["data"]["experiments"] == []

    def test_list_experiments_with_data(self, test_client, mock_session) -> None:
        """실험 데이터가 있을 때 목록을 반환한다."""
        exp_id = uuid4()
        mock_exp = MagicMock()
        mock_exp.id = exp_id
        mock_exp.name = "Test Experiment"
        mock_exp.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)

        mock_result = MagicMock()
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = [mock_exp]
        mock_result.scalars.return_value = mock_scalars
        mock_session.execute.return_value = mock_result

        response = test_client.get("/api/v1/experiments")
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["total"] == 1
        assert data["data"]["experiments"][0]["name"] == "Test Experiment"


class TestCreateExperiment:
    """POST /api/v1/experiments 테스트."""

    def test_create_experiment_success(self, test_client, mock_session) -> None:
        """실험을 정상 생성한다."""
        exp_id = uuid4()
        created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)

        # session.add는 호출만 되면 됨
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()

        # refresh 호출 시 experiment 객체 속성을 채워주도록 Mock
        async def _refresh(obj):
            obj.id = exp_id
            obj.created_at = created_at

        mock_session.refresh = AsyncMock(side_effect=_refresh)

        response = test_client.post(
            "/api/v1/experiments",
            json={"name": "New Experiment"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["name"] == "New Experiment"
        assert data["data"]["id"] == str(exp_id)

    def test_create_experiment_empty_name_422(self, test_client) -> None:
        """빈 이름은 422 에러를 반환한다."""
        response = test_client.post(
            "/api/v1/experiments",
            json={"name": ""},
        )
        assert response.status_code == 422

    def test_create_experiment_name_too_long_422(self, test_client) -> None:
        """255자 초과 이름은 422 에러를 반환한다."""
        response = test_client.post(
            "/api/v1/experiments",
            json={"name": "a" * 256},
        )
        assert response.status_code == 422

    def test_create_experiment_whitespace_only_name_422(self, test_client) -> None:
        """공백만으로 된 이름은 422 에러를 반환한다."""
        response = test_client.post(
            "/api/v1/experiments",
            json={"name": "   "},
        )
        assert response.status_code == 422

    def test_create_experiment_name_trimmed(self) -> None:
        """앞뒤 공백이 있는 이름이 trim되는지 확인."""
        from core.schemas.experiment import ExperimentCreateRequest

        req = ExperimentCreateRequest(name="  test experiment  ")
        assert req.name == "test experiment"
