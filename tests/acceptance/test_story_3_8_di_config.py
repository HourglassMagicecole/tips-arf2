"""Story 3.8 인수 테스트 — DI 배선 검증.

DI 배선 검증:
    - TestConfigYAML, ExecutionOptions, RedTeamConfigYAML 스키마 존재 + 필드 검증
    - TestConfigExportRequest/Response, TestConfigImportRequest/Response 스키마 존재
    - TestConfigSaveResponse, TestConfigListItem 스키마 존재
    - M2Service에 export_config, import_config, save_config, list_configs, load_config 메서드 존재
    - POST /configs/export, POST /configs/import, POST /configs/save 라우트 등록
    - GET /configs, GET /configs/{config_id} 라우트 등록
    - ADR-003 import 제한 준수 (cross-module import 금지)

AI-P2: 모든 Mock에 spec= 사용.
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
    """DI: Story 3.8에서 추가되는 스키마 존재 및 필드 검증."""

    def test_test_config_yaml_importable(self):
        """[P0] TestConfigYAML이 import 가능하다."""
        from modules.m2.schemas import TestConfigYAML

        assert inspect.isclass(TestConfigYAML)

    def test_test_config_yaml_fields(self):
        """[P0] TestConfigYAML에 agent_endpoint, metric_names, execution_options,
        redteam_config, name, description, version 필드가 있다.
        """
        from modules.m2.schemas import TestConfigYAML

        fields = TestConfigYAML.model_fields
        assert "agent_endpoint" in fields
        assert "metric_names" in fields
        assert "execution_options" in fields
        assert "redteam_config" in fields
        assert "name" in fields
        assert "description" in fields
        assert "version" in fields

    def test_execution_options_importable(self):
        """[P0] ExecutionOptions가 import 가능하다."""
        from modules.m2.schemas import ExecutionOptions

        assert inspect.isclass(ExecutionOptions)

    def test_execution_options_fields(self):
        """[P0] ExecutionOptions에 timeout_seconds, async_mode, retry_count 필드가 있다."""
        from modules.m2.schemas import ExecutionOptions

        fields = ExecutionOptions.model_fields
        assert "timeout_seconds" in fields
        assert "async_mode" in fields
        assert "retry_count" in fields

    def test_redteam_config_yaml_importable(self):
        """[P0] RedTeamConfigYAML이 import 가능하다."""
        from modules.m2.schemas import RedTeamConfigYAML

        assert inspect.isclass(RedTeamConfigYAML)

    def test_redteam_config_yaml_fields(self):
        """[P0] RedTeamConfigYAML에 categories, num_tests, timeout 필드가 있다."""
        from modules.m2.schemas import RedTeamConfigYAML

        fields = RedTeamConfigYAML.model_fields
        assert "categories" in fields
        assert "num_tests" in fields
        assert "timeout" in fields

    def test_export_request_importable(self):
        """[P0] TestConfigExportRequest가 import 가능하다."""
        from modules.m2.schemas import TestConfigExportRequest

        assert inspect.isclass(TestConfigExportRequest)

    def test_export_response_importable(self):
        """[P0] TestConfigExportResponse가 import 가능하다."""
        from modules.m2.schemas import TestConfigExportResponse

        assert inspect.isclass(TestConfigExportResponse)

    def test_import_request_importable(self):
        """[P0] TestConfigImportRequest가 import 가능하다."""
        from modules.m2.schemas import TestConfigImportRequest

        assert inspect.isclass(TestConfigImportRequest)

    def test_import_response_importable(self):
        """[P0] TestConfigImportResponse가 import 가능하다."""
        from modules.m2.schemas import TestConfigImportResponse

        assert inspect.isclass(TestConfigImportResponse)

    def test_save_response_importable(self):
        """[P0] TestConfigSaveResponse가 import 가능하다."""
        from modules.m2.schemas import TestConfigSaveResponse

        assert inspect.isclass(TestConfigSaveResponse)

    def test_save_response_fields(self):
        """[P0] TestConfigSaveResponse에 config_id, s3_path, name 필드가 있다."""
        from modules.m2.schemas import TestConfigSaveResponse

        fields = TestConfigSaveResponse.model_fields
        assert "config_id" in fields
        assert "s3_path" in fields
        assert "name" in fields

    def test_list_item_importable(self):
        """[P0] TestConfigListItem이 import 가능하다."""
        from modules.m2.schemas import TestConfigListItem

        assert inspect.isclass(TestConfigListItem)

    def test_list_item_fields(self):
        """[P0] TestConfigListItem에 config_id, name, last_modified 필드가 있다."""
        from modules.m2.schemas import TestConfigListItem

        fields = TestConfigListItem.model_fields
        assert "config_id" in fields
        assert "name" in fields
        assert "last_modified" in fields


# ==============================================================================
# M2Service 메서드 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIM2ServiceConfigMethods:
    """DI: M2Service에 config 관련 메서드 존재."""

    def test_export_config_exists(self):
        """[P0] M2Service에 export_config 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "export_config")
        assert callable(M2Service.export_config)

    def test_export_config_is_sync(self):
        """[P0] export_config는 동기 메서드이다 (I/O 없음)."""
        from modules.m2.service import M2Service

        assert not inspect.iscoroutinefunction(M2Service.export_config)

    def test_import_config_exists(self):
        """[P0] M2Service에 import_config 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "import_config")
        assert callable(M2Service.import_config)

    def test_import_config_is_async(self):
        """[P0] import_config는 비동기 메서드이다."""
        from modules.m2.service import M2Service

        assert inspect.iscoroutinefunction(M2Service.import_config)

    def test_save_config_exists(self):
        """[P0] M2Service에 save_config 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "save_config")
        assert callable(M2Service.save_config)

    def test_save_config_is_async(self):
        """[P0] save_config는 비동기 메서드이다."""
        from modules.m2.service import M2Service

        assert inspect.iscoroutinefunction(M2Service.save_config)

    def test_list_configs_exists(self):
        """[P0] M2Service에 list_configs 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "list_configs")
        assert callable(M2Service.list_configs)

    def test_list_configs_is_async(self):
        """[P0] list_configs는 비동기 메서드이다."""
        from modules.m2.service import M2Service

        assert inspect.iscoroutinefunction(M2Service.list_configs)

    def test_load_config_exists(self):
        """[P0] M2Service에 load_config 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "load_config")
        assert callable(M2Service.load_config)

    def test_load_config_is_async(self):
        """[P0] load_config는 비동기 메서드이다."""
        from modules.m2.service import M2Service

        assert inspect.iscoroutinefunction(M2Service.load_config)


# ==============================================================================
# API 라우트 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIRoutesConfig:
    """DI: config 관련 API 라우트 등록 검증."""

    def _get_route_paths(self):
        """m2 라우터의 모든 라우트 경로를 반환한다."""
        from app.api.v1.m2 import router

        paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                paths.append(route.path)
        return paths

    def _get_route_methods(self, path: str) -> set[str]:
        """특정 경로의 HTTP 메서드를 반환한다."""
        from app.api.v1.m2 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == path:
                return route.methods
        return set()

    def test_configs_export_route_exists(self):
        """[P0] POST /configs/export 라우트가 m2 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/configs/export" in paths

    def test_configs_export_is_post(self):
        """[P0] /configs/export는 POST 메서드이다."""
        methods = self._get_route_methods("/configs/export")
        assert "POST" in methods

    def test_configs_import_route_exists(self):
        """[P0] POST /configs/import 라우트가 m2 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/configs/import" in paths

    def test_configs_import_is_post(self):
        """[P0] /configs/import는 POST 메서드이다."""
        methods = self._get_route_methods("/configs/import")
        assert "POST" in methods

    def test_configs_save_route_exists(self):
        """[P0] POST /configs/save 라우트가 m2 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/configs/save" in paths

    def test_configs_save_is_post(self):
        """[P0] /configs/save는 POST 메서드이다."""
        methods = self._get_route_methods("/configs/save")
        assert "POST" in methods

    def test_configs_list_route_exists(self):
        """[P0] GET /configs 라우트가 m2 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/configs" in paths

    def test_configs_list_is_get(self):
        """[P0] /configs는 GET 메서드이다."""
        methods = self._get_route_methods("/configs")
        assert "GET" in methods

    def test_configs_get_by_id_route_exists(self):
        """[P0] GET /configs/{config_id} 라우트가 m2 라우터에 등록되어 있다."""
        paths = self._get_route_paths()
        assert "/configs/{config_id}" in paths

    def test_configs_get_by_id_is_get(self):
        """[P0] /configs/{config_id}는 GET 메서드이다."""
        methods = self._get_route_methods("/configs/{config_id}")
        assert "GET" in methods


# ==============================================================================
# ADR-003 import 제한 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIImportRestrictionsConfig:
    """DI: ADR-003 의존성 방향 — modules/m2에서 외부 라이브러리 직접 import 금지."""

    def test_no_autorag_import_in_m2_service(self):
        """[P0] modules/m2/service.py에서 autorag를 직접 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "service.py"
        content = source_file.read_text()
        assert "import autorag" not in content
        assert "from autorag" not in content

    def test_no_ragas_import_in_m2_service(self):
        """[P0] modules/m2/service.py에서 ragas를 직접 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "service.py"
        content = source_file.read_text()
        assert "import ragas" not in content
        assert "from ragas" not in content

    def test_no_boto3_import_in_m2_service(self):
        """[P0] modules/m2/service.py에서 boto3를 직접 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "service.py"
        content = source_file.read_text()
        assert "import boto3" not in content
        assert "from boto3" not in content

    def test_no_m1_import_in_m2_schemas(self):
        """[P0] modules/m2/schemas.py에서 modules/m1을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m1" not in content
        assert "import modules.m1" not in content

    def test_no_m3_import_in_m2_schemas(self):
        """[P0] modules/m2/schemas.py에서 modules/m3을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m3" not in content
        assert "import modules.m3" not in content
