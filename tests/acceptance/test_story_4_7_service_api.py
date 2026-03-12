"""Story 4.7 인수 테스트 -- AC-2~5: 서비스 + API 엔드포인트 통합.

AC-2: M3Service.export_config() -- YAML 내보내기.
AC-3: M3Service.import_config() -- YAML 파싱, 노드/모듈 경고, PipelineConfigRequest 재구성.
AC-4: 에러 처리 -- 잘못된 YAML, 필수 필드 누락, 잘못된 메트릭, CONFIG_NOT_FOUND.
AC-5: S3 저장/목록/로딩 -- save_config, list_configs, load_config.

서비스 테스트: StorageAdapter만 Mock (외부 서비스), M3Service는 실제 사용.
API 테스트: M3Service를 patch하여 엔드포인트 라우팅 검증.

AI-P2: 모든 Mock에 spec= 또는 autospec=True 사용.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.adapters.storage_adapter import StorageAdapter
from modules.m3.schemas import (
    OptConfigExportResponse,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
)
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=StorageAdapter for AI-P2)."""
    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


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
        "metrics": ["faithfulness", "context_precision"],
        "project_dir": "/data/projects/my_project",
        "qa_data_path": "/data/qa/qa.parquet",
        "corpus_data_path": "/data/corpus/corpus.parquet",
        "speed_threshold": 0.5,
        "top_k": 10,
        "name": "My Optimization Config",
        "description": "Test configuration",
        "version": "1.0",
    }


@pytest.fixture
def valid_yaml_string(valid_config_data):
    """유효한 YAML 문자열."""
    import yaml

    return yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)


def _m3_svc(storage):
    """M3Service 생성 헬퍼.

    M3Service는 autorag_adapter, storage_adapter, analyzer를 필요로 한다.
    autorag_adapter와 analyzer는 config 메서드에서 사용하지 않지만,
    생성자에서 필수이므로 Mock으로 전달한다.
    """
    from unittest.mock import MagicMock

    from core.adapters.autorag_adapter import AutoRAGAdapter
    from modules.m3.analyzer import M3Analyzer
    from modules.m3.service import M3Service

    mock_autorag = MagicMock(spec=AutoRAGAdapter)
    mock_analyzer = MagicMock(spec=M3Analyzer)

    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=storage,
        analyzer=mock_analyzer,
    )


# ==============================================================================
# AC-2: 파이프라인 설정 YAML 내보내기 (Export)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2Export:
    """AC-2: M3Service.export_config() -- YAML 내보내기."""

    def test_export_config_returns_yaml_string(self, mock_storage_adapter, valid_node_selection):
        """[P0] Given 유효한 export 요청
        When export_config() 호출하면
        Then OptConfigExportResponse.yaml_content에 YAML 문자열이 반환된다.
        """
        from modules.m3.schemas import (
            OptConfigExportRequest,
            OptConfigExportResponse,
        )

        request = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["faithfulness", "context_precision"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Export Test",
        )

        svc = _m3_svc(mock_storage_adapter)
        result = svc.export_config(request)

        assert isinstance(result, OptConfigExportResponse)
        assert isinstance(result.yaml_content, str)
        assert "metrics" in result.yaml_content
        assert "nodes" in result.yaml_content
        assert result.name == "Export Test"

    def test_export_config_yaml_contains_all_fields(self, mock_storage_adapter, valid_node_selection):
        """[P0] Given export 요청에 모든 필드가 포함될 때
        When export_config() 호출하면
        Then YAML 내용에 nodes, metrics, project_dir 등이 포함된다.
        """
        from modules.m3.schemas import OptConfigExportRequest

        request = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["faithfulness"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Full Export",
            speed_threshold=0.5,
            top_k=10,
        )

        svc = _m3_svc(mock_storage_adapter)
        result = svc.export_config(request)

        assert "project_dir" in result.yaml_content
        assert "qa_data_path" in result.yaml_content
        assert "corpus_data_path" in result.yaml_content

    def test_export_config_is_sync_method(self, mock_storage_adapter):
        """[P0] Given export_config가 동기 메서드인지 확인
        Then async가 아닌 일반 함수이다 (I/O 없이 메모리 내 변환만).
        """
        import inspect

        from modules.m3.service import M3Service

        assert not inspect.iscoroutinefunction(M3Service.export_config)


# ==============================================================================
# AC-3: YAML 파일 불러오기 (Import)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Import:
    """AC-3: M3Service.import_config() -- YAML 파싱, 유효성 검증."""

    @pytest.mark.asyncio
    async def test_import_config_valid_yaml(self, mock_storage_adapter, valid_yaml_string):
        """[P0] Given 유효한 YAML 문자열
        When import_config() 호출하면
        Then OptConfigImportResponse가 반환되고 config 필드에 파싱된 설정이 있다.
        """
        from modules.m3.schemas import (
            OptConfigImportRequest,
            OptConfigImportResponse,
        )

        request = OptConfigImportRequest(yaml_content=valid_yaml_string)
        svc = _m3_svc(mock_storage_adapter)
        result = await svc.import_config(request)

        assert isinstance(result, OptConfigImportResponse)
        assert result.config.name == "My Optimization Config"
        assert len(result.config.metrics) == 2

    @pytest.mark.asyncio
    async def test_import_config_unknown_node_generates_warning(self, mock_storage_adapter):
        """[P0] Given YAML에 알 수 없는 노드 타입이 포함될 때
        When import_config() 호출하면
        Then validation_warnings에 경고 메시지가 추가되고 불러오기 자체는 성공한다.
        """
        import yaml

        from modules.m3.schemas import OptConfigImportRequest

        data = {
            "nodes": [
                {
                    "node_type": "unknown_node_type",
                    "modules": [{"module_type": "some_module", "parameters": {}}],
                }
            ],
            "metrics": ["faithfulness"],
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
            "name": "Unknown Node Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False, allow_unicode=True)
        request = OptConfigImportRequest(yaml_content=yaml_str)

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.import_config(request)

        assert len(result.validation_warnings) > 0
        assert any("unknown_node_type" in w for w in result.validation_warnings)

    @pytest.mark.asyncio
    async def test_import_config_unknown_module_generates_warning(self, mock_storage_adapter):
        """[P0] Given YAML에 알 수 없는 모듈 타입이 포함될 때
        When import_config() 호출하면
        Then validation_warnings에 경고 메시지가 추가되고 불러오기 자체는 성공한다.
        """
        import yaml

        from modules.m3.schemas import OptConfigImportRequest

        data = {
            "nodes": [
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "nonexistent_module", "parameters": {}}],
                }
            ],
            "metrics": ["faithfulness"],
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
            "name": "Unknown Module Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False, allow_unicode=True)
        request = OptConfigImportRequest(yaml_content=yaml_str)

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.import_config(request)

        assert len(result.validation_warnings) > 0
        assert any("nonexistent_module" in w for w in result.validation_warnings)

    @pytest.mark.asyncio
    async def test_import_export_roundtrip(self, mock_storage_adapter, valid_node_selection):
        """[P0] Given export -> import 라운드트립
        Then 모든 필드가 일치한다.
        """
        from modules.m3.schemas import (
            OptConfigExportRequest,
            OptConfigImportRequest,
        )

        # 1. Export
        export_req = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["faithfulness", "context_precision"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Roundtrip Config",
            speed_threshold=0.5,
            top_k=10,
        )

        svc = _m3_svc(mock_storage_adapter)
        export_result = svc.export_config(export_req)

        # 2. Import (exported YAML)
        import_req = OptConfigImportRequest(yaml_content=export_result.yaml_content)
        import_result = await svc.import_config(import_req)

        # 3. 비교
        assert import_result.config.name == "Roundtrip Config"
        assert import_result.config.metrics == ["faithfulness", "context_precision"]
        assert import_result.config.project_dir == "/data/project"
        assert import_result.config.qa_data_path == "/data/qa.parquet"
        assert import_result.config.corpus_data_path == "/data/corpus.parquet"
        assert import_result.config.speed_threshold == 0.5
        assert import_result.config.top_k == 10

    @pytest.mark.asyncio
    async def test_import_roundtrip_reconstructs_pipeline_config_request(
        self, mock_storage_adapter, valid_node_selection
    ):
        """[P0] Given export -> import 라운드트립 후
        Then import된 OptimizationConfigYAML에서 PipelineConfigRequest를 재구성할 수 있다.
        """
        from modules.m3.schemas import (
            OptConfigExportRequest,
            OptConfigImportRequest,
            PipelineConfigRequest,
        )

        export_req = OptConfigExportRequest(
            nodes=[valid_node_selection],
            metrics=["faithfulness"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Pipeline Reconstruct Test",
            speed_threshold=0.3,
            top_k=5,
        )

        svc = _m3_svc(mock_storage_adapter)
        export_result = svc.export_config(export_req)

        import_req = OptConfigImportRequest(yaml_content=export_result.yaml_content)
        import_result = await svc.import_config(import_req)

        # OptimizationConfigYAML -> PipelineConfigRequest 재구성
        config = import_result.config
        pipeline_req = PipelineConfigRequest(
            nodes=[n.model_dump() for n in config.nodes],
            metrics=config.metrics,
            project_dir=config.project_dir,
            qa_data_path=config.qa_data_path,
            corpus_data_path=config.corpus_data_path,
            speed_threshold=config.speed_threshold,
            top_k=config.top_k,
        )

        assert len(pipeline_req.nodes) == 1
        assert pipeline_req.metrics == ["faithfulness"]
        assert pipeline_req.project_dir == "/data/project"
        assert pipeline_req.speed_threshold == 0.3
        assert pipeline_req.top_k == 5


# ==============================================================================
# AC-4: 잘못된 YAML 파일 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ErrorHandling:
    """AC-4: 잘못된 YAML, 필수 필드 누락, 잘못된 메트릭 이름 에러 처리."""

    @pytest.mark.asyncio
    async def test_invalid_yaml_parse_failed(self, mock_storage_adapter):
        """[P0] Given 유효하지 않은 YAML 문자열
        When import_config() 호출하면
        Then OptimizationError(YAML_PARSE_FAILED) 발생.
        """
        from core.exceptions import OptimizationError
        from modules.m3.schemas import OptConfigImportRequest

        request = OptConfigImportRequest(yaml_content=": invalid: yaml: {{{{")
        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "YAML_PARSE_FAILED"

    @pytest.mark.asyncio
    async def test_missing_required_fields_validation_failed(self, mock_storage_adapter):
        """[P0] Given YAML 파싱은 성공하지만 필수 필드(nodes)가 누락될 때
        When import_config() 호출하면
        Then OptimizationError(YAML_VALIDATION_FAILED) 발생.
        """
        import yaml

        from core.exceptions import OptimizationError
        from modules.m3.schemas import OptConfigImportRequest

        incomplete_data = {
            "metrics": ["faithfulness"],
            "name": "Incomplete",
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
        }
        yaml_str = yaml.dump(incomplete_data, default_flow_style=False)
        request = OptConfigImportRequest(yaml_content=yaml_str)

        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "YAML_VALIDATION_FAILED"
        assert exc_info.value.details is not None

    @pytest.mark.asyncio
    async def test_invalid_metric_names_error(self, mock_storage_adapter):
        """[P0] Given metrics에 MetricRegistry에 존재하지 않는 지표 이름이 포함될 때
        When import_config() 호출하면
        Then OptimizationError(INVALID_METRIC_NAMES) 발생.
        """
        import yaml

        from core.exceptions import OptimizationError
        from modules.m3.schemas import OptConfigImportRequest

        data = {
            "nodes": [
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {}}],
                }
            ],
            "metrics": ["nonexistent_metric", "another_bad_metric"],
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
            "name": "Bad Metrics Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        request = OptConfigImportRequest(yaml_content=yaml_str)

        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"
        assert "nonexistent_metric" in str(exc_info.value.details)

    @pytest.mark.asyncio
    async def test_partially_invalid_metric_names(self, mock_storage_adapter):
        """[P0] Given metrics에 유효한 것과 무효한 것이 섞여 있을 때
        When import_config() 호출하면
        Then OptimizationError(INVALID_METRIC_NAMES) 발생하고 무효한 것만 details에 포함.
        """
        import yaml

        from core.exceptions import OptimizationError
        from modules.m3.schemas import OptConfigImportRequest

        data = {
            "nodes": [
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {}}],
                }
            ],
            "metrics": ["faithfulness", "totally_fake_metric"],
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
            "name": "Mixed Metrics Config",
        }
        yaml_str = yaml.dump(data, default_flow_style=False)
        request = OptConfigImportRequest(yaml_content=yaml_str)

        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.import_config(request)

        assert exc_info.value.error_code == "INVALID_METRIC_NAMES"
        assert "totally_fake_metric" in str(exc_info.value.details)


# ==============================================================================
# AC-5: S3 저장/목록/로딩
# ==============================================================================


@pytest.mark.acceptance
class TestAC5S3ConfigManagement:
    """AC-5: save_config, list_configs, load_config S3 연동."""

    @pytest.mark.asyncio
    async def test_save_config_uploads_to_s3(self, mock_storage_adapter, valid_config_data):
        """[P0] Given 유효한 OptimizationConfigYAML
        When save_config() 호출하면
        Then S3에 업로드되고 config_id, s3_path, name이 반환된다.
        """
        from modules.m3.schemas import OptConfigSaveResponse, OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.return_value = "configs/m3/some-id.yaml"

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.save_config(config)

        assert isinstance(result, OptConfigSaveResponse)
        assert result.config_id is not None
        assert "configs/m3/" in result.s3_path
        assert result.name == "My Optimization Config"
        mock_storage_adapter.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_save_config_s3_path_format(self, mock_storage_adapter, valid_config_data):
        """[P0] Given save_config 호출 성공 시
        Then s3_path가 'configs/m3/{uuid}.yaml' 형식이다.
        """
        import re

        from modules.m3.schemas import OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.return_value = "configs/m3/some-id.yaml"

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.save_config(config)

        pattern = r"^configs/m3/[0-9a-f\-]+\.yaml$"
        assert re.match(pattern, result.s3_path)

    @pytest.mark.asyncio
    async def test_list_configs_returns_list(self, mock_storage_adapter):
        """[P0] Given S3에 2개의 설정 파일이 저장되어 있을 때
        When list_configs() 호출하면
        Then OptConfigListItem 리스트가 반환된다.
        """
        import yaml

        from modules.m3.schemas import OptConfigListItem

        mock_storage_adapter.list_objects.return_value = [
            "configs/m3/config-001.yaml",
            "configs/m3/config-002.yaml",
        ]
        yaml1 = yaml.dump({"name": "Config One"}, default_flow_style=False)
        yaml2 = yaml.dump({"name": "Config Two"}, default_flow_style=False)
        mock_storage_adapter.download.side_effect = [
            yaml1.encode("utf-8"),
            yaml2.encode("utf-8"),
        ]

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.list_configs()

        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(item, OptConfigListItem) for item in result)
        assert result[0].config_id == "config-001"

    @pytest.mark.asyncio
    async def test_list_configs_empty(self, mock_storage_adapter):
        """[P0] Given S3에 설정 파일이 없을 때
        When list_configs() 호출하면
        Then 빈 리스트가 반환된다.
        """
        mock_storage_adapter.list_objects.return_value = []

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.list_configs()

        assert isinstance(result, list)
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_load_config_from_s3(self, mock_storage_adapter, valid_config_data, valid_yaml_string):
        """[P0] Given S3에 유효한 설정 파일이 저장되어 있을 때
        When load_config("config-001") 호출하면
        Then OptimizationConfigYAML 객체가 반환된다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        mock_storage_adapter.download.return_value = valid_yaml_string.encode("utf-8")

        svc = _m3_svc(mock_storage_adapter)
        result = await svc.load_config("config-001")

        assert isinstance(result, OptimizationConfigYAML)
        assert result.name == "My Optimization Config"
        mock_storage_adapter.download.assert_called_once_with("tips-arf2", "configs/m3/config-001.yaml")

    @pytest.mark.asyncio
    async def test_load_config_not_found(self, mock_storage_adapter):
        """[P0] Given S3에 해당 config_id 파일이 없을 때
        When load_config("nonexistent") 호출하면
        Then OptimizationError(CONFIG_NOT_FOUND) 발생.
        """
        from core.exceptions import OptimizationError, StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="객체를 찾을 수 없습니다",
            error_code="STORAGE_NOT_FOUND",
            details={"key": "configs/m3/nonexistent.yaml"},
        )

        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.load_config("nonexistent")

        assert exc_info.value.error_code == "CONFIG_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_save_config_storage_error(self, mock_storage_adapter, valid_config_data):
        """[P0] Given S3 업로드가 실패할 때
        When save_config() 호출하면
        Then OptimizationError(CONFIG_SAVE_FAILED) 발생.
        """
        from core.exceptions import OptimizationError, StorageError
        from modules.m3.schemas import OptimizationConfigYAML

        config = OptimizationConfigYAML.model_validate(valid_config_data)
        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 업로드 실패",
            error_code="STORAGE_UPLOAD_FAILED",
        )

        svc = _m3_svc(mock_storage_adapter)

        with pytest.raises(OptimizationError) as exc_info:
            await svc.save_config(config)

        assert exc_info.value.error_code == "CONFIG_SAVE_FAILED"


# ==============================================================================
# AC-2: POST /api/v1/m3/config/export API
# ==============================================================================


@pytest.mark.acceptance
class TestAPIExportConfig:
    """AC-2: POST /config/export API 엔드포인트."""

    @pytest.mark.asyncio
    async def test_export_returns_200_with_yaml(self, valid_node_selection):
        """[P0] Given 유효한 export 요청
        When POST /config/export 호출하면
        Then HTTP 200 + APIResponse[OptConfigExportResponse] 반환.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = MagicMock(spec=M3Service)
            mock_svc.export_config.return_value = OptConfigExportResponse(
                yaml_content="nodes:\n  - node_type: query_expansion\n",
                name="API Export Test",
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/export",
                    json={
                        "nodes": [valid_node_selection],
                        "metrics": ["faithfulness"],
                        "project_dir": "/data/project",
                        "qa_data_path": "/data/qa.parquet",
                        "corpus_data_path": "/data/corpus.parquet",
                        "name": "API Export Test",
                    },
                )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "yaml_content" in body["data"]

    @pytest.mark.asyncio
    async def test_export_response_is_api_response_format(self, valid_node_selection):
        """[P0] Given export 요청 응답
        Then APIResponse 표준 형식(status, data, metadata)이다.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = MagicMock(spec=M3Service)
            mock_svc.export_config.return_value = OptConfigExportResponse(
                yaml_content="test: yaml",
                name="Format Test",
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/export",
                    json={
                        "nodes": [valid_node_selection],
                        "metrics": ["faithfulness"],
                        "project_dir": "/data/project",
                        "qa_data_path": "/data/qa.parquet",
                        "corpus_data_path": "/data/corpus.parquet",
                        "name": "Format Test",
                    },
                )

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body


# ==============================================================================
# AC-3: POST /api/v1/m3/config/import API
# ==============================================================================


@pytest.mark.acceptance
class TestAPIImportConfig:
    """AC-3: POST /config/import API 엔드포인트."""

    @pytest.mark.asyncio
    async def test_import_returns_200_with_config(self, valid_yaml_string):
        """[P0] Given 유효한 YAML 문자열
        When POST /config/import 호출하면
        Then HTTP 200 + APIResponse[OptConfigImportResponse] 반환.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_config = OptimizationConfigYAML(
            nodes=[
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
                }
            ],
            metrics=["faithfulness"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="API Import Test",
        )

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.return_value = OptConfigImportResponse(
                config=mock_config,
                validation_warnings=[],
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": valid_yaml_string},
                )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"


# ==============================================================================
# AC-4: API 에러 응답
# ==============================================================================


@pytest.mark.acceptance
class TestAPIImportErrors:
    """AC-4: import/load API 에러 응답."""

    @pytest.mark.asyncio
    async def test_invalid_yaml_returns_400(self):
        """[P0] Given 유효하지 않은 YAML
        When POST /config/import 호출하면
        Then HTTP 400 + YAML_PARSE_FAILED.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.side_effect = OptimizationError(
                message="YAML 파싱 실패",
                error_code="YAML_PARSE_FAILED",
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": ": invalid yaml {{{{"},
                )

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"

    @pytest.mark.asyncio
    async def test_missing_fields_returns_400(self):
        """[P0] Given 필수 필드가 누락된 YAML
        When POST /config/import 호출하면
        Then HTTP 400 + YAML_VALIDATION_FAILED.
        """
        import yaml
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError

        incomplete_yaml = yaml.dump({"metrics": ["faithfulness"]})

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.side_effect = OptimizationError(
                message="스키마 유효성 검증 실패",
                error_code="YAML_VALIDATION_FAILED",
                details={"missing_fields": ["nodes", "name"]},
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": incomplete_yaml},
                )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_invalid_metric_names_returns_400(self):
        """[P0] Given 잘못된 메트릭 이름이 포함된 YAML
        When POST /config/import 호출하면
        Then HTTP 400 + INVALID_METRIC_NAMES.
        """
        import yaml
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError

        bad_yaml = yaml.dump(
            {
                "nodes": [
                    {
                        "node_type": "query_expansion",
                        "modules": [{"module_type": "query_decompose", "parameters": {}}],
                    }
                ],
                "metrics": ["bad_metric"],
                "project_dir": "/data/project",
                "qa_data_path": "/data/qa.parquet",
                "corpus_data_path": "/data/corpus.parquet",
                "name": "Bad",
            }
        )

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.side_effect = OptimizationError(
                message="잘못된 메트릭 이름",
                error_code="INVALID_METRIC_NAMES",
                details={"invalid_metrics": ["bad_metric"]},
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": bad_yaml},
                )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_config_not_found_returns_404(self):
        """[P0] Given 존재하지 않는 config_id
        When GET /config/{config_id} 호출하면
        Then HTTP 404 + CONFIG_NOT_FOUND.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app
        from core.exceptions import OptimizationError

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.load_config.side_effect = OptimizationError(
                message="설정 파일을 찾을 수 없습니다",
                error_code="CONFIG_NOT_FOUND",
                details={"config_id": "nonexistent"},
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config/nonexistent")

        assert response.status_code == 404
        body = response.json()
        assert body["status"] == "error"


# ==============================================================================
# AC-5: POST /api/v1/m3/config/save (HTTP 201)
# ==============================================================================


@pytest.mark.acceptance
class TestAPISaveConfig:
    """AC-5: POST /config/save S3 저장."""

    @pytest.mark.asyncio
    async def test_save_returns_201(self, valid_node_selection):
        """[P0] Given 유효한 OptimizationConfigYAML
        When POST /config/save 호출하면
        Then HTTP 201 + APIResponse[OptConfigSaveResponse] 반환.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        config_id = uuid4()
        config_body = {
            "nodes": [valid_node_selection],
            "metrics": ["faithfulness"],
            "project_dir": "/data/project",
            "qa_data_path": "/data/qa.parquet",
            "corpus_data_path": "/data/corpus.parquet",
            "name": "Save Test Config",
        }

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.save_config.return_value = OptConfigSaveResponse(
                config_id=config_id,
                s3_path=f"configs/m3/{config_id}.yaml",
                name="Save Test Config",
            )
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/save",
                    json=config_body,
                )

        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "success"
        assert "config_id" in body["data"]


# ==============================================================================
# AC-5: GET /api/v1/m3/config (목록)
# ==============================================================================


@pytest.mark.acceptance
class TestAPIListConfigs:
    """AC-5: GET /config 목록 조회."""

    @pytest.mark.asyncio
    async def test_list_returns_200_with_items(self):
        """[P0] Given S3에 설정 파일이 2개 존재할 때
        When GET /config 호출하면
        Then HTTP 200 + 목록 반환.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_items = [
            OptConfigListItem(config_id="config-001", name="Config One", last_modified=None),
            OptConfigListItem(config_id="config-002", name="Config Two", last_modified=None),
        ]

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.list_configs.return_value = mock_items
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"


# ==============================================================================
# AC-5: GET /api/v1/m3/config/{config_id}
# ==============================================================================


@pytest.mark.acceptance
class TestAPIGetConfig:
    """AC-5: GET /config/{config_id} 단일 로딩."""

    @pytest.mark.asyncio
    async def test_get_config_returns_200(self):
        """[P0] Given 유효한 config_id
        When GET /config/{config_id} 호출하면
        Then HTTP 200 + 파싱된 설정 반환.
        """
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        mock_config = OptimizationConfigYAML(
            nodes=[
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
                }
            ],
            metrics=["faithfulness"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Loaded Config",
        )

        with patch("app.api.v1.m3.get_m3_service") as mock_get_svc:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.load_config.return_value = mock_config
            mock_get_svc.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config/config-001")

        assert response.status_code == 200
