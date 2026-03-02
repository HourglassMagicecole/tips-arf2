"""Story 4.7 단위 테스트 — YAML 설정 스키마 유효성 검증.

TDD Red → Green: OptimizationConfigYAML, OptConfigExport/Import 요청/응답 스키마.
Mock: 없음 (순수 스키마 검증).
"""

from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError as PydanticValidationError

from modules.m3.schemas import (
    OptConfigExportRequest,
    OptConfigExportResponse,
    OptConfigImportRequest,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_node():
    return {
        "node_type": "query_expansion",
        "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
    }


@pytest.fixture
def valid_config_data(valid_node):
    return {
        "nodes": [valid_node],
        "metrics": ["retrieval_f1", "bleu"],
        "project_dir": "/data/project",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
        "speed_threshold": 0.5,
        "top_k": 10,
        "name": "Test Config",
        "description": "Unit test config",
        "version": "1.0",
    }


# ==============================================================================
# OptimizationConfigYAML
# ==============================================================================


class TestOptimizationConfigYAML:
    """OptimizationConfigYAML 스키마 유효성."""

    def test_valid_full(self, valid_config_data):
        config = OptimizationConfigYAML.model_validate(valid_config_data)
        assert config.name == "Test Config"
        assert config.version == "1.0"
        assert len(config.nodes) == 1
        assert len(config.metrics) == 2

    def test_valid_minimal(self, valid_node):
        data = {
            "nodes": [valid_node],
            "metrics": ["bleu"],
            "project_dir": "/p",
            "qa_data_path": "/q",
            "corpus_data_path": "/c",
            "name": "Min",
        }
        config = OptimizationConfigYAML.model_validate(data)
        assert config.speed_threshold is None
        assert config.top_k is None
        assert config.description is None
        assert config.version == "1.0"

    def test_empty_nodes_error(self, valid_config_data):
        data = {**valid_config_data, "nodes": []}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_missing_nodes_error(self, valid_config_data):
        data = {k: v for k, v in valid_config_data.items() if k != "nodes"}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_metrics_error(self, valid_config_data):
        data = {**valid_config_data, "metrics": []}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_name_error(self, valid_config_data):
        data = {**valid_config_data, "name": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_name_max_length_error(self, valid_config_data):
        data = {**valid_config_data, "name": "X" * 256}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)

    def test_empty_project_dir_error(self, valid_config_data):
        data = {**valid_config_data, "project_dir": ""}
        with pytest.raises(PydanticValidationError):
            OptimizationConfigYAML.model_validate(data)


# ==============================================================================
# 요청/응답 스키마
# ==============================================================================


class TestExportRequestResponse:

    def test_export_request_valid(self, valid_node):
        req = OptConfigExportRequest(
            nodes=[valid_node],
            metrics=["retrieval_f1"],
            project_dir="/p",
            qa_data_path="/q",
            corpus_data_path="/c",
            name="Export",
        )
        assert req.name == "Export"

    def test_export_response_valid(self):
        resp = OptConfigExportResponse(yaml_content="test: yaml", name="R")
        assert isinstance(resp.yaml_content, str)


class TestImportRequestResponse:

    def test_import_request_valid(self):
        req = OptConfigImportRequest(yaml_content="nodes:\n  - node_type: x")
        assert isinstance(req.yaml_content, str)

    def test_import_response_valid(self, valid_config_data):
        config = OptimizationConfigYAML.model_validate(valid_config_data)
        resp = OptConfigImportResponse(config=config, validation_warnings=["warn"])
        assert len(resp.validation_warnings) == 1

    def test_import_response_empty_warnings(self, valid_config_data):
        config = OptimizationConfigYAML.model_validate(valid_config_data)
        resp = OptConfigImportResponse(config=config, validation_warnings=[])
        assert len(resp.validation_warnings) == 0


class TestSaveListSchemas:

    def test_save_response_valid(self):
        cid = uuid4()
        resp = OptConfigSaveResponse(
            config_id=cid,
            s3_path=f"configs/m3/{cid}.yaml",
            name="Saved",
        )
        assert resp.config_id == cid

    def test_list_item_valid(self):
        item = OptConfigListItem(config_id="c1", name="N1", last_modified=None)
        assert item.config_id == "c1"
        assert item.last_modified is None

    def test_list_item_with_datetime(self):
        now = datetime.now()
        item = OptConfigListItem(config_id="c2", name="N2", last_modified=now)
        assert item.last_modified == now
