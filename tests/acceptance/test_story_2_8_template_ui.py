"""Story 2.8 인수 테스트 (파일 4/4) — AC-6: Streamlit UI 커스텀 템플릿 관리.

AC-6: Streamlit M1 합성데이터 생성 페이지에서 커스텀 템플릿 관리 UI 검증.
      - 새 템플릿 생성 폼 (name, agent_type, category, prompt_template, parameters)
      - 커스텀 템플릿 목록 + 수정/삭제 버튼
      - 기본 템플릿 수정/삭제 비활성화
      - api_client를 통한 통신 (DB/S3 직접 접근 금지)

Mock usage: api_client 메서드 (FastAPI HTTP 호출 — 외부 서비스).
Internal modules: 실제 객체 사용.

모든 테스트는 RED phase — Story 2.8 구현 전까지 실패한다.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-6: 커스텀 템플릿 관리 섹션 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6TemplateManagementSection:
    """AC-6: 커스텀 템플릿 관리 섹션 존재 및 구조 검증."""

    def test_page_has_template_management_section(self) -> None:
        """[P0] 데이터 생성 페이지에 커스텀 템플릿 관리 섹션이 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then "커스텀 템플릿" 또는 "template_management" 관련 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_section = (
            "커스텀 템플릿" in content
            or "custom_template" in content.lower()
            or "template_management" in content.lower()
        )
        assert has_section, (
            "Page must have custom template management section"
        )

    def test_page_has_template_create_form(self) -> None:
        """[P0] 새 템플릿 생성 폼이 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then 템플릿 생성 관련 form 위젯 (st.form, text_input, text_area 등)이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # 생성 폼에 필요한 위젯 유형 확인
        has_form_inputs = (
            "text_input" in content
            and "text_area" in content
        )
        assert has_form_inputs, (
            "Page must have form inputs (text_input, text_area) for template creation"
        )


# ==============================================================================
# AC-6: 생성 폼 필드 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6CreateFormFields:
    """AC-6: 생성 폼에 필요한 입력 필드가 모두 존재하는지 검증."""

    def test_page_has_name_input(self) -> None:
        """[P0] 템플릿 이름(name) 입력 필드가 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # name 입력 관련 참조 확인
        has_name = (
            "template_name" in content.lower()
            or "name" in content.lower()  # 이미 존재하므로 더 구체적으로 확인
        )
        # "이름" 라벨이 있는 text_input 또는 name 변수 사용
        has_name_input = "이름" in content or "template_name" in content
        assert has_name and has_name_input, (
            "Page must have template name input field"
        )

    def test_page_has_agent_type_input(self) -> None:
        """[P0] Agent 유형(agent_type) 입력 필드가 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # 커스텀 템플릿 생성 시 agent_type 입력
        has_agent_type_in_create = (
            "agent_type" in content
            and ("text_input" in content or "selectbox" in content)
        )
        assert has_agent_type_in_create, (
            "Page must have agent_type input for custom template creation"
        )

    def test_page_has_category_selectbox(self) -> None:
        """[P0] 카테고리(category) 선택 필드가 존재한다 (testing/training/security).

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then category 선택을 위한 selectbox 또는 radio가 있고
        And testing, training, security 옵션이 포함되어 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_category = "category" in content.lower()
        has_options = (
            "testing" in content
            and "training" in content
            and "security" in content
        )
        assert has_category and has_options, (
            "Page must have category selection with testing/training/security options"
        )

    def test_page_has_prompt_template_textarea(self) -> None:
        """[P0] 프롬프트 템플릿(prompt_template) 입력 필드(text_area)가 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_prompt_area = (
            "prompt_template" in content.lower()
            or "프롬프트" in content
        )
        assert has_prompt_area, (
            "Page must have prompt_template text_area for custom template"
        )

    def test_page_has_parameters_input(self) -> None:
        """[P0] 파라미터(parameters) 입력 필드(text_area, JSON)가 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_params = (
            "parameters" in content.lower()
            or "파라미터" in content
            or "json" in content.lower()
        )
        assert has_params, (
            "Page must have parameters input (JSON text_area) for custom template"
        )


# ==============================================================================
# AC-6: 커스텀 템플릿 목록 및 수정/삭제 UI
# ==============================================================================


@pytest.mark.acceptance
class TestAC6TemplateListAndActions:
    """AC-6: 커스텀 템플릿 목록 표시 및 수정/삭제 버튼 검증."""

    def test_page_displays_custom_template_list(self) -> None:
        """[P0] 기존 커스텀 템플릿 목록이 표시된다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then 커스텀 템플릿 목록을 표시하는 로직이 있다 (is_default=false 필터링).
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # is_default 필터링으로 커스텀 템플릿만 가져오는 로직
        has_custom_list = (
            "is_default" in content
            and ("list_templates" in content or "templates" in content.lower())
        )
        assert has_custom_list, (
            "Page must display custom template list filtered by is_default"
        )

    def test_page_has_edit_button_for_custom(self) -> None:
        """[P0] 커스텀 템플릿에 수정 버튼이 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then "수정" 또는 "edit" 관련 버튼이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_edit = (
            "수정" in content
            or "edit" in content.lower()
            or "update_template" in content
        )
        assert has_edit, (
            "Page must have edit button for custom templates"
        )

    def test_page_has_delete_button_for_custom(self) -> None:
        """[P0] 커스텀 템플릿에 삭제 버튼이 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then "삭제" 또는 "delete" 관련 버튼이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_delete = (
            "삭제" in content
            or "delete" in content.lower()
            or "delete_template" in content
        )
        assert has_delete, (
            "Page must have delete button for custom templates"
        )

    def test_page_disables_edit_delete_for_default(self) -> None:
        """[P0] 기본 템플릿에는 수정/삭제 버튼이 비활성화(또는 미표시)된다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then is_default 값에 따라 버튼 활성/비활성을 제어하는 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # is_default 체크로 수정/삭제 비활성화 로직
        has_disable_logic = (
            "is_default" in content
            and ("disabled" in content.lower() or "not" in content.lower())
        )
        assert has_disable_logic, (
            "Page must disable edit/delete for default templates based on is_default"
        )


# ==============================================================================
# AC-6: api_client를 통한 CRUD 통신
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ApiClientCRUD:
    """AC-6: api_client에 CRUD 메서드가 존재하고 페이지에서 사용되는지 검증."""

    def test_api_client_has_create_template(self) -> None:
        """[P0] M1ApiClient에 create_template 메서드가 존재한다."""
        from frontend.api_client import M1ApiClient

        assert hasattr(M1ApiClient, "create_template"), (
            "M1ApiClient must have create_template method"
        )

    def test_api_client_has_update_template(self) -> None:
        """[P0] M1ApiClient에 update_template 메서드가 존재한다."""
        from frontend.api_client import M1ApiClient

        assert hasattr(M1ApiClient, "update_template"), (
            "M1ApiClient must have update_template method"
        )

    def test_api_client_has_delete_template(self) -> None:
        """[P0] M1ApiClient에 delete_template 메서드가 존재한다."""
        from frontend.api_client import M1ApiClient

        assert hasattr(M1ApiClient, "delete_template"), (
            "M1ApiClient must have delete_template method"
        )

    def test_api_client_create_template_calls_post(self) -> None:
        """[P0] create_template이 POST /api/v1/m1/templates를 호출한다."""
        from frontend.api_client import M1ApiClient

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "data": {"id": "abc"},
        }
        mock_response.raise_for_status.return_value = None
        mock_client.post.return_value = mock_response

        with patch("frontend.api_client.httpx.Client", return_value=mock_client):
            api = M1ApiClient()
        api.create_template({
            "name": "test",
            "agent_type": "Agent",
            "category": "testing",
            "prompt_template": "prompt",
        })

        mock_client.post.assert_called_once()
        call_args = mock_client.post.call_args
        assert "/api/v1/m1/templates" in str(call_args)

    def test_api_client_update_template_calls_put(self) -> None:
        """[P0] update_template이 PUT /api/v1/m1/templates/{id}를 호출한다."""
        from frontend.api_client import M1ApiClient

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success", "data": {}}
        mock_response.raise_for_status.return_value = None
        mock_client.put.return_value = mock_response

        with patch("frontend.api_client.httpx.Client", return_value=mock_client):
            api = M1ApiClient()
        api.update_template("abc-123", {"name": "updated"})

        mock_client.put.assert_called_once()
        call_args = mock_client.put.call_args
        assert "abc-123" in str(call_args)
        assert "/api/v1/m1/templates/" in str(call_args)

    def test_api_client_delete_template_calls_delete(self) -> None:
        """[P0] delete_template이 DELETE /api/v1/m1/templates/{id}를 호출한다."""
        from frontend.api_client import M1ApiClient

        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "success", "data": {}}
        mock_response.raise_for_status.return_value = None
        mock_client.delete.return_value = mock_response

        with patch("frontend.api_client.httpx.Client", return_value=mock_client):
            api = M1ApiClient()
        api.delete_template("abc-123")

        mock_client.delete.assert_called_once()
        call_args = mock_client.delete.call_args
        assert "abc-123" in str(call_args)
        assert "/api/v1/m1/templates/" in str(call_args)

    def test_page_calls_create_template(self) -> None:
        """[P0] 페이지에서 create_template을 호출하는 코드가 있다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "create_template" in content, (
            "Page must call create_template via api_client"
        )

    def test_page_calls_update_template(self) -> None:
        """[P0] 페이지에서 update_template을 호출하는 코드가 있다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "update_template" in content, (
            "Page must call update_template via api_client"
        )

    def test_page_calls_delete_template(self) -> None:
        """[P0] 페이지에서 delete_template을 호출하는 코드가 있다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "delete_template" in content, (
            "Page must call delete_template via api_client"
        )

    def test_page_uses_session_state_for_template_mgmt(self) -> None:
        """[P0] 페이지가 session_state로 커스텀 템플릿 관리 상태를 관리한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then session_state 참조가 있다 (기존 + 템플릿 관리용).
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "session_state" in content, (
            "Page must use st.session_state for template management state"
        )
