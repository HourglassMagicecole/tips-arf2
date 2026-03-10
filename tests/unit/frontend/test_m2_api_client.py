"""M2ApiClient 단위 테스트.

httpx.Client를 Mock하여 각 메서드의 HTTP 호출, 에러 처리, 타임아웃 설정을 검증한다.
Mock 범위: httpx.Client (외부 HTTP 호출) — 허용.
"""

from unittest.mock import MagicMock, patch

import httpx
import pytest


def _make_ok_response(json_data: dict) -> MagicMock:
    """정상 200 응답 Mock을 생성한다."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


def _make_error_response(status_code: int, json_data: dict | None = None) -> MagicMock:
    """에러 응답 Mock을 생성한다."""
    resp = MagicMock()
    resp.status_code = status_code
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(
        f"HTTP {status_code}",
        request=MagicMock(),
        response=resp,
    )
    return resp


@pytest.fixture
def mock_httpx_client():
    """httpx.Client mock을 반환한다."""
    return MagicMock()


@pytest.fixture
def m2_client(mock_httpx_client):
    """Mock httpx.Client를 사용하는 M2ApiClient를 반환한다."""
    from frontend.api_client import M2ApiClient

    with patch("frontend.api_client.httpx.Client", return_value=mock_httpx_client):
        client = M2ApiClient()
    return client


# ==============================================================================
# 초기화 및 설정
# ==============================================================================


class TestM2ApiClientInit:
    """M2ApiClient 초기화 검증."""

    def test_default_base_url(self) -> None:
        """기본 base_url은 http://localhost:8000이다."""
        from frontend.api_client import M2ApiClient

        with patch("frontend.api_client.httpx.Client"):
            client = M2ApiClient()
            assert client.base_url == "http://localhost:8000"

    def test_env_override_base_url(self) -> None:
        """API_BASE_URL 환경 변수로 base_url을 오버라이드한다."""
        from frontend.api_client import M2ApiClient

        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M2ApiClient()
            assert client.base_url == "http://custom:9000"

    def test_timeout_configured(self) -> None:
        """httpx.Client에 timeout이 설정된다."""
        from frontend.api_client import M2ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_cls:
            M2ApiClient()
            mock_cls.assert_called_once()
            kwargs = mock_cls.call_args.kwargs
            assert "timeout" in kwargs

    def test_read_timeout_extended(self) -> None:
        """RED팀 테스트를 위해 read timeout이 3660초 이상이다."""
        from frontend.api_client import M2ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_cls:
            M2ApiClient()
            kwargs = mock_cls.call_args.kwargs
            timeout = kwargs["timeout"]
            assert timeout.read >= 3660.0

    def test_inherits_base_api_client(self) -> None:
        """M2ApiClient는 _BaseApiClient를 상속한다."""
        from frontend.api_client import M2ApiClient, _BaseApiClient

        assert issubclass(M2ApiClient, _BaseApiClient)


# ==============================================================================
# 메서드별 정상 호출
# ==============================================================================


class TestM2ApiClientMethods:
    """각 메서드의 HTTP 호출 검증."""

    def test_test_agent_connection(self, m2_client, mock_httpx_client) -> None:
        """POST /api/v1/m2/agent/test-connection."""
        expected = {"status": "success", "data": {"reachable": True}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        config = {"url": "https://agent.example.com", "api_key": "sk-test"}
        result = m2_client.test_agent_connection(config)
        mock_httpx_client.post.assert_called_once_with(
            "/api/v1/m2/agent/test-connection",
            json=config,
        )
        assert result["data"]["reachable"] is True

    def test_get_available_metrics_all(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/metrics — 전체 조회."""
        expected = {"status": "success", "data": [{"name": "context_precision"}]}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m2_client.get_available_metrics()
        mock_httpx_client.get.assert_called_once_with(
            "/api/v1/m2/metrics",
            params={},
        )
        assert len(result["data"]) == 1

    def test_get_available_metrics_by_category(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/metrics?category=retrieval."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        m2_client.get_available_metrics(category="retrieval")
        call_kwargs = mock_httpx_client.get.call_args
        assert call_kwargs.kwargs.get("params", {}).get("category") == "retrieval"

    def test_list_test_suites(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/suites."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m2_client.list_test_suites()
        mock_httpx_client.get.assert_called_once_with("/api/v1/m2/suites")
        assert result["status"] == "success"

    def test_run_evaluation(self, m2_client, mock_httpx_client) -> None:
        """POST /api/v1/m2/evaluate."""
        expected = {"status": "success", "data": {"evaluation_id": "abc"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"suite_id": "sid", "metric_names": ["context_precision"]}
        result = m2_client.run_evaluation(req)
        mock_httpx_client.post.assert_called_once_with(
            "/api/v1/m2/evaluate",
            json=req,
        )
        assert result["data"]["evaluation_id"] == "abc"

    def test_run_evaluation_async(self, m2_client, mock_httpx_client) -> None:
        """POST /api/v1/m2/evaluate/async."""
        expected = {"status": "success", "data": {"task_id": "task-1"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {
            "experiment_id": "exp-1",
            "suite_id": "sid",
            "metric_names": ["context_precision"],
            "agent_endpoint": "http://agent:8080/chat",
        }
        result = m2_client.run_evaluation_async(req)
        mock_httpx_client.post.assert_called_once_with(
            "/api/v1/m2/evaluate/async",
            json=req,
        )
        assert result["data"]["task_id"] == "task-1"

    def test_run_redteam(self, m2_client, mock_httpx_client) -> None:
        """POST /api/v1/m2/redteam."""
        expected = {"status": "success", "data": {"redteam_id": "rt-1"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"target_url": "https://agent.example.com", "categories": ["pii"]}
        result = m2_client.run_redteam(req)
        mock_httpx_client.post.assert_called_once_with(
            "/api/v1/m2/redteam",
            json=req,
        )
        assert result["data"]["redteam_id"] == "rt-1"

    def test_get_evaluation_run(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/evaluation-runs/{run_id}."""
        expected = {"status": "success", "data": {"id": "run-1", "status": "completed"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m2_client.get_evaluation_run("run-1")
        mock_httpx_client.get.assert_called_once_with(
            "/api/v1/m2/evaluation-runs/run-1",
        )
        assert result["data"]["status"] == "completed"

    def test_list_evaluation_runs_all(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/evaluation-runs — 전체 조회."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m2_client.list_evaluation_runs()
        mock_httpx_client.get.assert_called_once_with(
            "/api/v1/m2/evaluation-runs",
            params={},
        )
        assert result["data"] == []

    def test_list_evaluation_runs_filtered(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/m2/evaluation-runs?experiment_id=xxx."""
        expected = {"status": "success", "data": [{"id": "run-1"}]}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        m2_client.list_evaluation_runs(experiment_id="exp-1")
        call_kwargs = mock_httpx_client.get.call_args
        assert call_kwargs.kwargs.get("params", {}).get("experiment_id") == "exp-1"

    def test_transfer_to_m3(self, m2_client, mock_httpx_client) -> None:
        """POST /api/v1/transfer/results."""
        expected = {"status": "success", "data": {"transferred": True}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"evaluation_id": "ev-1", "results": []}
        result = m2_client.transfer_to_m3(req)
        mock_httpx_client.post.assert_called_once_with(
            "/api/v1/transfer/results",
            json=req,
        )
        assert result["data"]["transferred"] is True

    def test_list_experiments(self, m2_client, mock_httpx_client) -> None:
        """GET /api/v1/experiments."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = m2_client.list_experiments()
        mock_httpx_client.get.assert_called_once_with("/api/v1/experiments")
        assert result["status"] == "success"


# ==============================================================================
# 에러 처리
# ==============================================================================


class TestM2ApiClientErrors:
    """HTTP 에러 시 ApiClientError 변환 검증."""

    def test_http_error_json_response(self, m2_client, mock_httpx_client) -> None:
        """JSON 에러 응답에서 message를 추출한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(400, {"error": {"message": "Bad input", "code": "BAD"}})
        mock_httpx_client.get.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            m2_client.list_test_suites()
        assert exc_info.value.status_code == 400
        assert "Bad input" in exc_info.value.message

    def test_http_error_non_json_fallback(self, m2_client, mock_httpx_client) -> None:
        """non-JSON 에러 응답에서 원본 에러 메시지를 사용한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(502)
        mock_httpx_client.get.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            m2_client.list_test_suites()
        assert exc_info.value.status_code == 502
        assert len(exc_info.value.message) > 0

    def test_http_error_on_post(self, m2_client, mock_httpx_client) -> None:
        """POST 메서드에서도 에러 처리가 동작한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(422, {"error": {"message": "Validation failed"}})
        mock_httpx_client.post.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            m2_client.run_evaluation({"suite_id": "s", "metric_names": []})
        assert exc_info.value.status_code == 422

    def test_network_error_raises_api_client_error(self, m2_client, mock_httpx_client) -> None:
        """네트워크 에러(RequestError)가 ApiClientError로 변환된다."""
        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")
        with pytest.raises(ApiClientError) as exc_info:
            m2_client.list_test_suites()
        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message

    def test_timeout_error_raises_api_client_error(self, m2_client, mock_httpx_client) -> None:
        """타임아웃 에러(ReadTimeout)가 ApiClientError로 변환된다."""
        from frontend.api_client import ApiClientError

        mock_httpx_client.post.side_effect = httpx.ReadTimeout("Read timed out")
        with pytest.raises(ApiClientError) as exc_info:
            m2_client.run_redteam({"target_url": "http://x", "categories": ["pii"]})
        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message
