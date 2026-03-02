"""Story 4.7 인수 테스트 -- DI 배선 검증.

DI 배선 검증:
    - OptimizationConfigYAML 스키마 존재 + 필드 검증
    - OptConfigExportRequest/Response, OptConfigImportRequest/Response 스키마 존재
    - OptConfigSaveResponse, OptConfigListItem 스키마 존재
    - M3Service에 export_config, import_config, save_config, list_configs, load_config 메서드 존재
    - POST /config/export, POST /config/import, POST /config/save 라우트 등록
    - GET /config, GET /config/{config_id} 라우트 등록
    - ADR-003 import 제한 준수 (cross-module import 금지)
    - get_m3_service DI 함수가 M3Service에 StorageAdapter 주입

AI-P2: Mock 미사용 (순수 import/구조 검증).
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# 스키마 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDISchemasConfig:
    """DI: Story 4.7에서 추가되는 스키마 존재 및 필드 검증."""

    def test_optimization_config_yaml_importable(self):
        """[P0] OptimizationConfigYAML이 import 가능하다."""
        from modules.m3.schemas import OptimizationConfigYAML

        assert inspect.isclass(OptimizationConfigYAML)

    def test_optimization_config_yaml_fields(self):
        """[P0] OptimizationConfigYAML에 nodes, metrics, project_dir, qa_data_path,
        corpus_data_path, speed_threshold, top_k, name, description, version 필드가 있다.
        """
        from modules.m3.schemas import OptimizationConfigYAML

        fields = OptimizationConfigYAML.model_fields
        assert "nodes" in fields
        assert "metrics" in fields
        assert "project_dir" in fields
        assert "qa_data_path" in fields
        assert "corpus_data_path" in fields
        assert "speed_threshold" in fields
        assert "top_k" in fields
        assert "name" in fields
        assert "description" in fields
        assert "version" in fields

    def test_opt_config_export_request_importable(self):
        """[P0] OptConfigExportRequest가 import 가능하다."""
        from modules.m3.schemas import OptConfigExportRequest

        assert inspect.isclass(OptConfigExportRequest)

    def test_opt_config_export_request_fields(self):
        """[P0] OptConfigExportRequest에 nodes, metrics, project_dir, qa_data_path,
        corpus_data_path, name 필드가 있다.
        """
        from modules.m3.schemas import OptConfigExportRequest

        fields = OptConfigExportRequest.model_fields
        assert "nodes" in fields
        assert "metrics" in fields
        assert "project_dir" in fields
        assert "qa_data_path" in fields
        assert "corpus_data_path" in fields
        assert "name" in fields

    def test_opt_config_export_response_importable(self):
        """[P0] OptConfigExportResponse가 import 가능하다."""
        from modules.m3.schemas import OptConfigExportResponse

        assert inspect.isclass(OptConfigExportResponse)

    def test_opt_config_export_response_fields(self):
        """[P0] OptConfigExportResponse에 yaml_content, name 필드가 있다."""
        from modules.m3.schemas import OptConfigExportResponse

        fields = OptConfigExportResponse.model_fields
        assert "yaml_content" in fields
        assert "name" in fields

    def test_opt_config_import_request_importable(self):
        """[P0] OptConfigImportRequest가 import 가능하다."""
        from modules.m3.schemas import OptConfigImportRequest

        assert inspect.isclass(OptConfigImportRequest)

    def test_opt_config_import_request_fields(self):
        """[P0] OptConfigImportRequest에 yaml_content 필드가 있다."""
        from modules.m3.schemas import OptConfigImportRequest

        fields = OptConfigImportRequest.model_fields
        assert "yaml_content" in fields

    def test_opt_config_import_response_importable(self):
        """[P0] OptConfigImportResponse가 import 가능하다."""
        from modules.m3.schemas import OptConfigImportResponse

        assert inspect.isclass(OptConfigImportResponse)

    def test_opt_config_import_response_fields(self):
        """[P0] OptConfigImportResponse에 config, validation_warnings 필드가 있다."""
        from modules.m3.schemas import OptConfigImportResponse

        fields = OptConfigImportResponse.model_fields
        assert "config" in fields
        assert "validation_warnings" in fields

    def test_opt_config_save_response_importable(self):
        """[P0] OptConfigSaveResponse가 import 가능하다."""
        from modules.m3.schemas import OptConfigSaveResponse

        assert inspect.isclass(OptConfigSaveResponse)

    def test_opt_config_save_response_fields(self):
        """[P0] OptConfigSaveResponse에 config_id, s3_path, name 필드가 있다."""
        from modules.m3.schemas import OptConfigSaveResponse

        fields = OptConfigSaveResponse.model_fields
        assert "config_id" in fields
        assert "s3_path" in fields
        assert "name" in fields

    def test_opt_config_list_item_importable(self):
        """[P0] OptConfigListItem이 import 가능하다."""
        from modules.m3.schemas import OptConfigListItem

        assert inspect.isclass(OptConfigListItem)

    def test_opt_config_list_item_fields(self):
        """[P0] OptConfigListItem에 config_id, name, last_modified 필드가 있다."""
        from modules.m3.schemas import OptConfigListItem

        fields = OptConfigListItem.model_fields
        assert "config_id" in fields
        assert "name" in fields
        assert "last_modified" in fields


# ==============================================================================
# M3Service 메서드 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIM3ServiceConfigMethods:
    """DI: M3Service에 config 관련 메서드 존재."""

    def test_export_config_exists(self):
        """[P0] M3Service에 export_config 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "export_config")
        assert callable(M3Service.export_config)

    def test_export_config_is_sync(self):
        """[P0] export_config는 동기 메서드이다 (I/O 없음)."""
        from modules.m3.service import M3Service

        assert not inspect.iscoroutinefunction(M3Service.export_config)

    def test_import_config_exists(self):
        """[P0] M3Service에 import_config 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "import_config")
        assert callable(M3Service.import_config)

    def test_import_config_is_async(self):
        """[P0] import_config는 비동기 메서드이다."""
        from modules.m3.service import M3Service

        assert inspect.iscoroutinefunction(M3Service.import_config)

    def test_save_config_exists(self):
        """[P0] M3Service에 save_config 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "save_config")
        assert callable(M3Service.save_config)

    def test_save_config_is_async(self):
        """[P0] save_config는 비동기 메서드이다."""
        from modules.m3.service import M3Service

        assert inspect.iscoroutinefunction(M3Service.save_config)

    def test_list_configs_exists(self):
        """[P0] M3Service에 list_configs 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "list_configs")
        assert callable(M3Service.list_configs)

    def test_list_configs_is_async(self):
        """[P0] list_configs는 비동기 메서드이다."""
        from modules.m3.service import M3Service

        assert inspect.iscoroutinefunction(M3Service.list_configs)

    def test_load_config_exists(self):
        """[P0] M3Service에 load_config 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "load_config")
        assert callable(M3Service.load_config)

    def test_load_config_is_async(self):
        """[P0] load_config는 비동기 메서드이다."""
        from modules.m3.service import M3Service

        assert inspect.iscoroutinefunction(M3Service.load_config)


# ==============================================================================
# API 라우트 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIRoutesConfig:
    """DI: config 관련 API 라우트 등록 검증."""

    def _get_route_paths(self):
        """m3 라우터의 모든 라우트 경로를 반환한다."""
        from app.api.v1.m3 import router

        paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                paths.append(route.path)
        return paths

    def _get_route_methods(self, path: str) -> set[str]:
        """특정 경로의 HTTP 메서드를 반환한다."""
        from app.api.v1.m3 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == path:
                return route.methods
        return set()

    def test_config_export_route_exists(self):
        """[P0] POST /config/export 라우트가 m3 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/config/export" in paths

    def test_config_export_is_post(self):
        """[P0] /config/export는 POST 메서드이다."""
        methods = self._get_route_methods("/config/export")
        assert "POST" in methods

    def test_config_import_route_exists(self):
        """[P0] POST /config/import 라우트가 m3 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/config/import" in paths

    def test_config_import_is_post(self):
        """[P0] /config/import는 POST 메서드이다."""
        methods = self._get_route_methods("/config/import")
        assert "POST" in methods

    def test_config_save_route_exists(self):
        """[P0] POST /config/save 라우트가 m3 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/config/save" in paths

    def test_config_save_is_post(self):
        """[P0] /config/save는 POST 메서드이다."""
        methods = self._get_route_methods("/config/save")
        assert "POST" in methods

    def test_config_list_route_exists(self):
        """[P0] GET /config 라우트가 m3 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/config" in paths

    def test_config_list_is_get(self):
        """[P0] /config는 GET 메서드이다."""
        methods = self._get_route_methods("/config")
        assert "GET" in methods

    def test_config_get_by_id_route_exists(self):
        """[P0] GET /config/{config_id} 라우트가 m3 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/config/{config_id}" in paths

    def test_config_get_by_id_is_get(self):
        """[P0] /config/{config_id}는 GET 메서드이다."""
        methods = self._get_route_methods("/config/{config_id}")
        assert "GET" in methods


# ==============================================================================
# DI 배선 검증: get_m3_service DI 함수
# ==============================================================================


@pytest.mark.acceptance
class TestDIM3ServiceDIFunction:
    """DI: get_m3_service가 M3Service에 StorageAdapter를 올바르게 주입."""

    def test_get_m3_service_function_exists(self):
        """[P0] app.dependencies에 get_m3_service 함수가 존재한다."""
        from app.dependencies import get_m3_service

        assert callable(get_m3_service)

    def test_m3_service_has_storage_adapter(self):
        """[P0] M3Service 생성자에 storage_adapter 파라미터가 있다."""
        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.__init__)
        params = list(sig.parameters.keys())
        assert "storage_adapter" in params


# ==============================================================================
# ADR-003 import 제한 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIImportRestrictionsConfig:
    """DI: ADR-003 의존성 방향 -- modules/m3에서 외부 라이브러리/크로스 모듈 import 금지."""

    def test_no_boto3_import_in_m3_service(self):
        """[P0] modules/m3/service.py에서 boto3를 직접 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert "import boto3" not in content
        assert "from boto3" not in content

    def test_no_m1_import_in_m3_schemas(self):
        """[P0] modules/m3/schemas.py에서 modules/m1을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m1" not in content
        assert "import modules.m1" not in content

    def test_no_m2_import_in_m3_schemas(self):
        """[P0] modules/m3/schemas.py에서 modules/m2을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m2" not in content
        assert "import modules.m2" not in content

    def test_no_m1_import_in_m3_service(self):
        """[P0] modules/m3/service.py에서 modules/m1를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert "from modules.m1" not in content
        assert "import modules.m1" not in content

    def test_no_m2_import_in_m3_service(self):
        """[P0] modules/m3/service.py에서 modules/m2를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert "from modules.m2" not in content
        assert "import modules.m2" not in content

    def test_no_direct_autorag_import_in_m3_service(self):
        """[P0] modules/m3/service.py에서 autorag를 직접 import하지 않는다
        (core/adapters/ 경유 필수).
        """
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert "import autorag" not in content
        assert "from autorag" not in content


# ==============================================================================
# DI 배선 검증: M3ApiClient 확장
# ==============================================================================


@pytest.mark.acceptance
class TestDIM3ApiClientConfig:
    """DI: M3ApiClient에 config 관련 메서드 존재."""

    def test_m3_api_client_has_export_config(self):
        """[P0] M3ApiClient에 export_config 메서드가 존재한다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "export_config")
        assert callable(M3ApiClient.export_config)

    def test_m3_api_client_has_import_config(self):
        """[P0] M3ApiClient에 import_config 메서드가 존재한다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "import_config")
        assert callable(M3ApiClient.import_config)

    def test_m3_api_client_has_save_config(self):
        """[P0] M3ApiClient에 save_config 메서드가 존재한다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "save_config")
        assert callable(M3ApiClient.save_config)

    def test_m3_api_client_has_list_configs(self):
        """[P0] M3ApiClient에 list_configs 메서드가 존재한다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "list_configs")
        assert callable(M3ApiClient.list_configs)

    def test_m3_api_client_has_load_config(self):
        """[P0] M3ApiClient에 load_config 메서드가 존재한다."""
        from frontend.api_client import M3ApiClient

        assert hasattr(M3ApiClient, "load_config")
        assert callable(M3ApiClient.load_config)
