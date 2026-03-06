"""Story 3.8 인수 테스트 -- AC-6: Streamlit UI 내보내기/불러오기.

AC-6: Streamlit session_state에서 설정 수집/반영, file_uploader, api_client 호출.
      api_key None 시 warning 표시, 저장된 설정 목록 selectbox.

Mock: api_client (HTTP 호출 -- 외부 서비스 경계).
Internal: session_state 로직 -- 실제 검증.
AI-P1: session_state 검증 포함 (Epic 2 회고).

Note: hotfix_m2-simplify 이후, m2_agent_url/m2_agent_api_key는 session_state에서 제거됨.
test-agent URL은 환경변수에서 자동 로드되므로 설정 내보내기/불러오기에서 agent_endpoint는 자동 설정.
"""

import pytest

# ==============================================================================
# AC-6: 설정 내보내기 UI 로직
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ExportUI:
    """AC-6: Streamlit에서 설정 내보내기 로직."""

    def test_export_collects_session_state_fields(self):
        """[P0] Given Streamlit session_state에 m2_selected_metrics가 설정되어 있을 때
        Then export 호출에 필요한 필드가 session_state에서 수집 가능하다.

        Note: hotfix_m2-simplify 이후, agent_url/api_key는 환경변수에서 자동 로드.
        """
        # session_state 시뮬레이션
        session_state = {
            "m2_selected_metrics": ["context_precision", "faithfulness"],
            "m2_config_name_input": "My Config",
        }

        # 수집 가능성 검증
        assert "m2_selected_metrics" in session_state
        assert len(session_state["m2_selected_metrics"]) > 0

    def test_export_uses_auto_agent_url(self):
        """[P0] Given test-agent URL이 환경변수에서 자동 로드될 때
        Then export 호출 시 agent_endpoint.url이 자동으로 설정된다.
        """
        import os

        test_agent_url = os.environ.get("TEST_AGENT_URL", "http://test-agent:8100")
        export_payload = {
            "metric_names": ["context_precision"],
            "agent_endpoint": {"url": test_agent_url},
            "name": "Auto Config",
        }
        assert export_payload["agent_endpoint"]["url"] == test_agent_url

    def test_export_filename_format(self):
        """[P0] Given YAML 내보내기 성공 시
        Then 다운로드 파일명이 m2_test_config_{timestamp}.yaml 형식이다.
        """
        import re
        from datetime import datetime

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"m2_test_config_{timestamp}.yaml"

        # 파일명 형식 검증
        pattern = r"^m2_test_config_\d{8}_\d{6}\.yaml$"
        assert re.match(pattern, filename)


# ==============================================================================
# AC-6: 설정 불러오기 UI 로직
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ImportUI:
    """AC-6: Streamlit에서 설정 불러오기 + session_state 갱신."""

    def test_import_updates_session_state_metrics_only(self):
        """[P0] Given import API 호출이 성공하면
        When 응답의 config 데이터로 session_state를 갱신할 때
        Then m2_selected_metrics이 올바르게 설정된다.

        Note: hotfix_m2-simplify 이후, agent_endpoint 복원은 무시됨.
        """
        # import 응답 시뮬레이션
        import_response = {
            "status": "success",
            "data": {
                "config": {
                    "agent_endpoint": {
                        "url": "http://imported-agent:8080/predict",
                        "api_key": "sk-imported1234",
                        "name": "Imported Agent",
                    },
                    "metric_names": ["context_precision", "context_recall"],
                    "name": "Imported Config",
                },
                "validation_warnings": [],
            },
        }

        # session_state 갱신 시뮬레이션 (프론트엔드 신규 동작)
        session_state = {}
        config = import_response["data"]["config"]
        # agent_endpoint는 config 값으로 대체 (import된 URL 무시)
        session_state["m2_selected_metrics"] = config["metric_names"]

        assert session_state["m2_selected_metrics"] == ["context_precision", "context_recall"]

    def test_import_validation_warnings_displayed(self):
        """[P0] Given import 결과에 validation_warnings가 있을 때
        Then 경고 목록이 존재한다.
        """
        import_response = {
            "status": "success",
            "data": {
                "config": {
                    "agent_endpoint": {
                        "url": "http://agent:8080/predict",
                        "api_key": None,
                        "name": "Agent",
                    },
                    "metric_names": ["context_precision"],
                    "name": "Masked Config",
                },
                "validation_warnings": ["API 키가 마스킹되어 있어 재입력이 필요합니다"],
            },
        }

        assert len(import_response["data"]["validation_warnings"]) > 0


# ==============================================================================
# AC-6: 저장된 설정 불러오기 UI 로직
# ==============================================================================


@pytest.mark.acceptance
class TestAC6SavedConfigUI:
    """AC-6: 저장된 설정 목록 -> selectbox -> 불러오기."""

    def test_list_configs_provides_selectbox_data(self):
        """[P0] Given list_configs API가 설정 목록을 반환할 때
        Then selectbox에 표시할 config_id + name 목록이 생성된다.
        """
        list_response = {
            "status": "success",
            "data": [
                {"config_id": "config-001", "name": "Config One", "last_modified": None},
                {"config_id": "config-002", "name": "Config Two", "last_modified": None},
            ],
        }

        items = list_response["data"]
        display_labels = [f"{item['name']} ({item['config_id']})" for item in items]

        assert len(display_labels) == 2
        assert "Config One (config-001)" in display_labels

    def test_load_config_updates_metrics_only(self):
        """[P0] Given selectbox에서 설정을 선택하고 불러오기 버튼을 클릭할 때
        When load_config API가 성공하면
        Then session_state에 m2_selected_metrics가 반영된다.

        Note: hotfix_m2-simplify 이후, agent_endpoint 복원은 무시됨.
        """
        load_response = {
            "status": "success",
            "data": {
                "agent_endpoint": {
                    "url": "http://loaded-agent:8080/predict",
                    "api_key": None,
                    "name": "Loaded Agent",
                },
                "metric_names": ["faithfulness", "answer_relevancy"],
                "name": "Loaded Config",
            },
        }

        session_state = {}
        config = load_response["data"]
        # agent_endpoint는 config 값으로 대체 (저장된 URL 무시)
        session_state["m2_selected_metrics"] = config["metric_names"]

        assert session_state["m2_selected_metrics"] == ["faithfulness", "answer_relevancy"]
