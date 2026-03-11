"""M3ApiClient 단위 테스트.

Task 5.1: M3ApiClient HTTP 클라이언트 단위 테스트.
Mock 대상: httpx.Client (외부 HTTP 호출).
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from frontend.api_client import ApiClientError, M3ApiClient, _BaseApiClient

# ==============================================================================
# 헬퍼
# ==============================================================================


def _make_ok_response(json_data: dict) -> MagicMock:
    """정상 200 응답 Mock."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


def _make_bytes_response(content: bytes) -> MagicMock:
    """바이너리 응답 Mock (YAML 다운로드)."""
    resp = MagicMock()
    resp.status_code = 200
    resp.content = content
    resp.headers = {"content-type": "application/x-yaml"}
    resp.raise_for_status.return_value = None
    return resp


def _make_error_response(status_code: int, error_msg: str) -> MagicMock:
    """HTTP 에러 응답 Mock."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = {"error": {"message": error_msg, "code": "ERR"}}
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(error_msg, request=MagicMock(), response=resp)
    return resp


@pytest.fixture
def mock_httpx_client():
    """httpx.Client mock."""
    return MagicMock()


@pytest.fixture
def m3_client(mock_httpx_client):
    """Mock httpx.Client를 사용하는 M3ApiClient."""
    with patch("frontend.api_client.httpx.Client", return_value=mock_httpx_client):
        client = M3ApiClient()
    return client


# ==============================================================================
# 초기화 테스트
# ==============================================================================


class TestM3ApiClientInit:
    """M3ApiClient 초기화 검증."""

    def test_inherits_base_api_client(self) -> None:
        """M3ApiClient가 _BaseApiClient를 상속한다."""
        assert issubclass(M3ApiClient, _BaseApiClient)

    def test_default_base_url(self) -> None:
        """기본 base_url은 http://localhost:8000이다."""
        with patch("frontend.api_client.httpx.Client"):
            client = M3ApiClient()
        assert client.base_url == "http://localhost:8000"

    def test_env_override_base_url(self) -> None:
        """API_BASE_URL 환경변수로 base_url을 오버라이드한다."""
        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M3ApiClient()
        assert client.base_url == "http://custom:9000"

    def test_timeout_configuration(self) -> None:
        """timeout이 connect=30, read=300으로 설정된다."""
        with patch("frontend.api_client.httpx.Client") as mock_cls:
            M3ApiClient()
        kwargs = mock_cls.call_args.kwargs
        timeout = kwargs["timeout"]
        assert isinstance(timeout, httpx.Timeout)
        assert timeout.connect == 30.0
        assert timeout.read == 300.0


# ==============================================================================
# 정상 메서드 호출 테스트
# ==============================================================================


class TestM3ApiClientMethods:
    """M3ApiClient 각 메서드의 정상 HTTP 호출 검증."""

    def test_get_pipeline_registry(self, m3_client, mock_httpx_client) -> None:
        """get_pipeline_registry: GET /api/v1/m3/pipeline/registry."""
        expected = {"status": "success", "data": {"nodes": {}, "metrics": {}}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_client.get_pipeline_registry()

        mock_httpx_client.get.assert_called_once()
        assert "/api/v1/m3/pipeline/registry" in str(mock_httpx_client.get.call_args)
        assert result == expected

    def test_create_pipeline_config(self, m3_client, mock_httpx_client) -> None:
        """create_pipeline_config: POST /api/v1/m3/pipeline/config."""
        expected = {"status": "success", "data": {"s3_path": "configs/abc.yaml"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        request = {"nodes": [], "metrics": []}

        result = m3_client.create_pipeline_config(request)

        mock_httpx_client.post.assert_called_once()
        call_kwargs = mock_httpx_client.post.call_args.kwargs
        assert call_kwargs.get("json") == request
        assert result["data"]["s3_path"] == "configs/abc.yaml"

    def test_start_optimization(self, m3_client, mock_httpx_client) -> None:
        """start_optimization: POST /api/v1/m3/optimization/start."""
        expected = {"status": "success", "data": {"task_id": "task-123"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = m3_client.start_optimization({"config": {}})

        mock_httpx_client.post.assert_called_once()
        assert result["data"]["task_id"] == "task-123"

    def test_get_optimization_status(self, m3_client, mock_httpx_client) -> None:
        """get_optimization_status: GET /api/v1/m3/optimization/task/{task_id}/status."""
        expected = {"status": "success", "data": {"state": "PROGRESS"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_client.get_optimization_status("task-abc")

        mock_httpx_client.get.assert_called_once()
        assert "task-abc" in str(mock_httpx_client.get.call_args)
        assert result["data"]["state"] == "PROGRESS"

    def test_get_optimization_run(self, m3_client, mock_httpx_client) -> None:
        """get_optimization_run: GET /api/v1/m3/optimization/{id}."""
        expected = {"status": "success", "data": {"id": "run-1"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_client.get_optimization_run("run-1")

        mock_httpx_client.get.assert_called_once()
        assert "run-1" in str(mock_httpx_client.get.call_args)
        assert result["data"]["id"] == "run-1"

    def test_get_optimization_report(self, m3_client, mock_httpx_client) -> None:
        """get_optimization_report: GET /api/v1/m3/optimization/{id}/report."""
        expected = {"status": "success", "data": {"total_trials": 10}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_client.get_optimization_report("run-abc")

        mock_httpx_client.get.assert_called_once()
        assert "run-abc" in str(mock_httpx_client.get.call_args)
        assert "report" in str(mock_httpx_client.get.call_args)
        assert result["data"]["total_trials"] == 10

    def test_list_experiments(self, m3_client, mock_httpx_client) -> None:
        """list_experiments: GET /api/v1/experiments."""
        expected = {"status": "success", "data": {"experiments": []}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m3_client.list_experiments()

        mock_httpx_client.get.assert_called_once()
        assert "/api/v1/experiments" in str(mock_httpx_client.get.call_args)
        assert result == expected


# ==============================================================================
# YAML 다운로드 특수 처리 테스트
# ==============================================================================


class TestM3ApiClientYamlDownload:
    """download_optimization_yaml 메서드 검증."""

    def test_returns_bytes(self, m3_client, mock_httpx_client) -> None:
        """YAML 다운로드가 bytes를 반환한다."""
        yaml_content = b"best_config:\n  retrieval: bm25\n"
        mock_httpx_client.get.return_value = _make_bytes_response(yaml_content)

        result = m3_client.download_optimization_yaml("run-1")

        assert isinstance(result, bytes)
        assert result == yaml_content

    def test_calls_correct_endpoint(self, m3_client, mock_httpx_client) -> None:
        """올바른 다운로드 엔드포인트를 호출한다."""
        mock_httpx_client.get.return_value = _make_bytes_response(b"yaml")

        m3_client.download_optimization_yaml("run-xyz")

        call_args = mock_httpx_client.get.call_args
        assert "run-xyz" in str(call_args)
        assert "report/download" in str(call_args)

    def test_http_error_raises_api_client_error(self, m3_client, mock_httpx_client) -> None:
        """HTTP 에러 시 ApiClientError로 변환한다."""
        mock_httpx_client.get.return_value = _make_error_response(404, "Not found")

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.download_optimization_yaml("bad-id")

        assert exc_info.value.status_code == 404

    def test_network_error_raises_api_client_error(self, m3_client, mock_httpx_client) -> None:
        """네트워크 에러 시 ApiClientError(status_code=0)로 변환한다."""
        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.download_optimization_yaml("run-1")

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message


# ==============================================================================
# 에러 처리 테스트
# ==============================================================================


class TestM3ApiClientErrors:
    """M3ApiClient HTTP 에러 처리 검증."""

    def test_http_error_extracts_message(self, m3_client, mock_httpx_client) -> None:
        """JSON 에러 응답에서 message를 추출한다."""
        mock_httpx_client.post.return_value = _make_error_response(400, "Invalid config")

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.start_optimization({})

        assert exc_info.value.status_code == 400
        assert "Invalid config" in exc_info.value.message

    def test_network_error_on_get(self, m3_client, mock_httpx_client) -> None:
        """GET 메서드에서 네트워크 에러가 ApiClientError로 변환된다."""
        mock_httpx_client.get.side_effect = httpx.ConnectError("refused")

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.get_pipeline_registry()

        assert exc_info.value.status_code == 0

    def test_timeout_error(self, m3_client, mock_httpx_client) -> None:
        """타임아웃 에러가 ApiClientError로 변환된다."""
        mock_httpx_client.get.side_effect = httpx.ReadTimeout("Read timed out")

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.get_optimization_status("task-abc")

        assert exc_info.value.status_code == 0

    def test_non_json_error_response(self, m3_client, mock_httpx_client) -> None:
        """non-JSON 에러 응답에서도 안전하게 처리한다."""
        resp = MagicMock()
        resp.status_code = 500
        resp.json.side_effect = ValueError("No JSON")
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Internal Server Error", request=MagicMock(), response=resp
        )
        mock_httpx_client.get.return_value = resp

        with pytest.raises(ApiClientError) as exc_info:
            m3_client.get_optimization_run("run-1")

        assert exc_info.value.status_code == 500


# ==============================================================================
# get_data_hints 테스트 (Hotfix: m3-auto-paths)
# ==============================================================================


class TestListExperimentSuites:
    """GET /api/v1/m3/experiments/{id}/test-suites 검증."""

    def test_calls_correct_endpoint(self, m3_client, mock_httpx_client) -> None:
        """올바른 엔드포인트를 호출한다."""
        mock_httpx_client.get.return_value = _make_ok_response({"status": "success", "data": []})
        m3_client.list_experiment_suites("exp-123")
        mock_httpx_client.get.assert_called_with(
            "/api/v1/m3/experiments/exp-123/test-suites",
        )

    def test_returns_suites_list(self, m3_client, mock_httpx_client) -> None:
        """TestSuite 목록을 반환한다."""
        expected = {
            "status": "success",
            "data": [{"id": "s1", "name": "Suite 1", "source_document_path": "doc.txt"}],
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m3_client.list_experiment_suites("exp-123")
        assert len(result["data"]) == 1
        assert result["data"][0]["name"] == "Suite 1"


class TestGetDataHints:
    """GET /api/v1/m3/experiments/{id}/data-hints 검증."""

    def test_calls_correct_endpoint(self, m3_client, mock_httpx_client) -> None:
        """올바른 엔드포인트를 호출한다."""
        mock_httpx_client.get.return_value = _make_ok_response({"status": "success", "data": {"project_dir": "/data"}})
        m3_client.get_data_hints("exp-123")
        mock_httpx_client.get.assert_called_with(
            "/api/v1/m3/experiments/exp-123/data-hints",
        )

    def test_returns_hints_data(self, m3_client, mock_httpx_client) -> None:
        """힌트 데이터를 정상 반환한다."""
        expected = {
            "status": "success",
            "data": {
                "project_dir": "/data/project",
                "qa_data_path": "qa.parquet",
                "source": "optimization_run",
            },
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m3_client.get_data_hints("exp-123")
        assert result["data"]["project_dir"] == "/data/project"
        assert result["data"]["source"] == "optimization_run"

    def test_raises_on_error(self, m3_client, mock_httpx_client) -> None:
        """에러 응답 시 ApiClientError를 발생시킨다."""
        mock_httpx_client.get.return_value = _make_error_response(400, "Invalid UUID")
        with pytest.raises(ApiClientError):
            m3_client.get_data_hints("bad-id")
