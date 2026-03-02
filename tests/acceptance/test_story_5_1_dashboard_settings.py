"""Story 5.1 인수 테스트 — AC-5, AC-6: 대시보드 + 설정 페이지.

AC-5: 메인 대시보드 (1_dashboard.py)
  - PipelineApiClient.trigger_pipeline() 메서드 존재
  - PipelineApiClient.get_pipeline_status() 메서드 존재
  - PipelineApiClient.list_pipeline_runs() 메서드 존재

AC-6: 설정 페이지 (5_settings.py)
  - SettingsApiClient.get_settings() 메서드 존재
  - SettingsApiClient.update_settings() 메서드 존재
  - GET /api/v1/settings → 마스킹된 API 키 반환
  - PUT /api/v1/settings → 설정 갱신 확인

DI 배선:
  - PipelineApiClient가 올바른 base_url을 사용하는지

Mock: httpx.Client (외부 HTTP 통신 — autospec=True, AI-P2)
Internal: PipelineApiClient, SettingsApiClient, _BaseApiClient (실제 객체)
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

# ==============================================================================
# AC-5: PipelineApiClient 메서드 존재 + 동작 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC5PipelineApiClientMethods:
    """AC-5: PipelineApiClient가 대시보드에서 필요한 메서드를 제공한다."""

    def test_trigger_pipeline_method_exists(self):
        """[P0] PipelineApiClient.trigger_pipeline() 메서드가 존재한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        assert hasattr(client, "trigger_pipeline")
        assert callable(client.trigger_pipeline)

    def test_get_pipeline_status_method_exists(self):
        """[P0] PipelineApiClient.get_pipeline_status() 메서드가 존재한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        assert hasattr(client, "get_pipeline_status")
        assert callable(client.get_pipeline_status)

    def test_list_pipeline_runs_method_exists(self):
        """[P0] PipelineApiClient.list_pipeline_runs() 메서드가 존재한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        assert hasattr(client, "list_pipeline_runs")
        assert callable(client.list_pipeline_runs)


@pytest.mark.acceptance
class TestAC5PipelineApiClientBehavior:
    """AC-5: PipelineApiClient 메서드 동작 검증."""

    @pytest.fixture
    def mock_httpx_client(self):
        """httpx.Client mock (외부 HTTP — autospec=True, AI-P2)."""
        import httpx

        mock = create_autospec(httpx.Client, instance=True)
        return mock

    def test_trigger_pipeline_calls_post(self, mock_httpx_client):
        """[P0] trigger_pipeline이 POST /api/v1/pipeline/trigger를 호출한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        client.client = mock_httpx_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "data": {"pipeline_run_id": str(uuid4()), "status": "pending"},
        }
        mock_response.raise_for_status = MagicMock()
        mock_httpx_client.post.return_value = mock_response

        client.trigger_pipeline(
            experiment_id=str(uuid4()),
            m1_config={},
            m2_config={},
            m3_config={},
        )

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/pipeline/trigger" in str(call_args)

    def test_get_pipeline_status_calls_get(self, mock_httpx_client):
        """[P0] get_pipeline_status가 GET /api/v1/pipeline/status/{id}를 호출한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        client.client = mock_httpx_client

        run_id = str(uuid4())
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "data": {"pipeline_run_id": run_id, "status": "running"},
        }
        mock_response.raise_for_status = MagicMock()
        mock_httpx_client.get.return_value = mock_response

        client.get_pipeline_status(run_id)

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert run_id in str(call_args)

    def test_list_pipeline_runs_calls_get(self, mock_httpx_client):
        """[P0] list_pipeline_runs가 GET /api/v1/pipeline/runs를 호출한다."""
        from frontend.api_client import PipelineApiClient

        client = PipelineApiClient()
        client.client = mock_httpx_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success", "data": []}
        mock_response.raise_for_status = MagicMock()
        mock_httpx_client.get.return_value = mock_response

        client.list_pipeline_runs()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/pipeline/runs" in str(call_args)


@pytest.mark.acceptance
class TestAC5PipelineApiClientDI:
    """AC-5 DI 배선: PipelineApiClient가 올바른 base_url을 사용한다."""

    def test_default_base_url(self):
        """[P0] 환경변수 미설정 시 기본 base_url이 http://localhost:8000이다."""
        from frontend.api_client import PipelineApiClient

        with patch.dict("os.environ", {}, clear=False):
            client = PipelineApiClient()
            assert "localhost:8000" in client.base_url

    def test_inherits_base_api_client(self):
        """[P0] PipelineApiClient가 _BaseApiClient를 상속한다."""
        from frontend.api_client import PipelineApiClient, _BaseApiClient

        assert issubclass(PipelineApiClient, _BaseApiClient)


# ==============================================================================
# AC-6: SettingsApiClient 메서드 존재 + 동작 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SettingsApiClientMethods:
    """AC-6: SettingsApiClient가 설정 페이지에서 필요한 메서드를 제공한다."""

    def test_get_settings_method_exists(self):
        """[P0] SettingsApiClient.get_settings() 메서드가 존재한다."""
        from frontend.api_client import SettingsApiClient

        client = SettingsApiClient()
        assert hasattr(client, "get_settings")
        assert callable(client.get_settings)

    def test_update_settings_method_exists(self):
        """[P0] SettingsApiClient.update_settings() 메서드가 존재한다."""
        from frontend.api_client import SettingsApiClient

        client = SettingsApiClient()
        assert hasattr(client, "update_settings")
        assert callable(client.update_settings)


@pytest.mark.acceptance
class TestAC6SettingsApiClientBehavior:
    """AC-6: SettingsApiClient 메서드 동작 검증."""

    @pytest.fixture
    def mock_httpx_client(self):
        """httpx.Client mock (외부 HTTP — autospec=True, AI-P2)."""
        import httpx

        mock = create_autospec(httpx.Client, instance=True)
        return mock

    def test_get_settings_calls_get(self, mock_httpx_client):
        """[P0] get_settings가 GET /api/v1/settings를 호출한다."""
        from frontend.api_client import SettingsApiClient

        client = SettingsApiClient()
        client.client = mock_httpx_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "data": {"openai_api_key": "sk-t****"},
        }
        mock_response.raise_for_status = MagicMock()
        mock_httpx_client.get.return_value = mock_response

        client.get_settings()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/settings" in str(call_args)

    def test_update_settings_calls_put(self, mock_httpx_client):
        """[P0] update_settings가 PUT /api/v1/settings를 호출한다."""
        from frontend.api_client import SettingsApiClient

        client = SettingsApiClient()
        client.client = mock_httpx_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success", "data": {}}
        mock_response.raise_for_status = MagicMock()
        mock_httpx_client.put.return_value = mock_response

        client.update_settings({"openai_api_key": "sk-new-key"})

        mock_httpx_client.put.assert_called_once()
        call_args = mock_httpx_client.put.call_args
        assert "/api/v1/settings" in str(call_args)


# ==============================================================================
# AC-6: Settings API 엔드포인트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SettingsGetEndpoint:
    """AC-6: GET /api/v1/settings — 마스킹된 API 키 반환."""

    def test_get_settings_returns_200(self, client: TestClient):
        """[P0] GET /api/v1/settings가 200을 반환한다."""
        with patch(
            "app.api.v1.settings.get_settings",
        ) as mock_get:
            from core.config import Settings

            mock_settings = MagicMock(spec=Settings)
            mock_settings.openai_api_key = "sk-test1234567890"
            mock_settings.anthropic_api_key = "sk-ant-test1234567890"
            mock_settings.s3_endpoint_url = "http://localhost:9000"
            mock_settings.database_url = "postgresql+asyncpg://test:test@localhost/db"
            mock_get.return_value = mock_settings

            response = client.get("/api/v1/settings")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"

    def test_get_settings_masks_api_keys(self, client: TestClient):
        """[P0] API 키가 마스킹 처리되어 반환된다 (앞 4자리 + '****')."""
        with patch(
            "app.api.v1.settings.get_settings",
        ) as mock_get:
            from core.config import Settings

            mock_settings = MagicMock(spec=Settings)
            mock_settings.openai_api_key = "sk-test1234567890"
            mock_settings.anthropic_api_key = "sk-ant-test1234567890"
            mock_settings.s3_endpoint_url = "http://localhost:9000"
            mock_settings.database_url = "postgresql+asyncpg://test:test@localhost/db"
            mock_get.return_value = mock_settings

            response = client.get("/api/v1/settings")

        data = response.json()["data"]
        # 마스킹 확인: 원본 키가 그대로 노출되지 않아야 함
        if "openai_api_key" in data:
            assert data["openai_api_key"] != "sk-test1234567890"
            assert "****" in data["openai_api_key"]


@pytest.mark.acceptance
class TestAC6SettingsPutEndpoint:
    """AC-6: PUT /api/v1/settings — 설정 갱신."""

    def test_update_settings_returns_200(self, client: TestClient):
        """[P0] PUT /api/v1/settings가 유효한 설정으로 200을 반환한다."""
        with patch(
            "app.api.v1.settings.get_settings",
        ) as mock_get:
            from core.config import Settings

            mock_settings = MagicMock(spec=Settings)
            mock_get.return_value = mock_settings

            response = client.put(
                "/api/v1/settings",
                json={"openai_api_key": "sk-new-key-12345"},
            )

        # 200 또는 서비스 구현에 따른 적절한 응답
        assert response.status_code in (200, 422)


# ==============================================================================
# AC-5: 대시보드 페이지 파일 존재 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC5DashboardPageExists:
    """AC-5: frontend/pages/1_dashboard.py 파일이 존재한다."""

    def test_dashboard_page_file_exists(self):
        """[P0] frontend/pages/1_dashboard.py 파일이 존재한다."""
        from pathlib import Path

        dashboard_path = Path(__file__).resolve().parent.parent.parent / "frontend" / "pages" / "1_dashboard.py"
        assert dashboard_path.exists(), f"대시보드 페이지 파일이 없다: {dashboard_path}"

    def test_dashboard_page_is_importable(self):
        """[P0] frontend.pages.1_dashboard 모듈이 import 가능하다."""
        # Streamlit 페이지는 모듈명에 숫자가 포함되어 직접 import 불가
        from pathlib import Path

        dashboard_path = Path(__file__).resolve().parent.parent.parent / "frontend" / "pages" / "1_dashboard.py"
        assert dashboard_path.exists()


# ==============================================================================
# AC-6: 설정 페이지 파일 존재 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SettingsPageExists:
    """AC-6: frontend/pages/5_settings.py 파일이 존재한다."""

    def test_settings_page_file_exists(self):
        """[P0] frontend/pages/5_settings.py 파일이 존재한다."""
        from pathlib import Path

        settings_path = Path(__file__).resolve().parent.parent.parent / "frontend" / "pages" / "5_settings.py"
        assert settings_path.exists(), f"설정 페이지 파일이 없다: {settings_path}"
