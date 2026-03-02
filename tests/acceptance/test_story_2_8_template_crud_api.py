"""Story 2.8 인수 테스트 (파일 2/4) — AC-1, AC-2, AC-3, AC-5: API 엔드포인트.

AC-1: POST /api/v1/m1/templates — 커스텀 템플릿 생성 API
AC-2: PUT /api/v1/m1/templates/{template_id} — 커스텀 템플릿 수정 API
AC-3: DELETE /api/v1/m1/templates/{template_id} — 커스텀 템플릿 삭제 API
AC-5: GET /api/v1/m1/templates?is_default=false — 필터링 API

DI 배선 검증: CRUD API 엔드포인트가 TemplateService를 올바르게 생성하는지 확인.

Mock usage: AsyncSession (외부 PostgreSQL DB) mock 허용.
Internal modules: 스키마, 에러 계층 실제 객체 사용.

모든 테스트는 RED phase — Story 2.8 구현 전까지 실패한다.
"""

from pathlib import Path
from uuid import uuid4

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: POST /api/v1/m1/templates — 커스텀 템플릿 생성 API
# ==============================================================================


@pytest.mark.acceptance
class TestAC1CreateTemplateAPI:
    """AC-1: POST /api/v1/m1/templates 엔드포인트 검증."""

    def test_create_template_endpoint_exists(self, client) -> None:
        """AC-1: POST /api/v1/m1/templates 엔드포인트가 존재한다.

        Given FastAPI 앱이 실행 중일 때
        When POST /api/v1/m1/templates를 호출하면
        Then 404가 아닌 응답을 받는다 (422 validation error도 허용).
        """
        response = client.post("/api/v1/m1/templates", json={})
        assert response.status_code != 404, (
            "POST /api/v1/m1/templates endpoint must exist"
        )

    def test_create_template_success(self, client) -> None:
        """AC-1: 유효한 요청으로 템플릿 생성 시 200 + APIResponse 반환.

        Given 유효한 TemplateCreateRequest가 주어졌을 때
        When POST /api/v1/m1/templates를 호출하면
        Then status=success이고 data에 TemplateResponse가 포함된다.
        """
        payload = {
            "name": "API 생성 템플릿",
            "agent_type": "테스트Agent",
            "category": "testing",
            "prompt_template": "API로 생성된 프롬프트입니다.",
            "parameters": {"key": "value"},
        }
        response = client.post("/api/v1/m1/templates", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "id" in body["data"]
        assert body["data"]["is_default"] is False

    def test_create_template_missing_name_returns_error(self, client) -> None:
        """AC-1: name이 누락된 경우 에러(400 또는 422)가 반환된다.

        Given name이 빈 문자열인 요청이 주어졌을 때
        When POST /api/v1/m1/templates를 호출하면
        Then 400 또는 422 에러가 발생한다.
        """
        payload = {
            "name": "",
            "agent_type": "Agent",
            "category": "testing",
            "prompt_template": "프롬프트",
        }
        response = client.post("/api/v1/m1/templates", json=payload)
        assert response.status_code in (400, 422)

    def test_create_template_missing_agent_type_returns_error(self, client) -> None:
        """AC-1: agent_type이 빈 문자열인 경우 에러가 반환된다."""
        payload = {
            "name": "유효한 이름",
            "agent_type": "",
            "category": "testing",
            "prompt_template": "프롬프트",
        }
        response = client.post("/api/v1/m1/templates", json=payload)
        assert response.status_code in (400, 422)

    def test_create_template_invalid_category_returns_422(self, client) -> None:
        """AC-1: category가 유효 값이 아닌 경우 HTTP 422가 반환된다.

        Given category가 "invalid_category"인 요청이 주어졌을 때
        When POST /api/v1/m1/templates를 호출하면
        Then Pydantic validation 에러(HTTP 422)가 발생한다.
        """
        payload = {
            "name": "유효한 이름",
            "agent_type": "Agent",
            "category": "invalid_category",
            "prompt_template": "프롬프트",
        }
        response = client.post("/api/v1/m1/templates", json=payload)
        assert response.status_code == 422

    def test_create_template_missing_prompt_template_returns_error(self, client) -> None:
        """AC-1: prompt_template이 빈 문자열인 경우 에러가 반환된다."""
        payload = {
            "name": "유효한 이름",
            "agent_type": "Agent",
            "category": "testing",
            "prompt_template": "",
        }
        response = client.post("/api/v1/m1/templates", json=payload)
        assert response.status_code in (400, 422)


# ==============================================================================
# AC-2: PUT /api/v1/m1/templates/{template_id} — 커스텀 템플릿 수정 API
# ==============================================================================


@pytest.mark.acceptance
class TestAC2UpdateTemplateAPI:
    """AC-2: PUT /api/v1/m1/templates/{template_id} 엔드포인트 검증."""

    def test_update_template_endpoint_exists(self, client) -> None:
        """AC-2: PUT /api/v1/m1/templates/{template_id} 엔드포인트가 존재한다.

        Given FastAPI 앱이 실행 중일 때
        When PUT /api/v1/m1/templates/{uuid}를 호출하면
        Then 404 또는 405가 아닌 응답을 받는다.
        """
        fake_id = str(uuid4())
        response = client.put(
            f"/api/v1/m1/templates/{fake_id}", json={"name": "수정"}
        )
        assert response.status_code not in (404, 405), (
            "PUT /api/v1/m1/templates/{id} endpoint must exist"
        )

    def test_update_default_template_returns_400(self, client) -> None:
        """AC-2: 기본 템플릿 수정 시 400 에러 반환.

        Given 기본 템플릿(is_default=True)의 ID로
        When PUT /api/v1/m1/templates/{id}를 호출하면
        Then DataGenerationError(DEFAULT_TEMPLATE_IMMUTABLE) → 400이 발생한다.
        """
        # 기본 템플릿 ID를 먼저 가져온다 (list_templates에서 is_default=true 필터)
        list_response = client.get("/api/v1/m1/templates", params={"is_default": True})
        if list_response.status_code == 200:
            templates = list_response.json().get("data", {}).get("templates", [])
            default_templates = [t for t in templates if t.get("is_default") is True]
            if default_templates:
                default_id = default_templates[0]["id"]
                response = client.put(
                    f"/api/v1/m1/templates/{default_id}",
                    json={"name": "수정 시도"},
                )
                assert response.status_code == 400
                body = response.json()
                assert body.get("error", {}).get("code") == "DEFAULT_TEMPLATE_IMMUTABLE"
                return
        # 기본 템플릿이 없으면 테스트 skip
        pytest.skip("기본 템플릿이 DB에 없어 테스트 불가")

    def test_update_nonexistent_template_returns_400(self, client) -> None:
        """AC-2: 존재하지 않는 template_id로 수정 시 400 에러 반환."""
        fake_id = str(uuid4())
        response = client.put(
            f"/api/v1/m1/templates/{fake_id}", json={"name": "없는 템플릿"}
        )
        assert response.status_code == 400
        body = response.json()
        assert body.get("error", {}).get("code") == "TEMPLATE_NOT_FOUND"


# ==============================================================================
# AC-3: DELETE /api/v1/m1/templates/{template_id} — 커스텀 템플릿 삭제 API
# ==============================================================================


@pytest.mark.acceptance
class TestAC3DeleteTemplateAPI:
    """AC-3: DELETE /api/v1/m1/templates/{template_id} 엔드포인트 검증."""

    def test_delete_template_endpoint_exists(self, client) -> None:
        """AC-3: DELETE /api/v1/m1/templates/{template_id} 엔드포인트가 존재한다.

        Given FastAPI 앱이 실행 중일 때
        When DELETE /api/v1/m1/templates/{uuid}를 호출하면
        Then 404 또는 405가 아닌 응답을 받는다.
        """
        fake_id = str(uuid4())
        response = client.delete(f"/api/v1/m1/templates/{fake_id}")
        assert response.status_code not in (404, 405), (
            "DELETE /api/v1/m1/templates/{id} endpoint must exist"
        )

    def test_delete_nonexistent_template_returns_400(self, client) -> None:
        """AC-3: 존재하지 않는 template_id로 삭제 시 400 에러 반환."""
        fake_id = str(uuid4())
        response = client.delete(f"/api/v1/m1/templates/{fake_id}")
        assert response.status_code == 400
        body = response.json()
        assert body.get("error", {}).get("code") == "TEMPLATE_NOT_FOUND"


# ==============================================================================
# AC-5: GET /api/v1/m1/templates?is_default=false — 필터링 API
# ==============================================================================


@pytest.mark.acceptance
class TestAC5TemplateFilterAPI:
    """AC-5: is_default 쿼리 파라미터로 필터링하는 API 검증."""

    def test_list_templates_accepts_is_default_param(self, client) -> None:
        """AC-5: GET /api/v1/m1/templates?is_default=false가 정상 동작한다.

        Given is_default=false 쿼리 파라미터가 주어졌을 때
        When GET /api/v1/m1/templates를 호출하면
        Then 200 응답을 받는다.
        """
        response = client.get(
            "/api/v1/m1/templates", params={"is_default": False}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"

    def test_list_templates_is_default_true_returns_only_defaults(
        self, client
    ) -> None:
        """AC-5: is_default=true로 필터링하면 기본 템플릿만 반환된다.

        Given is_default=true 쿼리 파라미터가 주어졌을 때
        When GET /api/v1/m1/templates를 호출하면
        Then 반환된 모든 템플릿의 is_default가 True이다.
        """
        response = client.get(
            "/api/v1/m1/templates", params={"is_default": True}
        )
        assert response.status_code == 200
        body = response.json()
        templates = body.get("data", {}).get("templates", [])
        for tmpl in templates:
            assert tmpl["is_default"] is True

    def test_list_templates_is_default_false_returns_only_custom(
        self, client
    ) -> None:
        """AC-5: is_default=false로 필터링하면 커스텀 템플릿만 반환된다.

        Given is_default=false 쿼리 파라미터가 주어졌을 때
        When GET /api/v1/m1/templates를 호출하면
        Then 반환된 모든 템플릿의 is_default가 False이다.
        """
        response = client.get(
            "/api/v1/m1/templates", params={"is_default": False}
        )
        assert response.status_code == 200
        body = response.json()
        templates = body.get("data", {}).get("templates", [])
        for tmpl in templates:
            assert tmpl["is_default"] is False

    def test_list_templates_without_is_default_returns_all(self, client) -> None:
        """AC-5: is_default 파라미터 없이 호출하면 전체 목록이 반환된다.

        Given is_default 파라미터가 생략되었을 때
        When GET /api/v1/m1/templates를 호출하면
        Then 기존과 동일하게 전체 목록이 반환된다.
        """
        response = client.get("/api/v1/m1/templates")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "templates" in body.get("data", {})


# ==============================================================================
# DI 배선 검증: CRUD 엔드포인트 → TemplateService → DB 세션
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringCRUD:
    """DI 배선: CRUD API 엔드포인트가 TemplateService를 올바르게 생성하는지 검증."""

    def test_m1_router_has_post_templates_route(self) -> None:
        """[DI] m1 라우터에 POST /templates 라우트가 등록되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert 'post("/templates' in content or "@router.post" in content, (
            "m1.py must have POST /templates route"
        )
        # create_template 핸들러가 TemplateService를 사용하는지 확인
        assert "TemplateService" in content

    def test_m1_router_has_put_templates_route(self) -> None:
        """[DI] m1 라우터에 PUT /templates/{template_id} 라우트가 등록되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "put" in content.lower() and "templates" in content, (
            "m1.py must have PUT /templates/{template_id} route"
        )

    def test_m1_router_has_delete_templates_route(self) -> None:
        """[DI] m1 라우터에 DELETE /templates/{template_id} 라우트가 등록되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "delete" in content.lower() and "templates" in content, (
            "m1.py must have DELETE /templates/{template_id} route"
        )

    def test_crud_schemas_imported_in_m1_router(self) -> None:
        """[DI] m1.py에서 TemplateCreateRequest, TemplateUpdateRequest가 import된다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "TemplateCreateRequest" in content, (
            "m1.py must import TemplateCreateRequest"
        )
        assert "TemplateUpdateRequest" in content, (
            "m1.py must import TemplateUpdateRequest"
        )
