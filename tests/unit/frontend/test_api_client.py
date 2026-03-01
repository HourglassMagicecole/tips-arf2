"""M1ApiClient 단위 테스트.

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
def api_client(mock_httpx_client):
    """Mock httpx.Client를 사용하는 M1ApiClient를 반환한다."""
    from frontend.api_client import M1ApiClient

    with patch("frontend.api_client.httpx.Client", return_value=mock_httpx_client):
        client = M1ApiClient()
    return client


# ==============================================================================
# 초기화 및 설정
# ==============================================================================


class TestM1ApiClientInit:
    """M1ApiClient 초기화 검증."""

    def test_default_base_url(self) -> None:
        """기본 base_url은 http://localhost:8000이다."""
        from frontend.api_client import M1ApiClient

        with patch("frontend.api_client.httpx.Client"):
            client = M1ApiClient()
            assert client.base_url == "http://localhost:8000"

    def test_env_override_base_url(self) -> None:
        """API_BASE_URL 환경 변수로 base_url을 오버라이드한다."""
        from frontend.api_client import M1ApiClient

        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M1ApiClient()
            assert client.base_url == "http://custom:9000"

    def test_timeout_configured(self) -> None:
        """httpx.Client에 timeout이 설정된다."""
        from frontend.api_client import M1ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_cls:
            M1ApiClient()
            mock_cls.assert_called_once()
            kwargs = mock_cls.call_args.kwargs
            assert "timeout" in kwargs


# ==============================================================================
# 메서드별 정상 호출
# ==============================================================================


class TestM1ApiClientMethods:
    """각 메서드의 HTTP 호출 검증."""

    def test_list_templates(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"templates": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = api_client.list_templates()
        mock_httpx_client.get.assert_called_once_with("/api/v1/m1/templates", params={})
        assert result == expected

    def test_list_templates_with_agent_type(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"templates": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        api_client.list_templates(agent_type="역량진단")
        call_kwargs = mock_httpx_client.get.call_args
        assert call_kwargs.kwargs.get("params", {}).get("agent_type") == "역량진단"

    def test_list_templates_with_all_filter_sends_empty_params(
        self, api_client, mock_httpx_client
    ) -> None:
        """agent_type="전체"일 때 파라미터를 보내지 않는다."""
        expected = {"status": "success", "data": {"templates": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        api_client.list_templates(agent_type="전체")
        call_kwargs = mock_httpx_client.get.call_args
        assert call_kwargs.kwargs.get("params", {}) == {} or "agent_type" not in call_kwargs.kwargs.get("params", {})

    def test_get_template(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"id": "abc"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = api_client.get_template("abc")
        mock_httpx_client.get.assert_called_once_with("/api/v1/m1/templates/abc")
        assert result["data"]["id"] == "abc"

    def test_generate_test_cases(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"test_cases": [], "total_generated": 0}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"template_id": "t1", "test_type": "testing", "num_questions": 10}
        result = api_client.generate_test_cases(req)
        mock_httpx_client.post.assert_called_once_with("/api/v1/m1/generate", json=req)
        assert result["status"] == "success"

    def test_upload_seed_data(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"s3_path": "datasets/abc/seed.txt"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        result = api_client.upload_seed_data(b"content", "seed.txt")
        mock_httpx_client.post.assert_called_once()
        call_kwargs = mock_httpx_client.post.call_args
        assert "files" in call_kwargs.kwargs
        assert result["data"]["s3_path"] == "datasets/abc/seed.txt"

    def test_validate_test_cases(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"results": []}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"test_cases": []}
        result = api_client.validate_test_cases(req)
        mock_httpx_client.post.assert_called_once_with("/api/v1/m1/validate", json=req)
        assert result["status"] == "success"

    def test_start_batch_generation(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"task_id": "celery-123"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"experiment_id": "exp-1", "suite_name": "test", "items": []}
        result = api_client.start_batch_generation(req)
        mock_httpx_client.post.assert_called_once_with("/api/v1/m1/batch", json=req)
        assert result["data"]["task_id"] == "celery-123"

    def test_get_batch_progress(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"task_id": "t1", "status": "PROGRESS", "progress_percent": 50.0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = api_client.get_batch_progress("t1")
        mock_httpx_client.get.assert_called_once_with("/api/v1/m1/batch/t1/progress")
        assert result["data"]["progress_percent"] == 50.0

    def test_transfer_to_m2(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"total_received": 5, "total_passed": 3, "total_excluded": 2}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        req = {"experiment_id": "exp-1", "suite_name": "s1", "test_cases": []}
        result = api_client.transfer_to_m2(req)
        mock_httpx_client.post.assert_called_once_with("/api/v1/transfer/testcases", json=req)
        assert result["data"]["total_passed"] == 3

    def test_list_experiments(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"experiments": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)
        result = api_client.list_experiments()
        mock_httpx_client.get.assert_called_once_with("/api/v1/experiments")
        assert result["data"]["total"] == 0

    def test_create_experiment(self, api_client, mock_httpx_client) -> None:
        expected = {"status": "success", "data": {"id": "exp-new", "name": "My Exp"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)
        result = api_client.create_experiment("My Exp")
        mock_httpx_client.post.assert_called_once_with("/api/v1/experiments", json={"name": "My Exp"})
        assert result["data"]["name"] == "My Exp"


# ==============================================================================
# 에러 처리
# ==============================================================================


class TestM1ApiClientErrors:
    """HTTP 에러 시 ApiClientError 변환 검증."""

    def test_http_error_json_response(self, api_client, mock_httpx_client) -> None:
        """JSON 에러 응답에서 message를 추출한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(400, {"error": {"message": "Bad input", "code": "BAD"}})
        mock_httpx_client.get.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()
        assert exc_info.value.status_code == 400
        assert "Bad input" in exc_info.value.message

    def test_http_error_non_json_fallback(self, api_client, mock_httpx_client) -> None:
        """non-JSON 에러 응답에서 원본 에러 메시지를 사용한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(502)
        mock_httpx_client.get.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()
        assert exc_info.value.status_code == 502
        assert len(exc_info.value.message) > 0

    def test_http_error_on_post(self, api_client, mock_httpx_client) -> None:
        """POST 메서드에서도 에러 처리가 동작한다."""
        from frontend.api_client import ApiClientError

        error_resp = _make_error_response(422, {"error": {"message": "Validation failed", "code": "VALIDATION"}})
        mock_httpx_client.post.return_value = error_resp
        with pytest.raises(ApiClientError) as exc_info:
            api_client.generate_test_cases({})
        assert exc_info.value.status_code == 422

    def test_network_error_raises_api_client_error(self, api_client, mock_httpx_client) -> None:
        """네트워크 에러(RequestError)가 ApiClientError로 변환된다."""
        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")
        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()
        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message

    def test_timeout_error_raises_api_client_error(self, api_client, mock_httpx_client) -> None:
        """타임아웃 에러(ReadTimeout)가 ApiClientError로 변환된다."""
        from frontend.api_client import ApiClientError

        mock_httpx_client.post.side_effect = httpx.ReadTimeout("Read timed out")
        with pytest.raises(ApiClientError) as exc_info:
            api_client.generate_test_cases({})
        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message
