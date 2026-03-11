"""FastAPI HTTP 클라이언트.

Streamlit 프론트엔드에서 FastAPI 백엔드와 통신하기 위한 동기 HTTP 클라이언트.
httpx.Client (동기)를 사용한다 — Streamlit은 동기 실행 모델.

fatal_implications #9: 이 모듈에서 SQLAlchemy, boto3, core.database,
core.adapters, core.models를 import하지 않는다.
"""

import os

import httpx


class ApiClientError(Exception):
    """API 호출 실패 시 raise되는 커스텀 예외.

    페이지 코드에서 try/except ApiClientError로 잡아 st.error(e.message) 표시.
    """

    def __init__(self, message: str, status_code: int):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class _BaseApiClient:
    """공통 HTTP 요청/응답 처리 베이스 클래스.

    _handle_response, _request 로직을 M1ApiClient, M2ApiClient에서 공유한다.
    """

    def _handle_response(self, response: httpx.Response) -> dict:
        """공통 응답 처리: raise_for_status + JSON 파싱.

        HTTPStatusError 발생 시 APIResponse 에러 형식에서 message를 추출하여
        ApiClientError로 변환한다. non-JSON 응답에도 안전하게 처리한다.
        """
        try:
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            try:
                body = e.response.json()
                msg = body.get("error", {}).get("message", str(e))
            except Exception:
                msg = str(e)
            raise ApiClientError(msg, e.response.status_code) from e

    def _request(self, method: str, url: str, **kwargs) -> dict:
        """공통 HTTP 요청 래퍼: 네트워크/타임아웃 에러를 ApiClientError로 변환.

        httpx.RequestError(연결 실패, 타임아웃 등)는 응답 객체가 없으므로
        _handle_response에서 처리할 수 없다. 이 래퍼에서 잡아서
        ApiClientError(status_code=0)로 변환한다.
        """
        http_method = getattr(self.client, method.lower())
        try:
            response = http_method(url, **kwargs)
        except httpx.RequestError as e:
            raise ApiClientError(f"서버 연결 실패: {e}", status_code=0) from e
        return self._handle_response(response)


class M1ApiClient(_BaseApiClient):
    """M1 모듈 HTTP 클라이언트.

    모든 M1 관련 API 호출이 이 클래스를 통해 이루어진다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=300.0),
        )

    def list_templates(self, agent_type: str | None = None) -> dict:
        """GET /api/v1/m1/templates — 템플릿 목록 조회."""
        params = {}
        if agent_type and agent_type != "전체":
            params["agent_type"] = agent_type
        return self._request("GET", "/api/v1/m1/templates", params=params)

    def get_template(self, template_id: str) -> dict:
        """GET /api/v1/m1/templates/{template_id} — 템플릿 상세 조회."""
        return self._request("GET", f"/api/v1/m1/templates/{template_id}")

    def create_template(self, request: dict) -> dict:
        """POST /api/v1/m1/templates — 커스텀 템플릿 생성."""
        return self._request("POST", "/api/v1/m1/templates", json=request)

    def update_template(self, template_id: str, request: dict) -> dict:
        """PUT /api/v1/m1/templates/{template_id} — 커스텀 템플릿 수정."""
        return self._request("PUT", f"/api/v1/m1/templates/{template_id}", json=request)

    def delete_template(self, template_id: str) -> dict:
        """DELETE /api/v1/m1/templates/{template_id} — 커스텀 템플릿 삭제."""
        return self._request("DELETE", f"/api/v1/m1/templates/{template_id}")

    def generate_test_cases(self, request: dict) -> dict:
        """POST /api/v1/m1/generate — 테스트케이스 생성."""
        return self._request("POST", "/api/v1/m1/generate", json=request)

    def upload_seed_data(self, file_content: bytes, filename: str) -> dict:
        """POST /api/v1/m1/seed-data — 시드 데이터 업로드 (multipart/form-data)."""
        files = {"file": (filename, file_content)}
        return self._request("POST", "/api/v1/m1/seed-data", files=files)

    def validate_test_cases(self, request: dict) -> dict:
        """POST /api/v1/m1/validate — 품질 검증."""
        return self._request("POST", "/api/v1/m1/validate", json=request)

    def run_benchmark(self, request: dict) -> dict:
        """POST /api/v1/m1/benchmark — 벤치마크 정확도 측정."""
        return self._request("POST", "/api/v1/m1/benchmark", json=request)

    def start_batch_generation(self, request: dict) -> dict:
        """POST /api/v1/m1/batch — 배치 생성 시작."""
        return self._request("POST", "/api/v1/m1/batch", json=request)

    def get_batch_progress(self, task_id: str) -> dict:
        """GET /api/v1/m1/batch/{task_id}/progress — 배치 진행률 조회."""
        return self._request("GET", f"/api/v1/m1/batch/{task_id}/progress")

    def transfer_to_m2(self, request: dict) -> dict:
        """POST /api/v1/transfer/testcases — M2 전달."""
        return self._request("POST", "/api/v1/transfer/testcases", json=request)

    def list_experiments(self) -> dict:
        """GET /api/v1/experiments — 실험 목록 조회."""
        return self._request("GET", "/api/v1/experiments")

    def create_experiment(self, name: str) -> dict:
        """POST /api/v1/experiments — 실험 생성."""
        return self._request("POST", "/api/v1/experiments", json={"name": name})

    def delete_experiment(self, experiment_id: str) -> dict:
        """DELETE /api/v1/experiments/{id} — 실험 삭제."""
        return self._request("DELETE", f"/api/v1/experiments/{experiment_id}")


class M2ApiClient(_BaseApiClient):
    """M2 모듈 HTTP 클라이언트.

    모든 M2 관련 API 호출이 이 클래스를 통해 이루어진다.
    RED팀 테스트 기본 timeout(3600초)을 고려하여 read timeout을 크게 설정한다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=3660.0),
        )

    def test_agent_connection(self, config: dict) -> dict:
        """POST /api/v1/m2/agent/test-connection — Agent 연결 테스트."""
        return self._request("POST", "/api/v1/m2/agent/test-connection", json=config)

    def get_available_metrics(self, category: str | None = None) -> dict:
        """GET /api/v1/m2/metrics — 사용 가능 메트릭 조회."""
        params = {"category": category} if category else {}
        return self._request("GET", "/api/v1/m2/metrics", params=params)

    def list_test_suites(self) -> dict:
        """GET /api/v1/m2/suites — TestSuite 목록 조회."""
        return self._request("GET", "/api/v1/m2/suites")

    def delete_test_suite(self, suite_id: str) -> dict:
        """DELETE /api/v1/m2/suites/{id} — TestSuite 삭제."""
        return self._request("DELETE", f"/api/v1/m2/suites/{suite_id}")

    def run_evaluation(self, request: dict) -> dict:
        """POST /api/v1/m2/evaluate — 평가 실행."""
        return self._request("POST", "/api/v1/m2/evaluate", json=request)

    def run_evaluation_async(self, request: dict) -> dict:
        """POST /api/v1/m2/evaluate/async — 비동기 평가 실행."""
        return self._request("POST", "/api/v1/m2/evaluate/async", json=request)

    def evaluate_single_case(self, request: dict) -> dict:
        """POST /api/v1/m2/evaluate/case — 단건 평가."""
        return self._request("POST", "/api/v1/m2/evaluate/case", json=request)

    def run_redteam(self, request: dict) -> dict:
        """POST /api/v1/m2/redteam — RED팀 테스트 실행."""
        return self._request("POST", "/api/v1/m2/redteam", json=request)

    def get_evaluation_run(self, run_id: str) -> dict:
        """GET /api/v1/m2/evaluation-runs/{run_id} — 평가 실행 결과 조회."""
        return self._request("GET", f"/api/v1/m2/evaluation-runs/{run_id}")

    def list_evaluation_runs(self, experiment_id: str | None = None) -> dict:
        """GET /api/v1/m2/evaluation-runs — 평가 실행 목록 조회."""
        params = {"experiment_id": experiment_id} if experiment_id else {}
        return self._request("GET", "/api/v1/m2/evaluation-runs", params=params)

    def transfer_to_m3(self, request: dict) -> dict:
        """POST /api/v1/transfer/results — M3 전달 (Story 3.6 연동 대비)."""
        return self._request("POST", "/api/v1/transfer/results", json=request)

    def list_experiments(self) -> dict:
        """GET /api/v1/experiments — 실험 목록 조회."""
        return self._request("GET", "/api/v1/experiments")

    def delete_experiment(self, experiment_id: str) -> dict:
        """DELETE /api/v1/experiments/{id} — 실험 삭제."""
        return self._request("DELETE", f"/api/v1/experiments/{experiment_id}")

    # Story 3.8: YAML 기반 설정 관리

    def export_config(self, request: dict) -> dict:
        """POST /api/v1/m2/configs/export — 설정 YAML 내보내기."""
        return self._request("POST", "/api/v1/m2/configs/export", json=request)

    def import_config(self, request: dict) -> dict:
        """POST /api/v1/m2/configs/import — 설정 YAML 불러오기."""
        return self._request("POST", "/api/v1/m2/configs/import", json=request)

    def save_config(self, config: dict) -> dict:
        """POST /api/v1/m2/configs/save — 설정 S3 저장."""
        return self._request("POST", "/api/v1/m2/configs/save", json=config)

    def list_configs(self) -> dict:
        """GET /api/v1/m2/configs — 저장된 설정 목록 조회."""
        return self._request("GET", "/api/v1/m2/configs")

    def load_config(self, config_id: str) -> dict:
        """GET /api/v1/m2/configs/{config_id} — 저장된 설정 로딩."""
        return self._request("GET", f"/api/v1/m2/configs/{config_id}")

    # Hotfix: 비동기 RED팀 실행 + 작업 상태 조회

    def run_redteam_async(self, request: dict) -> dict:
        """POST /api/v1/m2/redteam/async — 비동기 RED팀 테스트 실행."""
        return self._request("POST", "/api/v1/m2/redteam/async", json=request)

    def get_task_status(self, task_id: str) -> dict:
        """GET /api/v1/m2/tasks/{task_id}/status — 비동기 작업 상태 조회."""
        return self._request("GET", f"/api/v1/m2/tasks/{task_id}/status")

    # Story 3.9: 취약점 우선순위 계산

    def prioritize_findings(self, request: dict) -> dict:
        """POST /api/v1/m2/redteam/prioritize — 취약점 우선순위 계산."""
        return self._request("POST", "/api/v1/m2/redteam/prioritize", json=request)


class M3ApiClient(_BaseApiClient):
    """M3 모듈 HTTP 클라이언트.

    모든 M3 관련 API 호출이 이 클래스를 통해 이루어진다.
    최적화 작업의 장시간 소요를 고려하여 read timeout을 300초로 설정한다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=300.0),
        )

    def get_pipeline_registry(self) -> dict:
        """GET /api/v1/m3/pipeline/registry — 파이프라인 레지스트리 조회."""
        return self._request("GET", "/api/v1/m3/pipeline/registry")

    def create_pipeline_config(self, request: dict) -> dict:
        """POST /api/v1/m3/pipeline/config — 파이프라인 구성 생성."""
        return self._request("POST", "/api/v1/m3/pipeline/config", json=request)

    def start_optimization(self, request: dict) -> dict:
        """POST /api/v1/m3/optimization/start — 최적화 비동기 시작."""
        return self._request("POST", "/api/v1/m3/optimization/start", json=request)

    def get_optimization_status(self, task_id: str) -> dict:
        """GET /api/v1/m3/optimization/task/{task_id}/status — 작업 상태 조회."""
        return self._request("GET", f"/api/v1/m3/optimization/task/{task_id}/status")

    def get_optimization_run(self, optimization_run_id: str) -> dict:
        """GET /api/v1/m3/optimization/{optimization_run_id} — 실행 기록 조회."""
        return self._request("GET", f"/api/v1/m3/optimization/{optimization_run_id}")

    def get_optimization_report(self, optimization_run_id: str) -> dict:
        """GET /api/v1/m3/optimization/{optimization_run_id}/report — 리포트 조회."""
        return self._request("GET", f"/api/v1/m3/optimization/{optimization_run_id}/report")

    def download_optimization_yaml(self, optimization_run_id: str) -> bytes:
        """GET /api/v1/m3/optimization/{id}/report/download — YAML 다운로드.

        JSON이 아닌 YAML bytes를 반환하므로 _request가 아닌 직접 호출.
        """
        url = f"/api/v1/m3/optimization/{optimization_run_id}/report/download"
        try:
            response = self.client.get(url)
        except httpx.RequestError as e:
            raise ApiClientError(f"서버 연결 실패: {e}", status_code=0) from e
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            try:
                body = e.response.json()
                msg = body.get("error", {}).get("message", str(e))
            except Exception:
                msg = str(e)
            raise ApiClientError(msg, e.response.status_code) from e
        return response.content

    def list_experiments(self) -> dict:
        """GET /api/v1/experiments — 실험 목록 조회."""
        return self._request("GET", "/api/v1/experiments")

    # Story 4.7: YAML 기반 설정 관리

    def export_config(self, request: dict) -> dict:
        """POST /api/v1/m3/config/export — 설정 YAML 내보내기."""
        return self._request("POST", "/api/v1/m3/config/export", json=request)

    def import_config(self, request: dict) -> dict:
        """POST /api/v1/m3/config/import — 설정 YAML 불러오기."""
        return self._request("POST", "/api/v1/m3/config/import", json=request)

    def save_config(self, config: dict) -> dict:
        """POST /api/v1/m3/config/save — 설정 S3 저장."""
        return self._request("POST", "/api/v1/m3/config/save", json=config)

    def list_configs(self) -> dict:
        """GET /api/v1/m3/config — 저장된 설정 목록 조회."""
        return self._request("GET", "/api/v1/m3/config")

    def load_config(self, config_id: str) -> dict:
        """GET /api/v1/m3/config/{config_id} — 저장된 설정 로딩."""
        return self._request("GET", f"/api/v1/m3/config/{config_id}")

    def list_experiment_suites(self, experiment_id: str) -> dict:
        """GET /api/v1/m3/experiments/{id}/test-suites — 실험별 TestSuite 목록 조회."""
        return self._request("GET", f"/api/v1/m3/experiments/{experiment_id}/test-suites")

    def get_data_hints(self, experiment_id: str) -> dict:
        """GET /api/v1/m3/experiments/{id}/data-hints — 실험별 데이터 경로 힌트 조회."""
        return self._request("GET", f"/api/v1/m3/experiments/{experiment_id}/data-hints")


class PipelineApiClient(_BaseApiClient):
    """Pipeline 모듈 HTTP 클라이언트.

    메인 대시보드에서 파이프라인 트리거/상태 조회에 사용한다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=120.0),
        )

    def trigger_pipeline(
        self,
        experiment_id: str,
        m1_config: dict | None = None,
        m2_config: dict | None = None,
        m3_config: dict | None = None,
    ) -> dict:
        """POST /api/v1/pipeline/trigger — 파이프라인 실행 트리거."""
        payload: dict = {"experiment_id": experiment_id}
        if m1_config is not None:
            payload["m1_config"] = m1_config
        if m2_config is not None:
            payload["m2_config"] = m2_config
        if m3_config is not None:
            payload["m3_config"] = m3_config
        return self._request("POST", "/api/v1/pipeline/trigger", json=payload)

    def get_pipeline_status(self, pipeline_run_id: str) -> dict:
        """GET /api/v1/pipeline/status/{pipeline_run_id} — 상태 조회."""
        return self._request("GET", f"/api/v1/pipeline/status/{pipeline_run_id}")

    def list_pipeline_runs(self, limit: int = 20) -> dict:
        """GET /api/v1/pipeline/runs — 최근 실행 목록 조회."""
        return self._request("GET", "/api/v1/pipeline/runs", params={"limit": limit})

    def retry_pipeline(
        self,
        pipeline_run_id: str,
        config_override: dict | None = None,
    ) -> dict:
        """POST /api/v1/pipeline/{pipeline_run_id}/retry — 실패 파이프라인 재실행."""
        payload = None
        if config_override is not None:
            payload = {"config_override": config_override}
        return self._request(
            "POST",
            f"/api/v1/pipeline/{pipeline_run_id}/retry",
            json=payload,
        )


class SettingsApiClient(_BaseApiClient):
    """Settings HTTP 클라이언트.

    설정 페이지에서 설정 조회/갱신에 사용한다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=30.0),
        )

    def get_settings(self) -> dict:
        """GET /api/v1/settings — 현재 설정 조회 (마스킹 처리)."""
        return self._request("GET", "/api/v1/settings")

    def update_settings(self, settings: dict) -> dict:
        """PUT /api/v1/settings — 런타임 설정 갱신."""
        return self._request("PUT", "/api/v1/settings", json=settings)
