"""Story 4.7 단위 테스트 — M3Service 설정 관리 메서드.

TDD Red → Green: export_config, import_config, save_config, list_configs, load_config.
Mock: StorageAdapter만 Mock (외부 서비스, spec=StorageAdapter for AI-P2).
"""

from unittest.mock import MagicMock

import pytest
import yaml

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError, StorageError
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import (
    OptConfigExportRequest,
    OptConfigExportResponse,
    OptConfigImportRequest,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
    PipelineConfigRequest,
)
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage():
    m = MagicMock(spec=StorageAdapter)
    m.default_bucket = "tips-arf2"
    return m


@pytest.fixture
def svc(mock_storage):
    return M3Service(
        autorag_adapter=MagicMock(spec=AutoRAGAdapter),
        storage_adapter=mock_storage,
        analyzer=MagicMock(spec=M3Analyzer),
    )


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
        "metrics": ["faithfulness", "context_precision"],
        "project_dir": "/data/project",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
        "speed_threshold": 0.5,
        "top_k": 10,
        "name": "Test Config",
        "description": "Unit test",
        "version": "1.0",
    }


@pytest.fixture
def valid_yaml_string(valid_config_data):
    return yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)


# ==============================================================================
# export_config
# ==============================================================================


class TestExportConfig:
    """M3Service.export_config() — 동기 메서드."""

    def test_export_returns_yaml_string(self, svc, valid_node):
        req = OptConfigExportRequest(
            nodes=[valid_node],
            metrics=["faithfulness"],
            project_dir="/p",
            qa_data_path="/q",
            corpus_data_path="/c",
            name="Export Test",
        )
        result = svc.export_config(req)
        assert isinstance(result, OptConfigExportResponse)
        assert "metrics" in result.yaml_content
        assert "nodes" in result.yaml_content
        assert result.name == "Export Test"

    def test_export_yaml_roundtrip(self, svc, valid_node):
        """export → YAML 파싱 → 원본과 일치."""
        req = OptConfigExportRequest(
            nodes=[valid_node],
            metrics=["faithfulness", "context_precision"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Roundtrip",
            speed_threshold=0.5,
            top_k=10,
        )
        result = svc.export_config(req)
        parsed = yaml.safe_load(result.yaml_content)
        assert parsed["name"] == "Roundtrip"
        assert parsed["metrics"] == ["faithfulness", "context_precision"]
        assert parsed["speed_threshold"] == 0.5
        assert parsed["top_k"] == 10

    def test_export_can_reconstruct_pipeline_config_request(self, svc, valid_node):
        """export 결과에서 PipelineConfigRequest를 재구성할 수 있다."""
        req = OptConfigExportRequest(
            nodes=[valid_node],
            metrics=["faithfulness"],
            project_dir="/p",
            qa_data_path="/q",
            corpus_data_path="/c",
            name="Reconstruct",
            speed_threshold=0.3,
            top_k=5,
        )
        result = svc.export_config(req)
        parsed = yaml.safe_load(result.yaml_content)

        pipeline_req = PipelineConfigRequest(
            nodes=parsed["nodes"],
            metrics=parsed["metrics"],
            project_dir=parsed["project_dir"],
            qa_data_path=parsed["qa_data_path"],
            corpus_data_path=parsed["corpus_data_path"],
            speed_threshold=parsed.get("speed_threshold"),
            top_k=parsed.get("top_k"),
        )
        assert pipeline_req.metrics == ["faithfulness"]
        assert pipeline_req.speed_threshold == 0.3


# ==============================================================================
# import_config
# ==============================================================================


class TestImportConfig:
    """M3Service.import_config() — 비동기 메서드."""

    @pytest.mark.asyncio
    async def test_import_valid_yaml(self, svc, valid_yaml_string):
        req = OptConfigImportRequest(yaml_content=valid_yaml_string)
        result = await svc.import_config(req)
        assert isinstance(result, OptConfigImportResponse)
        assert result.config.name == "Test Config"
        assert len(result.config.metrics) == 2

    @pytest.mark.asyncio
    async def test_import_invalid_yaml_parse_failed(self, svc):
        req = OptConfigImportRequest(yaml_content=": bad yaml {{{{")
        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(req)
        assert exc_info.value.error_code == "YAML_PARSE_FAILED"

    @pytest.mark.asyncio
    async def test_import_missing_fields_validation_failed(self, svc):
        incomplete = yaml.dump({"metrics": ["faithfulness"], "name": "Inc"})
        req = OptConfigImportRequest(yaml_content=incomplete)
        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(req)
        assert exc_info.value.error_code == "YAML_VALIDATION_FAILED"

    @pytest.mark.asyncio
    async def test_import_invalid_metric_names(self, svc, valid_node):
        data = {
            "nodes": [valid_node],
            "metrics": ["nonexistent_metric"],
            "project_dir": "/p",
            "qa_data_path": "/q",
            "corpus_data_path": "/c",
            "name": "Bad Metrics",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        req = OptConfigImportRequest(yaml_content=yaml_str)
        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(req)
        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"
        assert "nonexistent_metric" in str(exc_info.value.details)

    @pytest.mark.asyncio
    async def test_import_unknown_node_warning(self, svc):
        data = {
            "nodes": [{"node_type": "unknown_node", "modules": [{"module_type": "x", "parameters": {}}]}],
            "metrics": ["faithfulness"],
            "project_dir": "/p",
            "qa_data_path": "/q",
            "corpus_data_path": "/c",
            "name": "Unknown Node",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        req = OptConfigImportRequest(yaml_content=yaml_str)
        result = await svc.import_config(req)
        assert len(result.validation_warnings) > 0
        assert any("unknown_node" in w for w in result.validation_warnings)

    @pytest.mark.asyncio
    async def test_import_unknown_module_warning(self, svc):
        data = {
            "nodes": [{"node_type": "query_expansion", "modules": [{"module_type": "fake_mod", "parameters": {}}]}],
            "metrics": ["faithfulness"],
            "project_dir": "/p",
            "qa_data_path": "/q",
            "corpus_data_path": "/c",
            "name": "Unknown Module",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        req = OptConfigImportRequest(yaml_content=yaml_str)
        result = await svc.import_config(req)
        assert len(result.validation_warnings) > 0
        assert any("fake_mod" in w for w in result.validation_warnings)

    @pytest.mark.asyncio
    async def test_import_hybrid_retrieval_warns_about_auto_included_prerequisites(self, svc):
        data = {
            "nodes": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "hybrid_rrf", "parameters": {}}],
                }
            ],
            "metrics": ["faithfulness"],
            "project_dir": "/p",
            "qa_data_path": "/q",
            "corpus_data_path": "/c",
            "name": "Hybrid Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        req = OptConfigImportRequest(yaml_content=yaml_str)
        result = await svc.import_config(req)

        assert any("자동 포함" in warning for warning in result.validation_warnings)


# ==============================================================================
# save_config
# ==============================================================================


class TestSaveConfig:
    """M3Service.save_config() — 비동기 메서드."""

    @pytest.mark.asyncio
    async def test_save_success(self, svc, mock_storage, valid_config_data):
        config = OptimizationConfigYAML.model_validate(valid_config_data)
        mock_storage.upload.return_value = "configs/m3/some-id.yaml"
        result = await svc.save_config(config)
        assert isinstance(result, OptConfigSaveResponse)
        assert result.name == "Test Config"
        assert "configs/m3/" in result.s3_path
        mock_storage.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_save_storage_error(self, svc, mock_storage, valid_config_data):
        config = OptimizationConfigYAML.model_validate(valid_config_data)
        mock_storage.upload.side_effect = StorageError(
            message="Upload failed",
            error_code="STORAGE_UPLOAD_FAILED",
        )
        with pytest.raises(OptimizationError) as exc_info:
            await svc.save_config(config)
        assert exc_info.value.error_code == "CONFIG_SAVE_FAILED"


# ==============================================================================
# list_configs
# ==============================================================================


class TestListConfigs:
    """M3Service.list_configs() — 비동기 메서드."""

    @pytest.mark.asyncio
    async def test_list_configs_returns_items(self, svc, mock_storage):
        mock_storage.list_objects.return_value = [
            "configs/m3/config-001.yaml",
            "configs/m3/config-002.yaml",
        ]
        y1 = yaml.dump({"name": "Config One"}, default_flow_style=False)
        y2 = yaml.dump({"name": "Config Two"}, default_flow_style=False)
        mock_storage.download.side_effect = [y1.encode(), y2.encode()]

        result = await svc.list_configs()
        assert len(result) == 2
        assert all(isinstance(item, OptConfigListItem) for item in result)
        assert result[0].config_id == "config-001"
        assert result[0].name == "Config One"

    @pytest.mark.asyncio
    async def test_list_configs_empty(self, svc, mock_storage):
        mock_storage.list_objects.return_value = []
        result = await svc.list_configs()
        assert result == []

    @pytest.mark.asyncio
    async def test_list_configs_parse_failure_uses_config_id(self, svc, mock_storage):
        mock_storage.list_objects.return_value = ["configs/m3/cfg-bad.yaml"]
        mock_storage.download.side_effect = Exception("parse error")
        result = await svc.list_configs()
        assert len(result) == 1
        assert result[0].name == "cfg-bad"  # fallback to config_id


# ==============================================================================
# load_config
# ==============================================================================


class TestLoadConfig:
    """M3Service.load_config() — 비동기 메서드."""

    @pytest.mark.asyncio
    async def test_load_config_success(self, svc, mock_storage, valid_yaml_string):
        mock_storage.download.return_value = valid_yaml_string.encode("utf-8")
        result = await svc.load_config("config-001")
        assert isinstance(result, OptimizationConfigYAML)
        assert result.name == "Test Config"
        mock_storage.download.assert_called_once_with("tips-arf2", "configs/m3/config-001.yaml")

    @pytest.mark.asyncio
    async def test_load_config_not_found(self, svc, mock_storage):
        mock_storage.download.side_effect = StorageError(
            message="Not found",
            error_code="STORAGE_NOT_FOUND",
            details={"key": "configs/m3/missing.yaml"},
        )
        with pytest.raises(OptimizationError) as exc_info:
            await svc.load_config("missing")
        assert exc_info.value.error_code == "CONFIG_NOT_FOUND"
