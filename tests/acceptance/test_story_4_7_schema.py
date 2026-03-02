"""Story 4.7 인수 테스트 -- AC-1: OptimizationConfigYAML Pydantic v2 스키마 검증.

AC-1: OptimizationConfigYAML, OptConfigExportRequest/Response,
      OptConfigImportRequest/Response, OptConfigSaveResponse, OptConfigListItem
      Pydantic v2 스키마 정의 + 유효성 검증.

TDD Red Phase: 아직 구현되지 않은 스키마를 검증하므로 ImportError로 실패해야 한다.
Mock: 없음 (순수 스키마 검증).
AI-P2: Mock 미사용.
"""

import pytest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_node_selection():
    """유효한 NodeSelection 데이터."""
    return {
        "node_type": "query_expansion",
        "modules": [
            {
                "module_type": "query_decompose",
                "parameters": {"llm": "openai", "temperature": 0.7},
            }
        ],
    }


@pytest.fixture
def valid_config_data(valid_node_selection):
    """유효한 OptimizationConfigYAML 데이터 딕셔너리."""
    return {
        "nodes": [valid_node_selection],
        "metrics": ["retrieval_f1", "bleu"],
        "project_dir": "/data/projects/my_project",
        "qa_data_path": "/data/qa/qa.parquet",
        "corpus_data_path": "/data/corpus/corpus.parquet",
        "speed_threshold": 0.5,
        "top_k": 10,
        "name": "My Optimization Config",
        "description": "Test configuration for M3 optimization",
        "version": "1.0",
    }


@pytest.fixture
def minimal_config_data(valid_node_selection):
    """최소 필수 필드만 포함한 OptimizationConfigYAML 데이터."""
    return {
        "nodes": [valid_node_selection],
        "metrics": ["retrieval_f1"],
        "project_dir": "/data/projects/test",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
        "name": "Minimal Config",
    }


# ==============================================================================
# AC-1: OptimizationConfigYAML 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1OptimizationConfigYAML:
    """AC-1: OptimizationConfigYAML Pydantic v2 스키마."""

    def test_valid_creation_full_fields(self, valid_config_data):
        """[P0] Given 모든 필드가 포함된 유효한 데이터
        When OptimizationConfigYAML.model_validate() 호출하면
        Then 정상적으로 객체가 생성된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        assert config.name == "My Optimization Config"
        assert len(config.nodes) == 1
        assert len(config.metrics) == 2
        assert config.project_dir == "/data/projects/my_project"
        assert config.qa_data_path == "/data/qa/qa.parquet"
        assert config.corpus_data_path == "/data/corpus/corpus.parquet"
        assert config.speed_threshold == 0.5
        assert config.top_k == 10
        assert config.version == "1.0"
        assert config.description == "Test configuration for M3 optimization"

    def test_valid_creation_minimal_fields(self, minimal_config_data):
        """[P0] Given 최소 필수 필드만 포함된 데이터
        When OptimizationConfigYAML.model_validate() 호출하면
        Then 선택 필드에 기본값이 적용된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(minimal_config_data)
        assert config.name == "Minimal Config"
        assert config.speed_threshold is None
        assert config.top_k is None
        assert config.description is None
        assert config.version == "1.0"

    def test_missing_nodes_raises_error(self, valid_config_data):
        """[P0] Given nodes 필드가 누락된 데이터
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {k: v for k, v in valid_config_data.items() if k != "nodes"}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_nodes_raises_error(self, valid_config_data):
        """[P0] Given nodes가 빈 리스트일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "nodes": []}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_metrics_raises_error(self, valid_config_data):
        """[P0] Given metrics가 빈 리스트일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "metrics": []}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_missing_metrics_raises_error(self, valid_config_data):
        """[P0] Given metrics 필드가 누락된 데이터
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {k: v for k, v in valid_config_data.items() if k != "metrics"}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_missing_project_dir_raises_error(self, valid_config_data):
        """[P0] Given project_dir 필드가 누락된 데이터
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {k: v for k, v in valid_config_data.items() if k != "project_dir"}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_project_dir_raises_error(self, valid_config_data):
        """[P0] Given project_dir가 빈 문자열일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "project_dir": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_qa_data_path_raises_error(self, valid_config_data):
        """[P0] Given qa_data_path가 빈 문자열일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "qa_data_path": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_corpus_data_path_raises_error(self, valid_config_data):
        """[P0] Given corpus_data_path가 빈 문자열일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "corpus_data_path": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_name_empty_raises_error(self, valid_config_data):
        """[P0] Given name이 빈 문자열일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "name": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_name_exceeds_max_length_raises_error(self, valid_config_data):
        """[P0] Given name이 255자를 초과할 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (max_length=255).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "name": "A" * 256}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_name_exact_255_is_valid(self, valid_config_data):
        """[P0] Given name이 정확히 255자일 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then 정상적으로 생성된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "name": "A" * 255}
        config = OptimizationConfigYAML.model_validate(data)
        assert len(config.name) == 255

    def test_version_defaults_to_1_0(self, minimal_config_data):
        """[P0] Given version 필드가 누락될 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then version이 "1.0"으로 기본 설정된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(minimal_config_data)
        assert config.version == "1.0"

    def test_metrics_accepts_any_string(self, valid_config_data):
        """[P0] Given metrics에 임의의 문자열이 포함될 때 (스키마 레벨)
        When OptimizationConfigYAML.model_validate() 호출하면
        Then 스키마 검증은 통과한다 (메트릭 존재 여부는 서비스에서 검증).
        """
        from modules.m3.schemas import OptimizationConfigYAML

        data = {**valid_config_data, "metrics": ["any_metric_string"]}
        config = OptimizationConfigYAML.model_validate(data)
        assert config.metrics == ["any_metric_string"]

    def test_nodes_with_multiple_selections(self, valid_config_data):
        """[P0] Given nodes에 여러 노드 선택이 있을 때
        When OptimizationConfigYAML.model_validate() 호출하면
        Then 모든 노드가 포함된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        data = {
            **valid_config_data,
            "nodes": [
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "hyde", "parameters": {}}],
                },
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                },
            ],
        }
        config = OptimizationConfigYAML.model_validate(data)
        assert len(config.nodes) == 2


# ==============================================================================
# AC-1: 요청/응답 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1RequestResponseSchemas:
    """AC-1: Export/Import 요청/응답 + Save/List 스키마."""

    def test_opt_config_export_request_valid(self, valid_node_selection):
        """[P0] Given 유효한 export 요청 데이터
        When OptConfigExportRequest 생성하면
        Then 정상적으로 생성된다.
        """
        from modules.m3.schemas import OptConfigExportRequest

        req = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["retrieval_f1"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Export Test",
        )
        assert req.name == "Export Test"
        assert len(req.nodes) == 1
        assert len(req.metrics) == 1

    def test_opt_config_export_request_with_optional_fields(self, valid_node_selection):
        """[P0] Given 선택 필드(speed_threshold, top_k)가 포함된 요청
        When OptConfigExportRequest 생성하면
        Then 선택 필드가 반영된다.
        """
        from modules.m3.schemas import OptConfigExportRequest

        req = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["retrieval_f1"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Export Test",
            speed_threshold=0.8,
            top_k=5,
        )
        assert req.speed_threshold == 0.8
        assert req.top_k == 5

    def test_opt_config_export_response_valid(self):
        """[P0] Given 유효한 export 응답 데이터
        When OptConfigExportResponse 생성하면
        Then yaml_content와 name이 포함된다.
        """
        from modules.m3.schemas import OptConfigExportResponse

        resp = OptConfigExportResponse(
            yaml_content="nodes:\n  - node_type: query_expansion\n",
            name="Export Config",
        )
        assert isinstance(resp.yaml_content, str)
        assert resp.name == "Export Config"

    def test_opt_config_import_request_valid(self):
        """[P0] Given 유효한 YAML 문자열을 포함한 import 요청
        When OptConfigImportRequest 생성하면
        Then yaml_content가 포함된다.
        """
        from modules.m3.schemas import OptConfigImportRequest

        req = OptConfigImportRequest(yaml_content="nodes:\n  - node_type: query_expansion\n")
        assert isinstance(req.yaml_content, str)

    def test_opt_config_import_response_valid(self, valid_config_data):
        """[P0] Given 유효한 import 응답 데이터
        When OptConfigImportResponse 생성하면
        Then config와 validation_warnings가 포함된다.
        """
        from modules.m3.schemas import OptConfigImportResponse, OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        resp = OptConfigImportResponse(
            config=config,
            validation_warnings=["알 수 없는 노드 타입: unknown_node"],
        )
        assert resp.config.name == "My Optimization Config"
        assert len(resp.validation_warnings) == 1

    def test_opt_config_import_response_empty_warnings(self, valid_config_data):
        """[P0] Given validation_warnings가 빈 리스트일 때
        When OptConfigImportResponse 생성하면
        Then 정상적으로 생성된다.
        """
        from modules.m3.schemas import OptConfigImportResponse, OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        resp = OptConfigImportResponse(
            config=config,
            validation_warnings=[],
        )
        assert len(resp.validation_warnings) == 0

    def test_opt_config_save_response_valid(self):
        """[P0] Given 유효한 save 응답 데이터
        When OptConfigSaveResponse 생성하면
        Then config_id, s3_path, name이 포함된다.
        """
        from uuid import uuid4

        from modules.m3.schemas import OptConfigSaveResponse

        cid = uuid4()
        resp = OptConfigSaveResponse(
            config_id=cid,
            s3_path=f"configs/m3/{cid}.yaml",
            name="Saved Config",
        )
        assert resp.config_id == cid
        assert "configs/m3/" in resp.s3_path
        assert resp.name == "Saved Config"

    def test_opt_config_list_item_valid(self):
        """[P0] Given 유효한 list item 데이터
        When OptConfigListItem 생성하면
        Then config_id, name, last_modified가 포함된다.
        """
        from modules.m3.schemas import OptConfigListItem

        item = OptConfigListItem(
            config_id="config-001",
            name="Config One",
            last_modified=None,
        )
        assert item.config_id == "config-001"
        assert item.name == "Config One"
        assert item.last_modified is None

    def test_opt_config_list_item_with_last_modified(self):
        """[P0] Given last_modified가 datetime일 때
        When OptConfigListItem 생성하면
        Then last_modified가 반영된다.
        """
        from datetime import datetime

        from modules.m3.schemas import OptConfigListItem

        now = datetime.now()
        item = OptConfigListItem(
            config_id="config-002",
            name="Config Two",
            last_modified=now,
        )
        assert item.last_modified == now
