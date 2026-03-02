"""단위 테스트 — Story 3.8 M2Service 설정 관리 메서드.

export_config, import_config, save_config, list_configs, load_config 메서드를 검증한다.
Mock: StorageAdapter만 (autospec=True). DB Session은 AsyncMock.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import EvaluationError, StorageError
from modules.m2.schemas import (
    AgentEndpointConfig,
    TestConfigExportRequest,
    TestConfigExportResponse,
    TestConfigImportRequest,
    TestConfigImportResponse,
    TestConfigListItem,
    TestConfigSaveResponse,
    TestConfigYAML,
)
from modules.m2.service import M2Service


@pytest.fixture
def mock_db_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    s.get = AsyncMock(return_value=None)
    return s


@pytest.fixture
def mock_storage():
    """StorageAdapter mock (spec=StorageAdapter for AI-P2)."""
    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


@pytest.fixture
def service(mock_db_session, mock_storage):
    """M2Service 인스턴스."""
    return M2Service(session=mock_db_session, storage_adapter=mock_storage)


@pytest.fixture
def valid_config_data():
    """유효한 TestConfigYAML 데이터."""
    return {
        "agent_endpoint": {
            "url": "http://agent:8080/predict",
            "api_key": "sk-1234567890abcdef",
            "name": "Test Agent",
            "timeout_seconds": 30,
        },
        "metric_names": ["context_precision", "context_recall", "faithfulness"],
        "name": "Test Config",
    }


class TestExportConfig:
    """export_config 메서드 테스트."""

    def test_returns_yaml_string(self, service):
        """정상 내보내기 시 YAML 문자열이 반환된다."""
        request = TestConfigExportRequest(
            metric_names=["context_precision"],
            agent_endpoint=AgentEndpointConfig(
                url="http://agent:8080/predict",
                api_key="sk-1234567890abcdef",
            ),
            name="Export Test",
        )
        result = service.export_config(request)
        assert isinstance(result, TestConfigExportResponse)
        assert isinstance(result.yaml_content, str)
        assert "metric_names" in result.yaml_content
        assert result.name == "Export Test"

    def test_masks_api_key(self, service):
        """API 키가 마스킹 처리된다."""
        request = TestConfigExportRequest(
            metric_names=["context_precision"],
            agent_endpoint=AgentEndpointConfig(
                url="http://agent:8080/predict",
                api_key="sk-1234567890abcdef",
            ),
            name="Mask Test",
        )
        result = service.export_config(request)
        assert "sk-1****" in result.yaml_content
        assert "sk-1234567890abcdef" not in result.yaml_content

    def test_is_sync_method(self):
        """export_config는 동기 메서드이다."""
        import inspect

        assert not inspect.iscoroutinefunction(M2Service.export_config)


class TestImportConfig:
    """import_config 메서드 테스트."""

    @pytest.mark.asyncio
    async def test_valid_yaml(self, service, valid_config_data):
        """정상 YAML 파싱 시 TestConfigImportResponse 반환."""
        yaml_str = yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)
        request = TestConfigImportRequest(yaml_content=yaml_str)
        result = await service.import_config(request)
        assert isinstance(result, TestConfigImportResponse)
        assert result.config.name == "Test Config"

    @pytest.mark.asyncio
    async def test_invalid_yaml(self, service):
        """잘못된 YAML 시 YAML_PARSE_FAILED."""
        request = TestConfigImportRequest(yaml_content=": invalid: yaml: {{{{")
        with pytest.raises(EvaluationError) as exc_info:
            await service.import_config(request)
        assert exc_info.value.error_code == "YAML_PARSE_FAILED"

    @pytest.mark.asyncio
    async def test_missing_required_fields(self, service):
        """필수 필드 누락 시 YAML_VALIDATION_FAILED."""
        yaml_str = yaml.dump({"metric_names": ["context_precision"], "name": "Incomplete"})
        request = TestConfigImportRequest(yaml_content=yaml_str)
        with pytest.raises(EvaluationError) as exc_info:
            await service.import_config(request)
        assert exc_info.value.error_code == "YAML_VALIDATION_FAILED"

    @pytest.mark.asyncio
    async def test_invalid_metric_names(self, service):
        """잘못된 메트릭 이름 시 INVALID_METRIC_NAMES."""
        data = {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-test1234",
            },
            "metric_names": ["bad_metric"],
            "name": "Bad Metrics",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        request = TestConfigImportRequest(yaml_content=yaml_str)
        with pytest.raises(EvaluationError) as exc_info:
            await service.import_config(request)
        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"

    @pytest.mark.asyncio
    async def test_masked_api_key_detection(self, service):
        """마스킹된 api_key 감지 시 None + warnings."""
        data = {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-1****",
            },
            "metric_names": ["context_precision"],
            "name": "Masked Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False, allow_unicode=True)
        request = TestConfigImportRequest(yaml_content=yaml_str)
        result = await service.import_config(request)
        assert result.config.agent_endpoint.api_key is None
        assert len(result.validation_warnings) > 0


class TestSaveConfig:
    """save_config 메서드 테스트."""

    @pytest.mark.asyncio
    async def test_uploads_to_s3(self, service, mock_storage, valid_config_data):
        """S3 업로드 호출 및 config_id 반환."""
        config = TestConfigYAML.model_validate(valid_config_data)
        mock_storage.upload.return_value = "configs/m2/some-id.yaml"

        result = await service.save_config(config)
        assert isinstance(result, TestConfigSaveResponse)
        assert result.config_id is not None
        assert "configs/m2/" in result.s3_path
        assert result.name == "Test Config"
        mock_storage.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_storage_error(self, service, mock_storage, valid_config_data):
        """S3 업로드 실패 시 CONFIG_SAVE_FAILED."""
        config = TestConfigYAML.model_validate(valid_config_data)
        mock_storage.upload.side_effect = StorageError(
            message="S3 업로드 실패",
            error_code="STORAGE_UPLOAD_FAILED",
        )
        with pytest.raises(EvaluationError) as exc_info:
            await service.save_config(config)
        assert exc_info.value.error_code == "CONFIG_SAVE_FAILED"


class TestListConfigs:
    """list_configs 메서드 테스트."""

    @pytest.mark.asyncio
    async def test_returns_list(self, service, mock_storage):
        """S3 목록 조회 시 TestConfigListItem 리스트 반환."""
        mock_storage.list_objects.return_value = [
            "configs/m2/config-001.yaml",
            "configs/m2/config-002.yaml",
        ]
        yaml1 = yaml.dump({"name": "Config One"}).encode("utf-8")
        yaml2 = yaml.dump({"name": "Config Two"}).encode("utf-8")
        mock_storage.download.side_effect = [yaml1, yaml2]

        result = await service.list_configs()
        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(item, TestConfigListItem) for item in result)
        assert result[0].config_id == "config-001"

    @pytest.mark.asyncio
    async def test_empty_list(self, service, mock_storage):
        """S3에 파일이 없을 때 빈 리스트."""
        mock_storage.list_objects.return_value = []
        result = await service.list_configs()
        assert result == []


class TestLoadConfig:
    """load_config 메서드 테스트."""

    @pytest.mark.asyncio
    async def test_loads_from_s3(self, service, mock_storage, valid_config_data):
        """S3에서 파일 다운로드 + 파싱 후 TestConfigYAML 반환."""
        yaml_str = yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)
        mock_storage.download.return_value = yaml_str.encode("utf-8")

        result = await service.load_config("config-001")
        assert isinstance(result, TestConfigYAML)
        assert result.name == "Test Config"
        mock_storage.download.assert_called_once_with("tips-arf2", "configs/m2/config-001.yaml")

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_storage):
        """S3에 파일이 없으면 CONFIG_NOT_FOUND."""
        mock_storage.download.side_effect = StorageError(
            message="객체를 찾을 수 없습니다",
            error_code="STORAGE_NOT_FOUND",
            details={"key": "configs/m2/nonexistent.yaml"},
        )
        with pytest.raises(EvaluationError) as exc_info:
            await service.load_config("nonexistent")
        assert exc_info.value.error_code == "CONFIG_NOT_FOUND"
