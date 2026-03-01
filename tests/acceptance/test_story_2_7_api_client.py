"""Story 2.7 인수 테스트 (파일 1/2) — AC-4: FastAPI HTTP 클라이언트 통신 + 실험 API.

AC-4: M1ApiClient HTTP 클라이언트를 통한 FastAPI 통신 검증.
Task 1.5: 간이 실험 관리 API (GET/POST /api/v1/experiments) 검증.
DI 배선: experiments 라우터 등록, frontend/ 금지 import 검증.

Mock usage: httpx.Client (외부 HTTP 호출).
Internal modules: 실제 객체 사용 (스키마 검증 등).
"""

import glob as glob_mod
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-4: M1ApiClient 존재 및 초기화
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ApiClientExists:
    """AC-4: M1ApiClient 클래스 존재 및 기본 설정 검증."""

    def test_api_client_file_exists(self) -> None:
        """[P0] frontend/api_client.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "api_client.py").exists()

    def test_m1_api_client_importable(self) -> None:
        """[P0] M1ApiClient 클래스를 import할 수 있다."""
        from frontend.api_client import M1ApiClient

        assert M1ApiClient is not None

    def test_api_client_error_importable(self) -> None:
        """[P0] ApiClientError 커스텀 예외 클래스를 import할 수 있다."""
        from frontend.api_client import ApiClientError

        assert issubclass(ApiClientError, Exception)

    def test_api_client_error_has_message_and_status_code(self) -> None:
        """[P0] ApiClientError에 message, status_code 속성이 있다."""
        from frontend.api_client import ApiClientError

        err = ApiClientError("test error", 400)
        assert err.message == "test error"
        assert err.status_code == 400

    def test_m1_api_client_default_base_url(self) -> None:
        """[P0] M1ApiClient 기본 base_url은 http://localhost:8000이다."""
        from frontend.api_client import M1ApiClient

        with patch("frontend.api_client.httpx.Client"):
            client = M1ApiClient()
            assert client.base_url == "http://localhost:8000"

    def test_m1_api_client_env_override(self) -> None:
        """[P0] API_BASE_URL 환경 변수로 base_url을 오버라이드할 수 있다.

        Given API_BASE_URL 환경 변수가 설정된 상태에서
        When M1ApiClient를 생성하면
        Then base_url이 환경 변수 값을 사용한다.
        """
        from frontend.api_client import M1ApiClient

        with (
            patch.dict("os.environ", {"API_BASE_URL": "http://custom:9000"}),
            patch("frontend.api_client.httpx.Client"),
        ):
            client = M1ApiClient()
            assert client.base_url == "http://custom:9000"

    def test_m1_api_client_has_timeout_config(self) -> None:
        """[P0] M1ApiClient가 httpx.Client에 타임아웃을 설정한다."""
        from frontend.api_client import M1ApiClient

        with patch("frontend.api_client.httpx.Client") as mock_client_cls:
            M1ApiClient()
            mock_client_cls.assert_called_once()
            call_kwargs = mock_client_cls.call_args
            # timeout 인자가 전달되었는지 확인
            assert call_kwargs.kwargs.get("timeout") is not None or (
                len(call_kwargs.args) > 0
            )


# ==============================================================================
# AC-4: M1ApiClient 메서드별 HTTP 호출 검증
# ==============================================================================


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


def _make_ok_response(json_data: dict) -> MagicMock:
    """정상 200 응답 Mock을 생성한다."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    return resp


@pytest.mark.acceptance
class TestAC4ApiClientMethods:
    """AC-4: M1ApiClient 각 메서드의 HTTP 호출 검증."""

    def test_list_templates(self, api_client, mock_httpx_client) -> None:
        """[P0] list_templates가 GET /api/v1/m1/templates를 호출한다."""
        expected = {"status": "success", "data": {"templates": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = api_client.list_templates()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/m1/templates" in str(call_args)
        assert result["status"] == "success"

    def test_list_templates_with_agent_type_filter(
        self, api_client, mock_httpx_client
    ) -> None:
        """[P0] list_templates(agent_type=X)가 쿼리 파라미터를 전달한다."""
        expected = {"status": "success", "data": {"templates": [], "total": 0}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        api_client.list_templates(agent_type="역량진단")

        call_kwargs = mock_httpx_client.get.call_args
        params = call_kwargs.kwargs.get("params", {})
        assert params.get("agent_type") == "역량진단"

    def test_get_template(self, api_client, mock_httpx_client) -> None:
        """[P0] get_template이 GET /api/v1/m1/templates/{template_id}를 호출한다."""
        expected = {"status": "success", "data": {"id": "abc"}}
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = api_client.get_template("abc")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "abc" in str(call_args)
        assert result["data"]["id"] == "abc"

    def test_generate_test_cases(self, api_client, mock_httpx_client) -> None:
        """[P0] generate_test_cases가 POST /api/v1/m1/generate를 호출한다."""
        expected = {
            "status": "success",
            "data": {"test_cases": [], "total_generated": 0},
        }
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        request = {"template_id": "abc", "test_type": "testing", "num_questions": 10}
        result = api_client.generate_test_cases(request)

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m1/generate" in str(call_args)
        assert result["status"] == "success"

    def test_upload_seed_data(self, api_client, mock_httpx_client) -> None:
        """[P0] upload_seed_data가 POST /api/v1/m1/seed-data를 multipart로 호출한다."""
        expected = {"status": "success", "data": {"s3_path": "datasets/abc/seed.txt"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = api_client.upload_seed_data(b"seed content", "seed.txt")

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m1/seed-data" in str(call_args)
        # files 인자가 전달되었는지 확인
        assert "files" in call_args.kwargs or len(call_args.args) > 1
        assert result["data"]["s3_path"] == "datasets/abc/seed.txt"

    def test_validate_test_cases(self, api_client, mock_httpx_client) -> None:
        """[P0] validate_test_cases가 POST /api/v1/m1/validate를 호출한다."""
        expected = {"status": "success", "data": {"results": []}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = api_client.validate_test_cases({"test_case_ids": ["id1"]})

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m1/validate" in str(call_args)
        assert result["status"] == "success"

    def test_start_batch_generation(self, api_client, mock_httpx_client) -> None:
        """[P0] start_batch_generation이 POST /api/v1/m1/batch를 호출한다."""
        expected = {"status": "success", "data": {"task_id": "celery-task-123"}}
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        request = {"experiment_id": "exp-1", "suite_name": "test", "items": []}
        result = api_client.start_batch_generation(request)

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/m1/batch" in str(call_args)
        assert result["data"]["task_id"] == "celery-task-123"

    def test_get_batch_progress(self, api_client, mock_httpx_client) -> None:
        """[P0] get_batch_progress가 GET /api/v1/m1/batch/{task_id}/progress를 호출한다."""
        expected = {
            "status": "success",
            "data": {
                "task_id": "t1",
                "status": "PROGRESS",
                "progress_percent": 50.0,
            },
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = api_client.get_batch_progress("t1")

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "t1" in str(call_args)
        assert result["data"]["progress_percent"] == 50.0

    def test_transfer_to_m2(self, api_client, mock_httpx_client) -> None:
        """[P0] transfer_to_m2가 POST /api/v1/transfer/testcases를 호출한다."""
        expected = {
            "status": "success",
            "data": {
                "total_received": 5,
                "total_passed": 3,
                "total_excluded": 2,
            },
        }
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        request = {"experiment_id": "exp-1", "suite_name": "s1", "test_cases": []}
        result = api_client.transfer_to_m2(request)

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/transfer/testcases" in str(call_args)
        assert result["data"]["total_passed"] == 3

    def test_list_experiments(self, api_client, mock_httpx_client) -> None:
        """[P0] list_experiments가 GET /api/v1/experiments를 호출한다."""
        expected = {
            "status": "success",
            "data": {"experiments": [], "total": 0},
        }
        mock_httpx_client.get.return_value = _make_ok_response(expected)

        result = api_client.list_experiments()

        mock_httpx_client.get.assert_called_once()
        call_args = mock_httpx_client.get.call_args
        assert "/api/v1/experiments" in str(call_args)
        assert result["data"]["total"] == 0

    def test_create_experiment(self, api_client, mock_httpx_client) -> None:
        """[P0] create_experiment이 POST /api/v1/experiments를 호출한다."""
        expected = {
            "status": "success",
            "data": {"id": "exp-new", "name": "My Experiment"},
        }
        mock_httpx_client.post.return_value = _make_ok_response(expected)

        result = api_client.create_experiment("My Experiment")

        mock_httpx_client.post.assert_called_once()
        call_args = mock_httpx_client.post.call_args
        assert "/api/v1/experiments" in str(call_args)
        # body에 name이 전달되었는지 확인
        json_arg = call_args.kwargs.get("json", {})
        assert json_arg.get("name") == "My Experiment"
        assert result["data"]["name"] == "My Experiment"


# ==============================================================================
# AC-4: HTTP 에러 처리 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ErrorHandling:
    """AC-4: HTTP 에러 시 ApiClientError 변환 검증."""

    def test_http_error_raises_api_client_error(
        self, api_client, mock_httpx_client
    ) -> None:
        """[P0] Given HTTP 400 에러 응답(JSON)
        When API 메서드를 호출하면
        Then ApiClientError가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        error_response = MagicMock()
        error_response.status_code = 400
        error_response.json.return_value = {
            "error": {"message": "Invalid request", "code": "BAD_REQUEST"}
        }
        error_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Request",
            request=MagicMock(),
            response=error_response,
        )
        mock_httpx_client.get.return_value = error_response

        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()

        assert exc_info.value.status_code == 400
        assert "Invalid request" in exc_info.value.message

    def test_non_json_error_fallback(self, api_client, mock_httpx_client) -> None:
        """[P0] Given HTTP 에러 응답이 non-JSON일 때
        When API 메서드를 호출하면
        Then ApiClientError가 원본 에러 메시지로 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        error_response = MagicMock()
        error_response.status_code = 502
        error_response.json.side_effect = ValueError("No JSON")
        error_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Gateway",
            request=MagicMock(),
            response=error_response,
        )
        mock_httpx_client.get.return_value = error_response

        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()

        assert exc_info.value.status_code == 502
        # non-JSON fallback: 원본 HTTPStatusError str을 사용
        assert len(exc_info.value.message) > 0

    def test_network_error_raises_api_client_error(
        self, api_client, mock_httpx_client
    ) -> None:
        """[P0] Given 서버에 연결할 수 없을 때
        When API 메서드를 호출하면
        Then ApiClientError(status_code=0)가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.get.side_effect = httpx.ConnectError("Connection refused")

        with pytest.raises(ApiClientError) as exc_info:
            api_client.list_templates()

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message

    def test_timeout_error_raises_api_client_error(
        self, api_client, mock_httpx_client
    ) -> None:
        """[P0] Given 서버 응답이 타임아웃일 때
        When API 메서드를 호출하면
        Then ApiClientError(status_code=0)가 raise된다.
        """
        import httpx

        from frontend.api_client import ApiClientError

        mock_httpx_client.post.side_effect = httpx.ReadTimeout("Read timed out")

        with pytest.raises(ApiClientError) as exc_info:
            api_client.generate_test_cases({})

        assert exc_info.value.status_code == 0
        assert "서버 연결 실패" in exc_info.value.message


# ==============================================================================
# Task 1.5: 간이 실험 관리 API (Experiments)
# ==============================================================================


@pytest.mark.acceptance
class TestTask15ExperimentsAPI:
    """Task 1.5: 간이 실험 관리 API 엔드포인트 및 스키마 검증."""

    def test_experiments_api_file_exists(self) -> None:
        """[P0] app/api/v1/experiments.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "app" / "api" / "v1" / "experiments.py").exists()

    def test_experiment_schema_file_exists(self) -> None:
        """[P0] core/schemas/experiment.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "core" / "schemas" / "experiment.py").exists()

    def test_experiment_response_importable(self) -> None:
        """[P0] ExperimentResponse 스키마를 import할 수 있다."""
        from core.schemas.experiment import ExperimentResponse

        assert ExperimentResponse is not None

    def test_experiment_list_response_importable(self) -> None:
        """[P0] ExperimentListResponse 스키마를 import할 수 있다."""
        from core.schemas.experiment import ExperimentListResponse

        assert ExperimentListResponse is not None

    def test_experiment_create_request_importable(self) -> None:
        """[P0] ExperimentCreateRequest 스키마를 import할 수 있다."""
        from core.schemas.experiment import ExperimentCreateRequest

        assert ExperimentCreateRequest is not None

    def test_experiment_create_request_name_required(self) -> None:
        """[P0] ExperimentCreateRequest에서 빈 이름은 ValidationError를 발생시킨다."""
        from pydantic import ValidationError as PydanticValidationError

        from core.schemas.experiment import ExperimentCreateRequest

        with pytest.raises(PydanticValidationError):
            ExperimentCreateRequest(name="")

    def test_experiment_create_request_name_max_length(self) -> None:
        """[P0] ExperimentCreateRequest에서 name은 최대 255자이다."""
        from pydantic import ValidationError as PydanticValidationError

        from core.schemas.experiment import ExperimentCreateRequest

        with pytest.raises(PydanticValidationError):
            ExperimentCreateRequest(name="a" * 256)

    def test_experiment_create_request_whitespace_only_rejected(self) -> None:
        """[P0] ExperimentCreateRequest에서 공백만으로 된 이름은 ValidationError를 발생시킨다."""
        from pydantic import ValidationError as PydanticValidationError

        from core.schemas.experiment import ExperimentCreateRequest

        with pytest.raises(PydanticValidationError):
            ExperimentCreateRequest(name="   ")

    def test_experiment_create_request_valid(self) -> None:
        """[P0] ExperimentCreateRequest 정상 생성."""
        from core.schemas.experiment import ExperimentCreateRequest

        req = ExperimentCreateRequest(name="Test Experiment")
        assert req.name == "Test Experiment"

    def test_experiment_create_request_name_trimmed(self) -> None:
        """[P0] 앞뒤 공백이 있는 이름이 자동 trim되는지 검증."""
        from core.schemas.experiment import ExperimentCreateRequest

        req = ExperimentCreateRequest(name="  trimmed name  ")
        assert req.name == "trimmed name"

    def test_experiment_response_has_required_fields(self) -> None:
        """[P0] ExperimentResponse에 id, name, created_at 필드가 있다."""
        from core.schemas.experiment import ExperimentResponse

        fields = ExperimentResponse.model_fields
        assert "id" in fields
        assert "name" in fields
        assert "created_at" in fields

    def test_experiment_list_response_has_experiments_and_total(self) -> None:
        """[P0] ExperimentListResponse에 experiments, total 필드가 있다."""
        from core.schemas.experiment import ExperimentListResponse

        fields = ExperimentListResponse.model_fields
        assert "experiments" in fields
        assert "total" in fields


# ==============================================================================
# DI 배선 검증: experiments 라우터 등록 + frontend 금지 import
# ==============================================================================


@pytest.mark.acceptance
class TestDIExperimentsWiring:
    """DI: experiments 라우터 등록, api_client.py 금지 import 검증."""

    def test_experiments_router_registered_in_v1(self) -> None:
        """[P0] experiments 라우터가 v1_router에 include되어 있다.

        Given app/api/router.py가 존재할 때
        When 파일 내용을 확인하면
        Then experiments 관련 라우터가 주석이 아닌 코드에서 include되어 있다.
        """
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        active_lines = [
            line
            for line in content.splitlines()
            if "experiment" in line.lower() and not line.strip().startswith("#")
        ]
        assert (
            len(active_lines) > 0
        ), "app/api/router.py must include experiments router (not just comments)"

    def test_frontend_api_client_no_forbidden_imports(self) -> None:
        """[P0] frontend/api_client.py에서 금지 import가 없다 (fatal_implications #9).

        Given frontend/api_client.py 파일이 존재할 때
        When import 구문을 확인하면
        Then core.database, core.adapters, core.models, sqlalchemy, boto3를
        import하지 않는다.
        """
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
                f"frontend/api_client.py must NOT contain '{pattern}' "
                f"(fatal_implications #9)"
            )

    def test_frontend_pages_no_forbidden_imports(self) -> None:
        """[P0] frontend/pages/ 내 모든 .py 파일에서 금지 import가 없다.

        Given frontend/pages/ 디렉토리가 존재할 때
        When 각 .py 파일의 import를 확인하면
        Then core.database, core.adapters, core.models, sqlalchemy, boto3를
        import하지 않는다.
        """
        pages_dir = PROJECT_ROOT / "frontend" / "pages"
        if not pages_dir.exists():
            pytest.skip("frontend/pages/ directory not yet created")

        forbidden_patterns = [
            "from core.database",
            "from core.adapters",
            "from core.models",
            "import sqlalchemy",
            "import boto3",
        ]
        py_files = glob_mod.glob(str(pages_dir / "*.py"))
        for py_file in py_files:
            content = Path(py_file).read_text()
            for pattern in forbidden_patterns:
                assert pattern not in content, (
                    f"{py_file} must NOT contain '{pattern}' "
                    f"(fatal_implications #9)"
                )
