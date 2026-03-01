"""M1 관련 FastAPI HTTP 클라이언트.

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


class M1ApiClient:
    """M1 모듈 HTTP 클라이언트.

    모든 M1 관련 API 호출이 이 클래스를 통해 이루어진다.
    Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=120.0),
        )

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
            raise ApiClientError(
                f"서버 연결 실패: {e}", status_code=0
            ) from e
        return self._handle_response(response)

    def list_templates(self, agent_type: str | None = None) -> dict:
        """GET /api/v1/m1/templates — 템플릿 목록 조회."""
        params = {}
        if agent_type and agent_type != "전체":
            params["agent_type"] = agent_type
        return self._request("GET", "/api/v1/m1/templates", params=params)

    def get_template(self, template_id: str) -> dict:
        """GET /api/v1/m1/templates/{template_id} — 템플릿 상세 조회."""
        return self._request("GET", f"/api/v1/m1/templates/{template_id}")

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
