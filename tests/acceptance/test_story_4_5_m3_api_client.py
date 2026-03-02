"""Story 4.5 인수 테스트 -- M3ApiClient HTTP 클라이언트 검증.

AC 전체: M3ApiClient가 _BaseApiClient를 상속하며, 8개 API 메서드가
올바른 엔드포인트/HTTP 메서드를 호출하는지 검증한다.

Tests verify:
  - M3ApiClient 클래스 존재 및 _BaseApiClient 상속 (DI 배선)
  - 기본 base_url, 환경변수 오버라이드, timeout 설정 (connect=30, read=300)
  - 각 메서드별 HTTP 엔드포인트/메서드 매핑 정확성
  - download_optimization_yaml: JSON이 아닌 raw bytes 반환
  - HTTP 에러/네트워크 에러 시 ApiClientError 변환
  - frontend/api_client.py 금지 import 검증 (fatal_implications #9)

Mock: httpx.Client (외부 HTTP 호출) -- MagicMock (AI-P2: 메서드별 autospec 불요,
      httpx.Client는 동적 인터페이스).
Internal: 실제 객체 사용.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# 헬퍼
# ==============================================================================


def _make_ok_response(json_data: dict) -> MagicMock:
    """정상 200 응답 Mock을 생성한다."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


def _make_bytes_response(content: bytes, content_type: str = "application/x-yaml") -> MagicMock:
    """바이너리 응답 Mock을 생성한다 (YAML 다운로드용)."""
    resp = MagicMock()
    resp.status_code = 200
    resp.content = content
    resp.headers = {"content-type": content_type}
    resp.raise_for_status.return_value = None
    return resp


@pytest.fixture
def mock_httpx_client():
    """httpx.Client mock을 반환한다."""
    return MagicMock()


@pytest.fixture
def m3_api_client(mock_httpx_client):
    """Mock httpx.Client를 사용하는 M3ApiClient를 반환한다."""
    from frontend.api_client import M3ApiClient

    with patch("frontend.api_client.httpx.Client", return_value=mock_httpx_client):
        client = M3ApiClient()
    return client


# ==============================================================================
# DI 배선: M3ApiClient 존재 및 상속 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientDIWiring:
    """DI: M3ApiClient가 _BaseApiClient를 상속하며 올바르게 구성되는지 검증."""

    def test_m3_api_client_importable(self) -> None:
        """[P0] M3ApiClient 클래스를 import할 수 있다."""
        from frontend.api_client import M3ApiClient

        assert M3ApiClient is not None

    def test_m3_api_client_inherits_base(self) -> None:
        """[P0] M3ApiClient가 _BaseApiClient를 상속한다."""
        from frontend.api_client import M3ApiClient, _BaseApiClient

        assert issubclass(M3ApiClient, _BaseApiClient)

    def test_m3_api_client_has_handle_response(self) -> None:
        """[P0] M3ApiClient가 _handle_response 메서드를 상속받는다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "_handle_response")
        assert callable(M3ApiClient._handle_response)

    def test_m3_api_client_has_request(self) -> None:
        """[P0] M3ApiClient가 _request 메서드를 상속받는다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "_request")
        assert callable(M3ApiClient._request)


# ==============================================================================
# 초기화 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientInit:
    """M3ApiClient 초기화 및 설정 검증."""

    def test_default_base_url(self) -> None:
        """[P0] M3ApiClient 기본 base_url은 http://localhost:8000이다."""
        from frontend.api_client import M3ApiClient

        with patch("frontend.api_client.httpx.Client"):
            client = M3ApiClient()
            assert client.base_url == "http://localhost:8000"

    def test_env_override_base_url(self) -> None:
        """[P0] API_BASE_URL 환경 변수로 base_url을 오버라이드할 수 있다."""
        from frontend.api_client import M3ApiClient

        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M3ApiClient()
            assert client.base_url == "http://custom:9000"

    def test_timeout_configured_with_long_read(self) -> None:
        """[P0] httpx.Client에 timeout이 설정된다 (read=300s, 최적화 장시간 소요)."""
        from frontend.api_client import M3ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_cls:
            M3ApiClient()
            mock_cls.assert_called_once()
            kwargs = mock_cls.call_args.kwargs
            assert "timeout" in kwargs
            timeout = kwargs["timeout"]
            # httpx.Timeout 객체이거나 숫자(float)일 수 있음
            import httpx

            if isinstance(timeout, httpx.Timeout):
                assert timeout.read == 300.0
                assert timeout.connect == 30.0

    def test_client_attribute_is_httpx_client(self) -> None:
        """[P0] M3ApiClient.client가 httpx.Client 인스턴스(mock)로 설정된다."""
        from frontend.api_client import M3ApiClient

        mock_client = MagicMock()
        with patch("frontend.api_client.httpx.Client", return_value=mock_client):
            api_client = M3ApiClient()
            assert api_client.client is mock_client


# ==============================================================================
# 메서드별 HTTP 호출 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientMethods:
    """M3ApiClient 각 메서드의 HTTP 호출 검증."""

    def test_get_pipeline_registry(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] get_pipeline_registry가 GET /api/v1/m3/pipeline/registry를 호출한다."""
        expected = {"status": "success", "data": {"nodes": {}}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_api_client.get_pipeline_registry()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/m3/pipeline/registry" in str(call_args)
        assert result["status"] == "success"

    def test_create_pipeline_config(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] create_pipeline_config가 POST /api/v1/m3/pipeline/config를 호출한다."""
        expected = {"status": "success", "data": {"s3_path": "configs/abc.yaml"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        request = {"experiment_id": "exp-1", "nodes": []}
        result = m3_api_client.create_pipeline_config(request)

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m3/pipeline/config" in str(call_args)
        assert call_args.kwargs.get("json") == request
        assert result["data"]["s3_path"] == "configs/abc.yaml"

    def test_start_optimization(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] start_optimization이 POST /api/v1/m3/optimization/start를 호출한다."""
        expected = {"status": "success", "data": {"task_id": "celery-opt-123"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        request = {"experiment_id": "exp-1", "config_s3_path": "configs/abc.yaml"}
        result = m3_api_client.start_optimization(request)

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m3/optimization/start" in str(call_args)
        assert result["data"]["task_id"] == "celery-opt-123"

    def test_get_optimization_status(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] get_optimization_status가 GET /api/v1/m3/optimization/task/{task_id}/status를 호출한다."""
        expected = {
            "status": "success",
            "data": {"state": "PROGRESS", "progress": {"current": 5, "total": 10}},
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_api_client.get_optimization_status("task-abc")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "task-abc" in str(call_args)
        assert "/api/v1/m3/optimization/task/" in str(call_args)
        assert result["data"]["state"] == "PROGRESS"

    def test_get_optimization_run(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] get_optimization_run이 GET /api/v1/m3/optimization/{id}를 호출한다."""
        expected = {"status": "success", "data": {"id": "run-abc", "status": "completed"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_api_client.get_optimization_run("run-abc")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "run-abc" in str(call_args)
        assert result["data"]["status"] == "completed"

    def test_get_optimization_report(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] get_optimization_report가 GET /api/v1/m3/optimization/{id}/report를 호출한다."""
        expected = {
            "status": "success",
            "data": {
                "optimization_run_id": "run-abc",
                "total_trials": 10,
                "best_trial_id": 3,
                "improvement_rate": 12.5,
            },
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_api_client.get_optimization_report("run-abc")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "run-abc" in str(call_args)
        assert "report" in str(call_args)
        assert result["data"]["improvement_rate"] == 12.5

    def test_list_experiments(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] list_experiments가 GET /api/v1/experiments를 호출한다."""
        expected = {"status": "success", "data": {"experiments": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_api_client.list_experiments()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/experiments" in str(call_args)
        assert result["data"]["total"] == 0


# ==============================================================================
# YAML 다운로드 특수 처리 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientYamlDownload:
    """download_optimization_yaml 메서드 검증: JSON이 아닌 raw bytes 반환."""

    def test_download_returns_bytes(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] download_optimization_yaml이 bytes를 반환한다."""
        yaml_content = b"node_lines:\n  - node_type: retrieval\n"
        mock_httpx_client.get.return_value = _make_bytes_response(yaml_content)

        result = m3_api_client.download_optimization_yaml("run-abc")

        assert isinstance(result, bytes)
        assert result == yaml_content

    def test_download_calls_correct_endpoint(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] download_optimization_yaml이 /report/download 엔드포인트를 호출한다."""
        mock_httpx_client.get.return_value = _make_bytes_response(b"yaml content")

        m3_api_client.download_optimization_yaml("run-xyz")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "run-xyz" in str(call_args)
        assert "report/download" in str(call_args)

    def test_download_http_error_raises_api_client_error(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] YAML 다운로드 시 HTTP 에러가 ApiClientError로 변환된다."""
        import httpx

        from frontend.api_client import ApiClientError

        error_resp = MagicMock()
        error_resp.status_code = 404
        error_resp.json.return_value = {"error": {"message": "Not found"}}
        error_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Not Found", request=MagicMock(), response=error_resp
        )
        mock_httpx_client.get.return_value = error_resp

        with pytest.raises(ApiClientError) as exc_info:
            m3_api_client.download_optimization_yaml("nonexistent-id")

        assert exc_info.value.status_code == 404

    def test_download_network_error_raises_api_client_error(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] YAML 다운로드 시 네트워크 에러가 ApiClientError로 변환된다."""
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(ApiClientError) as exc_info:
            m3_api_client.download_optimization_yaml("run-abc")

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message


# ==============================================================================
# HTTP 에러 처리 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientErrorHandling:
    """M3ApiClient HTTP 에러 시 ApiClientError 변환 검증."""

    def test_http_error_json_response(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] JSON 에러 응답에서 message를 추출한다."""
        import httpx

        from frontend.api_client import ApiClientError

        error_resp = MagicMock()
        error_resp.status_code = 400
        error_resp.json.return_value = {"error": {"message": "Invalid config", "code": "BAD"}}
        error_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Request", request=MagicMock(), response=error_resp
        )
        mock_httpx_client.post.return_value = error_resp

        with pytest.raises(ApiClientError) as exc_info:
            m3_api_client.start_optimization({})

        assert exc_info.value.status_code == 400
        assert "Invalid config" in exc_info.value.message

    def test_network_error_raises_api_client_error(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] 네트워크 에러(ConnectError)가 ApiClientError(status_code=0)로 변환된다."""
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(ApiClientError) as exc_info:
            m3_api_client.get_pipeline_registry()

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message

    def test_timeout_error_raises_api_client_error(self, m3_api_client, mock_httpx_client) -> None:
        """[P0] 타임아웃 에러(ReadTimeout)가 ApiClientError(status_code=0)로 변환된다."""
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ReadTimeout("Read timed out")

        with pytest.raises(ApiClientError) as exc_info:
            m3_api_client.get_optimization_status("task-abc")

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message


# ==============================================================================
# 금지 import 검증 (fatal_implications #9)
# ==============================================================================


@pytest.mark.acceptance
class TestM3ApiClientForbiddenImports:
    """frontend/api_client.py 금지 import 검증."""

    def test_api_client_no_forbidden_imports(self) -> None:
        """[P0] frontend/api_client.py에서 금지 import가 없다 (fatal_implications #9)."""
        source_file = PROJECT_ROOT / "frontend" / "api_client.py"
        content = source_file.read_text()
        forbidden_patterns = [
            "from core.database",
            "from core.adapters",
            "from core.models",
            "import sqlalchemy",
            "import boto3",
        ]
        for pattern in forbidden_patterns:
            assert (
                pattern not in content
            ), f"frontend/api_client.py must NOT contain '{pattern}' (fatal_implications #9)"
