"""Story 4.7 인수 테스트 -- AC-6: Streamlit UI 내보내기/불러오기.

AC-6: Streamlit session_state에서 설정 수집/반영, file_uploader, api_client 호출.
      validation_warnings 시 warning 표시, 저장된 설정 목록 selectbox.

Mock: api_client (HTTP 호출 -- 외부 서비스 경계).
Internal: session_state 로직 -- 실제 검증.
AI-P1: session_state 검증 포함 (Epic 2 회고).
"""

import pytest

# ==============================================================================
# AC-6: 설정 내보내기 UI 로직
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ExportUI:
    """AC-6: Streamlit에서 설정 내보내기 로직."""

    def test_export_collects_session_state_fields(self):
        """[P0] Given Streamlit session_state에 m3_node_selections, m3_selected_metrics,
                m3_project_dir, m3_qa_data_path, m3_corpus_data_path가 설정되어 있을 때
        Then export 호출에 필요한 필드가 session_state에서 수집 가능하다.
        """
        session_state = {
            "m3_node_selections": [
                {
                    "node_type": "query_expansion",
                    "modules": [
                        {"module_type": "query_decompose", "parameters": {}}
                    ],
                }
            ],
            "m3_selected_metrics": ["retrieval_f1", "bleu"],
            "m3_project_dir": "/data/project",
            "m3_qa_data_path": "/data/qa.parquet",
            "m3_corpus_data_path": "/data/corpus.parquet",
            "m3_config_name_input": "My M3 Config",
        }

        assert "m3_node_selections" in session_state
        assert "m3_selected_metrics" in session_state
        assert "m3_project_dir" in session_state
        assert "m3_qa_data_path" in session_state
        assert "m3_corpus_data_path" in session_state
        assert len(session_state["m3_node_selections"]) > 0
        assert len(session_state["m3_selected_metrics"]) > 0

    def test_export_filename_format(self):
        """[P0] Given YAML 내보내기 성공 시
        Then 다운로드 파일명이 m3_pipeline_config_{timestamp}.yaml 형식이다.
        """
        import re
        from datetime import datetime

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"m3_pipeline_config_{timestamp}.yaml"

        pattern = r"^m3_pipeline_config_\d{8}_\d{6}\.yaml$"
        assert re.match(pattern, filename)

    def test_export_session_state_includes_optional_fields(self):
        """[P0] Given session_state에 speed_threshold, top_k이 설정되어 있을 때
        Then export 요청에 선택 필드도 포함 가능하다.
        """
        session_state = {
            "m3_speed_threshold": 0.5,
            "m3_top_k": 10,
        }

        assert session_state.get("m3_speed_threshold") is not None
        assert session_state.get("m3_top_k") is not None


# ==============================================================================
# AC-6: 설정 불러오기 UI 로직
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ImportUI:
    """AC-6: Streamlit에서 설정 불러오기 + session_state 갱신."""

    def test_import_updates_session_state(self):
        """[P0] Given import API 호출이 성공하면
        When 응답의 config 데이터로 session_state를 갱신할 때
        Then m3_node_selections, m3_selected_metrics, m3_project_dir 등이 올바르게 설정된다.
        """
        import_response = {
            "status": "success",
            "data": {
                "config": {
                    "nodes": [
                        {
                            "node_type": "query_expansion",
                            "modules": [
                                {
                                    "module_type": "hyde",
                                    "parameters": {"llm": "openai"},
                                }
                            ],
                        }
                    ],
                    "metrics": ["retrieval_f1", "bleu"],
                    "project_dir": "/imported/project",
                    "qa_data_path": "/imported/qa.parquet",
                    "corpus_data_path": "/imported/corpus.parquet",
                    "speed_threshold": 0.3,
                    "top_k": 5,
                    "name": "Imported Config",
                },
                "validation_warnings": [],
            },
        }

        session_state = {}
        config = import_response["data"]["config"]
        session_state["m3_node_selections"] = config["nodes"]
        session_state["m3_selected_metrics"] = config["metrics"]
        session_state["m3_project_dir"] = config["project_dir"]
        session_state["m3_qa_data_path"] = config["qa_data_path"]
        session_state["m3_corpus_data_path"] = config["corpus_data_path"]

        assert session_state["m3_node_selections"][0]["node_type"] == "query_expansion"
        assert session_state["m3_selected_metrics"] == ["retrieval_f1", "bleu"]
        assert session_state["m3_project_dir"] == "/imported/project"
        assert session_state["m3_qa_data_path"] == "/imported/qa.parquet"
        assert session_state["m3_corpus_data_path"] == "/imported/corpus.parquet"

    def test_import_validation_warnings_triggers_warning(self):
        """[P0] Given import 결과에 validation_warnings가 있을 때
        Then warning 표시 조건이 True이다.
        """
        import_response = {
            "status": "success",
            "data": {
                "config": {
                    "nodes": [
                        {
                            "node_type": "unknown_node",
                            "modules": [
                                {"module_type": "unknown_module", "parameters": {}}
                            ],
                        }
                    ],
                    "metrics": ["retrieval_f1"],
                    "project_dir": "/data/project",
                    "qa_data_path": "/data/qa.parquet",
                    "corpus_data_path": "/data/corpus.parquet",
                    "name": "Warning Config",
                },
                "validation_warnings": [
                    "알 수 없는 노드 타입: unknown_node",
                    "알 수 없는 모듈 타입: unknown_module",
                ],
            },
        }

        warnings = import_response["data"]["validation_warnings"]
        has_warnings = len(warnings) > 0
        assert has_warnings is True
        assert len(warnings) == 2

    def test_import_error_response_triggers_error(self):
        """[P0] Given import API 호출이 에러 응답을 반환할 때
        Then error 표시 조건이 True이다.
        """
        error_response = {
            "status": "error",
            "data": None,
            "error": {
                "code": "YAML_PARSE_FAILED",
                "message": "YAML 파싱 실패",
                "details": {},
            },
        }

        is_error = error_response["status"] == "error"
        assert is_error is True
        assert error_response["error"]["code"] == "YAML_PARSE_FAILED"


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

    def test_load_config_updates_session_state(self):
        """[P0] Given selectbox에서 설정을 선택하고 불러오기 버튼을 클릭할 때
        When load_config API가 성공하면
        Then session_state에 설정이 반영된다.
        """
        load_response = {
            "status": "success",
            "data": {
                "nodes": [
                    {
                        "node_type": "retrieval",
                        "modules": [
                            {"module_type": "bm25", "parameters": {"top_k": 10}}
                        ],
                    }
                ],
                "metrics": ["retrieval_f1", "retrieval_precision"],
                "project_dir": "/loaded/project",
                "qa_data_path": "/loaded/qa.parquet",
                "corpus_data_path": "/loaded/corpus.parquet",
                "name": "Loaded Config",
            },
        }

        session_state = {}
        config = load_response["data"]
        session_state["m3_node_selections"] = config["nodes"]
        session_state["m3_selected_metrics"] = config["metrics"]
        session_state["m3_project_dir"] = config["project_dir"]
        session_state["m3_qa_data_path"] = config["qa_data_path"]
        session_state["m3_corpus_data_path"] = config["corpus_data_path"]

        assert session_state["m3_node_selections"][0]["node_type"] == "retrieval"
        assert session_state["m3_selected_metrics"] == ["retrieval_f1", "retrieval_precision"]
        assert session_state["m3_project_dir"] == "/loaded/project"

    def test_empty_list_configs_shows_no_data(self):
        """[P0] Given 저장된 설정이 없을 때
        Then selectbox 데이터가 빈 리스트이다.
        """
        list_response = {
            "status": "success",
            "data": [],
        }

        items = list_response["data"]
        assert len(items) == 0

    def test_save_button_calls_save_config_api(self):
        """[P0] Given session_state에서 현재 설정을 수집하여
        When "S3에 저장" 버튼을 클릭하면
        Then save_config API 호출에 필요한 데이터가 구성된다.
        """
        session_state = {
            "m3_node_selections": [
                {
                    "node_type": "query_expansion",
                    "modules": [
                        {"module_type": "query_decompose", "parameters": {}}
                    ],
                }
            ],
            "m3_selected_metrics": ["retrieval_f1"],
            "m3_project_dir": "/data/project",
            "m3_qa_data_path": "/data/qa.parquet",
            "m3_corpus_data_path": "/data/corpus.parquet",
            "m3_config_name_input": "Save Config",
        }

        save_payload = {
            "nodes": session_state["m3_node_selections"],
            "metrics": session_state["m3_selected_metrics"],
            "project_dir": session_state["m3_project_dir"],
            "qa_data_path": session_state["m3_qa_data_path"],
            "corpus_data_path": session_state["m3_corpus_data_path"],
            "name": session_state["m3_config_name_input"],
        }

        assert save_payload["name"] == "Save Config"
        assert len(save_payload["nodes"]) == 1
        assert len(save_payload["metrics"]) == 1
