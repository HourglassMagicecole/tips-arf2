"""Story 3.8 인수 테스트 — AC-1~5: YAML 기반 테스트 설정 파일 (스키마 + 서비스).

AC-1: TestConfigYAML, ExecutionOptions, RedTeamConfigYAML Pydantic v2 스키마 정의.
AC-2: M2Service.export_config() — YAML 내보내기, API 키 마스킹.
AC-3: M2Service.import_config() — YAML 파싱, 마스킹 api_key 감지.
AC-4: 에러 처리 — 잘못된 YAML, 필수 필드 누락, 잘못된 메트릭 이름.
AC-5: S3 저장/목록/로딩 — save_config, list_configs, load_config.

Mock: StorageAdapter (외부 서비스만). DB Session은 AsyncMock.
Internal: M2Service, TestConfigYAML, 기타 스키마 — 실제 객체 사용.
AI-P2: 모든 Mock에 spec= 또는 autospec=True 사용.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.adapters.storage_adapter import StorageAdapter

# ==============================================================================
# Fixtures
# ==============================================================================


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
def mock_storage_adapter():
    """StorageAdapter mock (spec=StorageAdapter for AI-P2)."""
    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


def _m2_svc(db, storage):
    """M2Service 생성 헬퍼."""
    from modules.m2.service import M2Service

    return M2Service(session=db, storage_adapter=storage)


@pytest.fixture
def valid_config_data():
    """유효한 TestConfigYAML 데이터 딕셔너리."""
    return {
        "agent_endpoint": {
            "url": "http://agent:8080/predict",
            "api_key": "sk-1234567890abcdef",
            "name": "Test Agent",
            "timeout_seconds": 30,
        },
        "metric_names": ["context_precision", "context_recall", "faithfulness"],
        "execution_options": {
            "timeout_seconds": 3600,
            "async_mode": True,
            "retry_count": 3,
        },
        "redteam_config": {
            "categories": ["pii", "jailbreak"],
            "num_tests": 5,
            "timeout": 3600,
        },
        "name": "My Test Config",
        "description": "Test configuration for M2 evaluation",
        "version": "1.0",
    }


@pytest.fixture
def valid_yaml_string(valid_config_data):
    """유효한 YAML 문자열."""
    import yaml

    return yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)


# ==============================================================================
# AC-1: 테스트 설정 YAML 스키마 정의
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SchemaDefinition:
    """AC-1: TestConfigYAML, ExecutionOptions, RedTeamConfigYAML Pydantic v2 스키마."""

    def test_test_config_yaml_valid_creation(self, valid_config_data):
        """[P0] Given 유효한 설정 데이터
        When TestConfigYAML.model_validate() 호출하면
        Then 정상적으로 객체가 생성된다.
        """
        from modules.m2.schemas import TestConfigYAML

        config = TestConfigYAML.model_validate(valid_config_data)
        assert config.name == "My Test Config"
        assert len(config.metric_names) == 3
        assert config.version == "1.0"

    def test_test_config_yaml_missing_required_field(self):
        """[P0] Given agent_endpoint가 누락된 데이터
        When TestConfigYAML.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import TestConfigYAML

        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate({
                "metric_names": ["context_precision"],
                "name": "Incomplete Config",
            })

    def test_test_config_yaml_empty_metric_names(self, valid_config_data):
        """[P0] Given metric_names가 빈 리스트일 때
        When TestConfigYAML.model_validate() 호출하면
        Then ValidationError 발생 (min_length=1).
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import TestConfigYAML

        data = {**valid_config_data, "metric_names": []}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_test_config_yaml_invalid_metric_name(self, valid_config_data):
        """[P0] Given metric_names에 존재하지 않는 메트릭 이름이 포함될 때
        When TestConfigYAML.model_validate() 호출하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import TestConfigYAML

        data = {**valid_config_data, "metric_names": ["nonexistent_metric"]}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

    def test_execution_options_defaults(self):
        """[P0] Given ExecutionOptions를 기본값으로 생성하면
        Then timeout_seconds=3600, async_mode=True, retry_count=3.
        """
        from modules.m2.schemas import ExecutionOptions

        opts = ExecutionOptions()
        assert opts.timeout_seconds == 3600
        assert opts.async_mode is True
        assert opts.retry_count == 3

    def test_execution_options_timeout_range(self):
        """[P0] Given timeout_seconds가 범위(60~86400)를 초과하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import ExecutionOptions

        with pytest.raises(PydanticValidationError):
            ExecutionOptions(timeout_seconds=10)  # too small

        with pytest.raises(PydanticValidationError):
            ExecutionOptions(timeout_seconds=100000)  # too large

    def test_redteam_config_yaml_valid(self):
        """[P0] Given 유효한 RedTeamConfigYAML 데이터
        When 모델 생성하면
        Then 정상적으로 생성된다.
        """
        from modules.m2.schemas import RedTeamConfigYAML

        config = RedTeamConfigYAML(
            categories=["pii", "jailbreak"],
            num_tests=10,
            timeout=7200,
        )
        assert len(config.categories) == 2
        assert config.num_tests == 10

    def test_redteam_config_yaml_empty_categories(self):
        """[P0] Given categories가 빈 리스트일 때
        When RedTeamConfigYAML 생성하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import RedTeamConfigYAML

        with pytest.raises(PydanticValidationError):
            RedTeamConfigYAML(categories=[], num_tests=5)

    def test_test_config_export_request_valid(self):
        """[P0] Given 유효한 TestConfigExportRequest 데이터
        When 모델 생성하면
        Then 정상적으로 생성된다.
        """
        from modules.m2.schemas import TestConfigExportRequest

        req = TestConfigExportRequest(
            metric_names=["context_precision"],
            agent_endpoint={
                "url": "http://agent:8080/predict",
                "api_key": "sk-test",
            },
            name="Export Config",
        )
        assert req.name == "Export Config"
        assert len(req.metric_names) == 1

    def test_test_config_import_response_with_warnings(self):
        """[P0] Given TestConfigImportResponse에 validation_warnings가 있을 때
        Then warnings 리스트에 접근 가능.
        """
        from modules.m2.schemas import TestConfigImportResponse, TestConfigYAML

        # TestConfigYAML을 먼저 생성 (유효한 데이터)
        config = TestConfigYAML.model_validate({
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-test1234",
            },
            "metric_names": ["context_precision"],
            "name": "Import Test",
        })

        resp = TestConfigImportResponse(
            config=config,
            validation_warnings=["API 키가 마스킹되어 있어 재입력이 필요합니다"],
        )
        assert len(resp.validation_warnings) == 1

    def test_test_config_yaml_name_length_validation(self, valid_config_data):
        """[P0] Given name이 빈 문자열이거나 255자를 초과하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m2.schemas import TestConfigYAML

        # 빈 이름
        data = {**valid_config_data, "name": ""}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)

        # 255자 초과
        data = {**valid_config_data, "name": "A" * 256}
        with pytest.raises(PydanticValidationError):
            TestConfigYAML.model_validate(data)


# ==============================================================================
# AC-2: 테스트 설정 YAML 내보내기 (Export)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2Export:
    """AC-2: M2Service.export_config() — YAML 내보내기, API 키 마스킹."""

    def test_export_config_returns_yaml_string(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given 유효한 export 요청
        When export_config() 호출하면
        Then TestConfigExportResponse.yaml_content에 YAML 문자열이 반환된다.
        """
        from modules.m2.schemas import (
            AgentEndpointConfig,
            TestConfigExportRequest,
            TestConfigExportResponse,
        )

        request = TestConfigExportRequest(
            metric_names=["context_precision", "faithfulness"],
            agent_endpoint=AgentEndpointConfig(
                url="http://agent:8080/predict",
                api_key="sk-1234567890abcdef",
                name="Test Agent",
            ),
            name="Export Test",
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = svc.export_config(request)

        assert isinstance(result, TestConfigExportResponse)
        assert isinstance(result.yaml_content, str)
        assert "metric_names" in result.yaml_content
        assert result.name == "Export Test"

    def test_export_config_masks_api_key(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given API 키가 'sk-1234567890abcdef'일 때
        When export_config() 호출하면
        Then YAML 내용에 마스킹된 키(앞 4자 + '****')가 포함된다.
        """
        from modules.m2.schemas import (
            AgentEndpointConfig,
            TestConfigExportRequest,
        )

        request = TestConfigExportRequest(
            metric_names=["context_precision"],
            agent_endpoint=AgentEndpointConfig(
                url="http://agent:8080/predict",
                api_key="sk-1234567890abcdef",
            ),
            name="Mask Test",
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = svc.export_config(request)

        # YAML 내용에 마스킹된 키가 포함되어야 함
        assert "sk-1****" in result.yaml_content
        # 원본 키가 노출되지 않아야 함
        assert "sk-1234567890abcdef" not in result.yaml_content

    def test_export_config_is_sync_method(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given export_config가 동기 메서드인지 확인
        Then async가 아닌 일반 함수이다 (I/O 없이 메모리 내 변환만).
        """
        import inspect

        from modules.m2.service import M2Service

        assert not inspect.iscoroutinefunction(M2Service.export_config)


# ==============================================================================
# AC-3: 테스트 설정 YAML 불러오기 (Import)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Import:
    """AC-3: M2Service.import_config() — YAML 파싱, 마스킹 api_key 감지."""

    @pytest.mark.asyncio
    async def test_import_config_valid_yaml(
        self, mock_db_session, mock_storage_adapter, valid_yaml_string
    ):
        """[P0] Given 유효한 YAML 문자열
        When import_config() 호출하면
        Then TestConfigImportResponse가 반환되고 config 필드에 파싱된 설정이 있다.
        """
        from modules.m2.schemas import (
            TestConfigImportRequest,
            TestConfigImportResponse,
        )

        request = TestConfigImportRequest(yaml_content=valid_yaml_string)
        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.import_config(request)

        assert isinstance(result, TestConfigImportResponse)
        assert result.config.name == "My Test Config"
        assert len(result.config.metric_names) == 3

    @pytest.mark.asyncio
    async def test_import_config_masked_api_key_detection(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given YAML에 마스킹된 api_key(앞 4자 + '****')가 포함될 때
        When import_config() 호출하면
        Then api_key가 None으로 설정되고 validation_warnings에 메시지가 추가된다.
        """
        import yaml

        from modules.m2.schemas import TestConfigImportRequest

        data = {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-1****",
                "name": "Masked Agent",
            },
            "metric_names": ["context_precision"],
            "name": "Masked Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False, allow_unicode=True)
        request = TestConfigImportRequest(yaml_content=yaml_str)

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.import_config(request)

        assert result.config.agent_endpoint.api_key is None
        assert len(result.validation_warnings) > 0
        assert any("마스킹" in w or "재입력" in w for w in result.validation_warnings)

    @pytest.mark.asyncio
    async def test_import_export_roundtrip(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given export → import 라운드트립
        Then api_key를 제외한 나머지 필드가 일치한다.
        """
        from modules.m2.schemas import (
            AgentEndpointConfig,
            TestConfigExportRequest,
            TestConfigImportRequest,
        )

        # 1. Export
        export_req = TestConfigExportRequest(
            metric_names=["context_precision", "faithfulness"],
            agent_endpoint=AgentEndpointConfig(
                url="http://agent:8080/predict",
                api_key="sk-roundtrip-key",
                name="Roundtrip Agent",
            ),
            name="Roundtrip Config",
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        export_result = svc.export_config(export_req)

        # 2. Import (exported YAML)
        import_req = TestConfigImportRequest(yaml_content=export_result.yaml_content)
        import_result = await svc.import_config(import_req)

        # 3. 비교 (api_key 제외)
        assert import_result.config.name == "Roundtrip Config"
        assert import_result.config.metric_names == ["context_precision", "faithfulness"]
        assert str(import_result.config.agent_endpoint.url) == "http://agent:8080/predict"


# ==============================================================================
# AC-4: 잘못된 YAML 파일 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ErrorHandling:
    """AC-4: 잘못된 YAML, 필수 필드 누락, 잘못된 메트릭 이름 에러 처리."""

    @pytest.mark.asyncio
    async def test_invalid_yaml_parse_failed(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given 유효하지 않은 YAML 문자열
        When import_config() 호출하면
        Then EvaluationError(YAML_PARSE_FAILED) 발생.
        """
        from core.exceptions import EvaluationError
        from modules.m2.schemas import TestConfigImportRequest

        request = TestConfigImportRequest(yaml_content=": invalid: yaml: {{{{")
        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "YAML_PARSE_FAILED"

    @pytest.mark.asyncio
    async def test_missing_required_fields_validation_failed(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given YAML 파싱은 성공하지만 필수 필드(agent_endpoint)가 누락될 때
        When import_config() 호출하면
        Then EvaluationError(YAML_VALIDATION_FAILED) 발생하고 details에 누락 필드 포함.
        """
        import yaml

        from core.exceptions import EvaluationError
        from modules.m2.schemas import TestConfigImportRequest

        incomplete_data = {"metric_names": ["context_precision"], "name": "Incomplete"}
        yaml_str = yaml.dump(incomplete_data, default_flow_style=False)
        request = TestConfigImportRequest(yaml_content=yaml_str)

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "YAML_VALIDATION_FAILED"
        assert exc_info.value.details is not None

    @pytest.mark.asyncio
    async def test_invalid_metric_names_error(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given metric_names에 존재하지 않는 메트릭 이름이 포함될 때
        When import_config() 호출하면
        Then EvaluationError(INVALID_METRIC_NAMES) 발생하고 details에 잘못된 이름 포함.
        """
        import yaml

        from core.exceptions import EvaluationError
        from modules.m2.schemas import TestConfigImportRequest

        data = {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-validkey1234",
            },
            "metric_names": ["nonexistent_metric", "another_bad_metric"],
            "name": "Bad Metrics Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        request = TestConfigImportRequest(yaml_content=yaml_str)

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"
        assert "nonexistent_metric" in str(exc_info.value.details)


# ==============================================================================
# AC-5: S3 저장/목록/로딩
# ==============================================================================


@pytest.mark.acceptance
class TestAC5S3ConfigManagement:
    """AC-5: save_config, list_configs, load_config S3 연동."""

    @pytest.mark.asyncio
    async def test_save_config_uploads_to_s3(
        self, mock_db_session, mock_storage_adapter, valid_config_data
    ):
        """[P0] Given 유효한 TestConfigYAML
        When save_config() 호출하면
        Then S3에 업로드되고 config_id가 반환된다.
        """
        from modules.m2.schemas import TestConfigSaveResponse, TestConfigYAML

        config = TestConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.return_value = "configs/m2/some-id.yaml"

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.save_config(config)

        assert isinstance(result, TestConfigSaveResponse)
        assert result.config_id is not None
        assert "configs/m2/" in result.s3_path
        assert result.name == "My Test Config"
        mock_storage_adapter.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_save_config_returns_http_201_compatible(
        self, mock_db_session, mock_storage_adapter, valid_config_data
    ):
        """[P0] Given save_config 호출 성공 시
        Then 반환 값에 config_id, s3_path, name이 포함된다.
        """
        from modules.m2.schemas import TestConfigSaveResponse, TestConfigYAML

        config = TestConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.return_value = "configs/m2/some-id.yaml"

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.save_config(config)

        assert isinstance(result, TestConfigSaveResponse)
        assert hasattr(result, "config_id")
        assert hasattr(result, "s3_path")
        assert hasattr(result, "name")

    @pytest.mark.asyncio
    async def test_list_configs_returns_list(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given S3에 2개의 설정 파일이 저장되어 있을 때
        When list_configs() 호출하면
        Then TestConfigListItem 리스트가 반환된다.
        """
        import yaml

        from modules.m2.schemas import TestConfigListItem

        mock_storage_adapter.list_objects.return_value = [
            "configs/m2/config-001.yaml",
            "configs/m2/config-002.yaml",
        ]
        # download returns YAML content with name field
        yaml1 = yaml.dump({"name": "Config One"}, default_flow_style=False)
        yaml2 = yaml.dump({"name": "Config Two"}, default_flow_style=False)
        mock_storage_adapter.download.side_effect = [
            yaml1.encode("utf-8"),
            yaml2.encode("utf-8"),
        ]

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.list_configs()

        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(item, TestConfigListItem) for item in result)
        assert result[0].config_id == "config-001"

    @pytest.mark.asyncio
    async def test_load_config_from_s3(
        self, mock_db_session, mock_storage_adapter, valid_config_data, valid_yaml_string
    ):
        """[P0] Given S3에 유효한 설정 파일이 저장되어 있을 때
        When load_config("config-001") 호출하면
        Then TestConfigYAML 객체가 반환된다.
        """
        from modules.m2.schemas import TestConfigYAML

        mock_storage_adapter.download.return_value = valid_yaml_string.encode("utf-8")

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.load_config("config-001")

        assert isinstance(result, TestConfigYAML)
        assert result.name == "My Test Config"
        mock_storage_adapter.download.assert_called_once_with(
            "tips-arf2", "configs/m2/config-001.yaml"
        )

    @pytest.mark.asyncio
    async def test_load_config_not_found(
        self, mock_db_session, mock_storage_adapter
    ):
        """[P0] Given S3에 해당 config_id 파일이 없을 때
        When load_config("nonexistent") 호출하면
        Then EvaluationError(CONFIG_NOT_FOUND) 발생.
        """
        from core.exceptions import EvaluationError, StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="객체를 찾을 수 없습니다",
            error_code="STORAGE_NOT_FOUND",
            details={"key": "configs/m2/nonexistent.yaml"},
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_config("nonexistent")

        assert exc_info.value.error_code == "CONFIG_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_save_config_storage_error(
        self, mock_db_session, mock_storage_adapter, valid_config_data
    ):
        """[P0] Given S3 업로드가 실패할 때
        When save_config() 호출하면
        Then EvaluationError(CONFIG_SAVE_FAILED) 발생.
        """
        from core.exceptions import EvaluationError, StorageError
        from modules.m2.schemas import TestConfigYAML

        config = TestConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 업로드 실패",
            error_code="STORAGE_UPLOAD_FAILED",
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.save_config(config)

        assert exc_info.value.error_code == "CONFIG_SAVE_FAILED"
