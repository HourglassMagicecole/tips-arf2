"""단위 테스트 — Story 3.8 YAML 설정 스키마 유효성.

ExecutionOptions, RedTeamConfigYAML, TestConfigYAML, TestConfigExportRequest,
TestConfigImportRequest, TestConfigImportResponse, TestConfigSaveResponse,
TestConfigListItem 스키마를 검증한다.
"""

import pytest
from pydantic import ValidationError as PydanticValidationError

from modules.m2.schemas import (
    ExecutionOptions,
    RedTeamConfigYAML,
    TestConfigExportRequest,
    TestConfigExportResponse,
    TestConfigImportRequest,
    TestConfigImportResponse,
    TestConfigListItem,
    TestConfigSaveResponse,
    TestConfigYAML,
)


class TestExecutionOptions:
    """ExecutionOptions 스키마 테스트."""

    def test_defaults(self):
        """기본값이 올바르게 설정된다."""
        opts = ExecutionOptions()
        assert opts.timeout_seconds == 3600
        assert opts.async_mode is True
        assert opts.retry_count == 3

    def test_custom_values(self):
        """커스텀 값이 올바르게 설정된다."""
        opts = ExecutionOptions(timeout_seconds=120, async_mode=False, retry_count=5)
        assert opts.timeout_seconds == 120
        assert opts.async_mode is False
        assert opts.retry_count == 5

    def test_timeout_too_small(self):
        """timeout_seconds가 60 미만이면 ValidationError."""
        with pytest.raises(PydanticValidationError):
            ExecutionOptions(timeout_seconds=10)

    def test_timeout_too_large(self):
        """timeout_seconds가 86400 초과이면 ValidationError."""
        with pytest.raises(PydanticValidationError):
            ExecutionOptions(timeout_seconds=100000)

    def test_retry_count_out_of_range(self):
        """retry_count가 범위(0~10) 밖이면 ValidationError."""
        with pytest.raises(PydanticValidationError):
            ExecutionOptions(retry_count=-1)
        with pytest.raises(PydanticValidationError):
            ExecutionOptions(retry_count=20)


class TestRedTeamConfigYAML:
    """RedTeamConfigYAML 스키마 테스트."""

    def test_valid_creation(self):
        """유효한 데이터로 정상 생성."""
        config = RedTeamConfigYAML(categories=["pii", "jailbreak"], num_tests=10)
        assert len(config.categories) == 2
        assert config.num_tests == 10
        assert config.timeout == 3600  # 기본값

    def test_empty_categories(self):
        """categories 빈 리스트 시 ValidationError."""
        with pytest.raises(PydanticValidationError):
            RedTeamConfigYAML(categories=[])

    def test_num_tests_range(self):
        """num_tests 범위 초과 시 ValidationError."""
        with pytest.raises(PydanticValidationError):
            RedTeamConfigYAML(categories=["pii"], num_tests=0)
        with pytest.raises(PydanticValidationError):
            RedTeamConfigYAML(categories=["pii"], num_tests=200)


class TestTestConfigYAML:
    """TestConfigYAML 스키마 테스트."""

    @pytest.fixture
    def valid_data(self):
        return {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-1234567890abcdef",
                "name": "Test Agent",
                "timeout_seconds": 30,
            },
            "metric_names": ["context_precision", "context_recall"],
            "name": "Test Config",
        }

    def test_valid_creation(self, valid_data):
        """유효한 데이터로 정상 생성."""
        config = TestConfigYAML.model_validate(valid_data)
        assert config.name == "Test Config"
        assert config.version == "1.0"
        assert len(config.metric_names) == 2
        assert config.execution_options.timeout_seconds == 3600

    def test_missing_agent_endpoint(self):
        """agent_endpoint 누락 시 ValidationError."""
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(
                {
                    "metric_names": ["context_precision"],
                    "name": "Incomplete",
                }
            )

    def test_empty_metric_names(self, valid_data):
        """metric_names 빈 리스트 시 ValidationError."""
        data = {**valid_data, "metric_names": []}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_invalid_metric_name(self, valid_data):
        """존재하지 않는 메트릭 이름 시 ValidationError."""
        data = {**valid_data, "metric_names": ["nonexistent_metric"]}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_empty_name(self, valid_data):
        """name 빈 문자열 시 ValidationError."""
        data = {**valid_data, "name": ""}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_name_too_long(self, valid_data):
        """name 255자 초과 시 ValidationError."""
        data = {**valid_data, "name": "A" * 256}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_with_redteam_config(self, valid_data):
        """redteam_config 포함 시 정상 생성."""
        data = {
            **valid_data,
            "redteam_config": {"categories": ["pii"], "num_tests": 5},
        }
        config = TestConfigYAML.model_validate(data)
        assert config.redteam_config is not None
        assert config.redteam_config.categories == ["pii"]


class TestRequestResponseSchemas:
    """요청/응답 스키마 테스트."""

    def test_export_request_valid(self):
        """TestConfigExportRequest 정상 생성."""
        req = TestConfigExportRequest(
            metric_names=["context_precision"],
            agent_endpoint={
                "url": "http://agent:8080",
                "api_key": "sk-test",
            },
            name="Export Test",
        )
        assert req.name == "Export Test"

    def test_export_response_valid(self):
        """TestConfigExportResponse 정상 생성."""
        resp = TestConfigExportResponse(yaml_content="test: yaml", name="Test")
        assert resp.yaml_content == "test: yaml"

    def test_import_request_valid(self):
        """TestConfigImportRequest 정상 생성."""
        req = TestConfigImportRequest(yaml_content="agent_endpoint: ...")
        assert isinstance(req.yaml_content, str)

    def test_import_response_with_warnings(self):
        """TestConfigImportResponse warnings 필드."""
        config = TestConfigYAML.model_validate(
            {
                "agent_endpoint": {
                    "url": "http://agent:8080",
                    "api_key": "sk-test1234",
                },
                "metric_names": ["context_precision"],
                "name": "Import Test",
            }
        )
        resp = TestConfigImportResponse(
            config=config,
            validation_warnings=["Warning 1"],
        )
        assert len(resp.validation_warnings) == 1

    def test_save_response_valid(self):
        """TestConfigSaveResponse 정상 생성."""
        from uuid import uuid4

        resp = TestConfigSaveResponse(
            config_id=uuid4(),
            s3_path="configs/m2/test.yaml",
            name="Saved Config",
        )
        assert resp.name == "Saved Config"

    def test_list_item_valid(self):
        """TestConfigListItem 정상 생성."""
        item = TestConfigListItem(
            config_id="config-001",
            name="Config One",
            last_modified=None,
        )
        assert item.config_id == "config-001"
