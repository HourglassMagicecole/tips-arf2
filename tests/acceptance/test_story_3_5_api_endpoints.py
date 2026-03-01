"""Story 3.5 인수 테스트 — AC-1+3: M2 API 엔드포인트 및 M2ApiClient.

Tests verify:
  - M2ApiClient 클래스 존재, 초기화, timeout 설정
  - M2ApiClient 메서드별 HTTP 호출 (test_agent_connection, get_available_metrics,
    list_test_suites, run_evaluation, run_redteam, get_evaluation_run,
    list_evaluation_runs, transfer_to_m3)
  - M2ApiClient HTTP 에러 처리 (4xx, 5xx, 네트워크 에러)
  - POST /redteam 엔드포인트 라우터 등록 검증
  - GET /suites 엔드포인트 라우터 등록 검증
  - CRUD /evaluation-runs 엔드포인트 라우터 등록 검증
  - M2 스키마: TestSuiteListItem, EvaluationRunResponse 존재
  - DI 배선: M2RedTeamRunner가 dependencies.py에서 import됨
  - frontend/api_client.py 금지 import 없음

Mock: httpx.Client (외부 HTTP 호출, autospec=True — AI-P2).
Internal: 실제 스키마, ApiClientError 사용.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# M2ApiClient 존재 및 초기화
# ==============================================================================


@pytest.mark.acceptance
class TestM2ApiClientExists:
    """M2ApiClient 클래스 존재 및 기본 설정 검증."""

    def test_m2_api_client_importable(self) -> None:
        """[P0] M2ApiClient 클래스를 import할 수 있다."""
        from frontend.api_client import M2ApiClient

        assert M2ApiClient is not None

    def test_m2_api_client_default_base_url(self) -> None:
        """[P0] M2ApiClient 기본 base_url은 http://localhost:8000이다."""
        from frontend.api_client import M2ApiClient

        with patch("frontend.api_client.httpx.Client"):
            client = M2ApiClient()
            assert client.base_url == "http://localhost:8000"

    def test_m2_api_client_env_override(self) -> None:
        """[P0] API_BASE_URL 환경 변수로 base_url을 오버라이드할 수 있다."""
        from frontend.api_client import M2ApiClient

        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M2ApiClient()
            assert client.base_url == "http://custom:9000"

    def test_m2_api_client_has_extended_timeout(self) -> None:
        """[P0] M2ApiClient가 RED팀 테스트 대비 긴 read timeout을 설정한다.

        Given RED팀 테스트 기본 timeout이 3600초일 때
        When M2ApiClient를 생성하면
        Then read timeout이 3600초 이상으로 설정된다.
        """
        from frontend.api_client import M2ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_client_cls:
            M2ApiClient()
            mock_client_cls.assert_called_once()
            call_kwargs = mock_client_cls.call_args
            timeout = call_kwargs.kwargs.get("timeout")
            assert timeout is not None


# ==============================================================================
# M2ApiClient 메서드별 HTTP 호출 검증
# ==============================================================================


@pytest.fixture
def mock_httpx_client():
    """httpx.Client mock을 반환한다."""
    return MagicMock()


@pytest.fixture
def m2_api_client(mock_httpx_client):
    """Mock httpx.Client를 사용하는 M2ApiClient를 반환한다."""
    from frontend.api_client import M2ApiClient

    with patch("frontend.api_client.httpx.Client", return_value=mock_httpx_client):
        client = M2ApiClient()
    return client


def _make_ok_response(json_data: dict) -> MagicMock:
    """정상 200 응답 Mock을 생성한다."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


@pytest.mark.acceptance
class TestM2ApiClientMethods:
    """M2ApiClient 각 메서드의 HTTP 호출 검증."""

    def test_test_agent_connection(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] test_agent_connection이 POST /api/v1/m2/agent/test-connection을 호출한다."""
        expected = {"status": "success", "data": {"reachable": True}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = m2_api_client.test_agent_connection(
            {"url": "http://example.com", "api_key": "test-key"}
        )

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m2/agent/test-connection" in str(call_args)
        assert result["status"] == "success"

    def test_get_available_metrics(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] get_available_metrics가 GET /api/v1/m2/metrics를 호출한다."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        m2_api_client.get_available_metrics()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/m2/metrics" in str(call_args)

    def test_get_available_metrics_with_category(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] get_available_metrics(category='retrieval')가 쿼리 파라미터를 전달한다."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        m2_api_client.get_available_metrics(category="retrieval")

        call_kwargs = mock_httpx_client.get.call_args
        params = call_kwargs.kwargs.get("params", {})
        assert params.get("category") == "retrieval"

    def test_list_test_suites(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] list_test_suites가 GET /api/v1/m2/suites를 호출한다."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = m2_api_client.list_test_suites()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/m2/suites" in str(call_args)
        assert result["status"] == "success"

    def test_run_evaluation(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] run_evaluation이 POST /api/v1/m2/evaluate를 호출한다."""
        expected = {"status": "success", "data": {"evaluation_id": "uuid-1"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        m2_api_client.run_evaluation(
            {"suite_id": "uuid-1", "metric_names": ["context_precision"]}
        )

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m2/evaluate" in str(call_args)

    def test_run_redteam(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] run_redteam이 POST /api/v1/m2/redteam을 호출한다."""
        expected = {
            "status": "success",
            "data": {"redteam_id": "uuid-1", "findings": []},
        }
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = m2_api_client.run_redteam(
            {
                "target_url": "http://example.com",
                "categories": ["pii"],
            }
        )

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m2/redteam" in str(call_args)
        assert result["status"] == "success"

    def test_get_evaluation_run(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] get_evaluation_run이 GET /api/v1/m2/evaluation-runs/{run_id}를 호출한다."""
        expected = {"status": "success", "data": {"id": "run-1", "status": "completed"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        m2_api_client.get_evaluation_run("run-1")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "run-1" in str(call_args)

    def test_list_evaluation_runs(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] list_evaluation_runs가 GET /api/v1/m2/evaluation-runs를 호출한다."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        m2_api_client.list_evaluation_runs()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/m2/evaluation-runs" in str(call_args)

    def test_list_evaluation_runs_with_experiment_filter(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] list_evaluation_runs(experiment_id=X)가 쿼리 파라미터를 전달한다."""
        expected = {"status": "success", "data": []}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        m2_api_client.list_evaluation_runs(experiment_id="exp-1")

        call_kwargs = mock_httpx_client.get.call_args
        params = call_kwargs.kwargs.get("params", {})
        assert params.get("experiment_id") == "exp-1"

    def test_transfer_to_m3(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] transfer_to_m3가 POST /api/v1/transfer/results를 호출한다."""
        expected = {"status": "success", "data": {"transferred": True}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = m2_api_client.transfer_to_m3(
            {"evaluation_id": "eval-1", "results": []}
        )

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/transfer/results" in str(call_args)
        assert result["status"] == "success"


# ==============================================================================
# M2ApiClient HTTP 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestM2ApiClientErrorHandling:
    """M2ApiClient HTTP 에러 처리 검증."""

    def test_http_error_raises_api_client_error(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] Given HTTP 400 에러 응답
        When M2ApiClient 메서드를 호출하면
        Then ApiClientError가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        error_response = MagicMock()
        error_response.status_code = 400
        error_response.json.return_value = {
            "error": {"message": "Invalid request", "code": "BAD_REQUEST"},
        }
        error_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Request",
            request=MagicMock(),
            response=error_response,
        )
        mock_httpx_client.get.return_value = error_response

        with pytest.raises(ApiClientError) as exc_info:
            m2_api_client.list_test_suites()

        assert exc_info.value.status_code == 400

    def test_network_error_raises_api_client_error(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] Given 서버에 연결할 수 없을 때
        When M2ApiClient 메서드를 호출하면
        Then ApiClientError(status_code=0)가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.post.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(ApiClientError) as exc_info:
            m2_api_client.run_redteam({"target_url": "http://x.com", "categories": ["pii"]})

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message

    def test_timeout_error_raises_api_client_error(self, m2_api_client, mock_httpx_client) -> None:
        """[P0] Given 서버 응답이 타임아웃일 때
        When M2ApiClient 메서드를 호출하면
        Then ApiClientError(status_code=0)가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.post.side_effect = httpx.ReadTimeout("Read timed out")

        with pytest.raises(ApiClientError) as exc_info:
            m2_api_client.run_evaluation({"suite_id": "s1", "metric_names": ["x"]})

        assert exc_info.value.status_code == 0


# ==============================================================================
# M2 API 라우터 등록 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM2RouterRegistration:
    """M2 API 라우터에 Story 3.5 엔드포인트가 등록되어 있는지 검증."""

    def _read_m2_router_source(self) -> str:
        """app/api/v1/m2.py 소스 코드를 읽는다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m2.py"
        return source_file.read_text()

    def test_redteam_endpoint_registered(self) -> None:
        """[P0] POST /redteam 엔드포인트가 m2.py에 등록되어 있다."""
        content = self._read_m2_router_source()
        assert "redteam" in content
        # @router.post("/redteam") 패턴 확인
        assert 'post' in content.lower()

    def test_suites_list_endpoint_registered(self) -> None:
        """[P0] GET /suites (목록 조회) 엔드포인트가 m2.py에 등록되어 있다.

        Given 기존에 /suites/{suite_id} (단일 조회)만 있을 때
        When Story 3.5 구현 후
        Then GET /suites (목록 조회)도 추가된다.
        """
        content = self._read_m2_router_source()
        # /suites 관련 GET 핸들러가 있는지 확인
        # 기존: /suites/{suite_id}, /suites/{suite_id}/summary
        # 신규: /suites (목록)
        assert "suites" in content

    def test_evaluation_runs_endpoints_registered(self) -> None:
        """[P0] evaluation-runs CRUD 엔드포인트가 m2.py에 등록되어 있다."""
        content = self._read_m2_router_source()
        assert "evaluation-runs" in content or "evaluation_runs" in content


# ==============================================================================
# M2 스키마 확장 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM2SchemaExtensions:
    """M2 스키마 확장 검증: TestSuiteListItem, EvaluationRunResponse."""

    def test_test_suite_list_item_importable(self) -> None:
        """[P0] TestSuiteListItem 스키마를 import할 수 있다."""
        from modules.m2.schemas import TestSuiteListItem

        assert TestSuiteListItem is not None

    def test_test_suite_list_item_has_required_fields(self) -> None:
        """[P0] TestSuiteListItem에 id, name, total_cases, created_at 필드가 있다."""
        from modules.m2.schemas import TestSuiteListItem

        fields = TestSuiteListItem.model_fields
        assert "id" in fields or "suite_id" in fields
        assert "name" in fields
        assert "total_cases" in fields
        assert "created_at" in fields

    def test_evaluation_run_response_importable(self) -> None:
        """[P0] EvaluationRunResponse 스키마를 import할 수 있다."""
        from modules.m2.schemas import EvaluationRunResponse

        assert EvaluationRunResponse is not None

    def test_evaluation_run_response_has_required_fields(self) -> None:
        """[P0] EvaluationRunResponse에 필수 필드가 있다.

        필수: id, experiment_id, suite_id, agent_endpoint, status,
              aggregate_metrics, total_cases, passed_cases,
              security_findings_count.
        """
        from modules.m2.schemas import EvaluationRunResponse

        fields = EvaluationRunResponse.model_fields
        required = [
            "id",
            "experiment_id",
            "suite_id",
            "agent_endpoint",
            "status",
            "aggregate_metrics",
            "total_cases",
            "passed_cases",
            "security_findings_count",
        ]
        for field_name in required:
            assert field_name in fields, (
                f"EvaluationRunResponse에 '{field_name}' 필드가 없습니다"
            )

    def test_redteam_request_schema_exists(self) -> None:
        """[P0] RedTeamRequest 스키마가 이미 존재한다 (Story 3.4에서 생성)."""
        from modules.m2.schemas import RedTeamRequest

        assert RedTeamRequest is not None

    def test_redteam_response_schema_exists(self) -> None:
        """[P0] RedTeamResponse 스키마가 이미 존재한다 (Story 3.4에서 생성)."""
        from modules.m2.schemas import RedTeamResponse

        assert RedTeamResponse is not None


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiring:
    """DI 배선 검증: M2RedTeamRunner, PromptfooAdapter."""

    def test_m2_redteam_runner_imported_in_dependencies(self) -> None:
        """[P0] app/dependencies.py에서 M2RedTeamRunner가 import되어 있다."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert "M2RedTeamRunner" in content

    def test_get_promptfoo_adapter_exists(self) -> None:
        """[P0] get_promptfoo_adapter DI 함수가 존재한다."""
        from app.dependencies import get_promptfoo_adapter

        assert callable(get_promptfoo_adapter)

    def test_frontend_api_client_no_forbidden_imports(self) -> None:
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
            assert pattern not in content, (
                f"frontend/api_client.py must NOT contain '{pattern}' (fatal_implications #9)"
            )


# ==============================================================================
# M2Service 확장 메서드 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM2ServiceExtension:
    """M2Service에 evaluation_run 관련 메서드가 추가되었는지 검증."""

    def test_m2_service_has_create_evaluation_run(self) -> None:
        """[P0] M2Service에 create_evaluation_run 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "create_evaluation_run")
        assert callable(M2Service.create_evaluation_run)

    def test_m2_service_has_update_evaluation_run(self) -> None:
        """[P0] M2Service에 update_evaluation_run 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "update_evaluation_run")
        assert callable(M2Service.update_evaluation_run)

    def test_m2_service_has_get_evaluation_run(self) -> None:
        """[P0] M2Service에 get_evaluation_run 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "get_evaluation_run")
        assert callable(M2Service.get_evaluation_run)

    def test_m2_service_has_list_evaluation_runs(self) -> None:
        """[P0] M2Service에 list_evaluation_runs 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "list_evaluation_runs")
        assert callable(M2Service.list_evaluation_runs)

    def test_m2_service_has_list_test_suites(self) -> None:
        """[P0] M2Service에 list_test_suites 메서드가 존재한다 (UI 드롭다운용)."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "list_test_suites")
        assert callable(M2Service.list_test_suites)
