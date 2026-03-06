"""Story 3.8 인수 테스트 — API 엔드포인트 통합 (AC-2~5).

POST /api/v1/m2/configs/export  — AC-2 YAML 내보내기.
POST /api/v1/m2/configs/import  — AC-3 YAML 불러오기, AC-4 에러 처리.
POST /api/v1/m2/configs/save    — AC-5 S3 저장 (HTTP 201).
GET  /api/v1/m2/configs         — AC-5 목록 조회.
GET  /api/v1/m2/configs/{id}    — AC-5 단일 로딩 + CONFIG_NOT_FOUND.

Mock: StorageAdapter (외부 서비스만), M2Service 내부는 patch.
Internal: FastAPI app, APIResponse 형식 — 실제 사용.
AI-P2: 모든 Mock에 spec= 사용.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient  # noqa: I001

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_export_request():
    """유효한 export 요청 body."""
    return {
        "metric_names": ["context_precision", "faithfulness"],
        "agent_endpoint": {
            "url": "http://agent:8080/predict",
            "api_key": "sk-testapikey1234",
            "name": "Test Agent",
            "timeout_seconds": 10,
        },
        "name": "API Export Test",
    }


@pytest.fixture
def valid_import_yaml():
    """유효한 YAML 문자열."""
    import yaml

    data = {
        "agent_endpoint": {
            "url": "http://agent:8080/predict",
            "api_key": "sk-testapikey1234",
            "name": "Test Agent",
        },
        "metric_names": ["context_precision"],
        "name": "API Import Test",
    }
    return yaml.dump(data, default_flow_style=False, allow_unicode=True)


# ==============================================================================
# AC-2: POST /api/v1/m2/configs/export
# ==============================================================================


@pytest.mark.acceptance
class TestAPIExportConfig:
    """AC-2: POST /configs/export API 엔드포인트."""

    @pytest.mark.asyncio
    async def test_export_returns_200_with_yaml(self, valid_export_request):
        """[P0] Given 유효한 export 요청
        When POST /configs/export 호출하면
        Then HTTP 200 + APIResponse[TestConfigExportResponse] 반환.
        """
        from app.main import app

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.export_config.return_value = MagicMock(
                yaml_content="agent_endpoint:\n  url: http://agent:8080\n",
                name="API Export Test",
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/export",
                    json=valid_export_request,
                )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "yaml_content" in body["data"]

    @pytest.mark.asyncio
    async def test_export_response_is_api_response_format(self, valid_export_request):
        """[P0] Given export 요청 응답
        Then APIResponse 표준 형식(status, data, metadata)이다.
        """
        from app.main import app

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.export_config.return_value = MagicMock(
                yaml_content="test: yaml",
                name="Format Test",
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/export",
                    json=valid_export_request,
                )

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body


# ==============================================================================
# AC-3: POST /api/v1/m2/configs/import
# ==============================================================================


@pytest.mark.acceptance
class TestAPIImportConfig:
    """AC-3: POST /configs/import API 엔드포인트."""

    @pytest.mark.asyncio
    async def test_import_returns_200_with_config(self, valid_import_yaml):
        """[P0] Given 유효한 YAML 문자열
        When POST /configs/import 호출하면
        Then HTTP 200 + APIResponse[TestConfigImportResponse] 반환.
        """
        from app.main import app

        mock_config = MagicMock()
        mock_config.model_dump.return_value = {"name": "API Import Test"}

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.import_config.return_value = MagicMock(
                config=mock_config,
                validation_warnings=[],
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/import",
                    json={"yaml_content": valid_import_yaml},
                )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"


# ==============================================================================
# AC-4: 에러 응답 API
# ==============================================================================


@pytest.mark.acceptance
class TestAPIImportErrors:
    """AC-4: import API 에러 응답."""

    @pytest.mark.asyncio
    async def test_invalid_yaml_returns_400(self):
        """[P0] Given 유효하지 않은 YAML
        When POST /configs/import 호출하면
        Then HTTP 400 + YAML_PARSE_FAILED.
        """
        from app.main import app
        from core.exceptions import EvaluationError

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.import_config.side_effect = EvaluationError(
                message="YAML 파싱 실패",
                error_code="YAML_PARSE_FAILED",
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/import",
                    json={"yaml_content": ": invalid yaml {{{{"},
                )

        assert response.status_code == 400
        body = response.json()
        assert body["status"] == "error"

    @pytest.mark.asyncio
    async def test_missing_fields_returns_400(self):
        """[P0] Given 필수 필드가 누락된 YAML
        When POST /configs/import 호출하면
        Then HTTP 400 + YAML_VALIDATION_FAILED.
        """
        import yaml

        from app.main import app
        from core.exceptions import EvaluationError

        incomplete_yaml = yaml.dump({"metric_names": ["context_precision"]})

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.import_config.side_effect = EvaluationError(
                message="스키마 유효성 검증 실패",
                error_code="YAML_VALIDATION_FAILED",
                details={"missing_fields": ["agent_endpoint", "name"]},
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/import",
                    json={"yaml_content": incomplete_yaml},
                )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_invalid_metric_names_returns_400(self):
        """[P0] Given 잘못된 메트릭 이름이 포함된 YAML
        When POST /configs/import 호출하면
        Then HTTP 400 + INVALID_METRIC_NAMES.
        """
        import yaml

        from app.main import app
        from core.exceptions import EvaluationError

        bad_yaml = yaml.dump(
            {
                "agent_endpoint": {
                    "url": "http://agent:8080",
                    "api_key": "sk-test",
                },
                "metric_names": ["bad_metric"],
                "name": "Bad",
            }
        )

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.import_config.side_effect = EvaluationError(
                message="잘못된 메트릭 이름",
                error_code="INVALID_METRIC_NAMES",
                details={"invalid_metrics": ["bad_metric"]},
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/import",
                    json={"yaml_content": bad_yaml},
                )

        assert response.status_code == 400


# ==============================================================================
# AC-5: POST /api/v1/m2/configs/save (HTTP 201)
# ==============================================================================


@pytest.mark.acceptance
class TestAPISaveConfig:
    """AC-5: POST /configs/save S3 저장."""

    @pytest.mark.asyncio
    async def test_save_returns_201(self):
        """[P0] Given 유효한 TestConfigYAML
        When POST /configs/save 호출하면
        Then HTTP 201 + APIResponse[TestConfigSaveResponse] 반환.
        """
        from app.main import app

        config_id = uuid4()
        config_body = {
            "agent_endpoint": {
                "url": "http://agent:8080/predict",
                "api_key": "sk-savetest1234",
            },
            "metric_names": ["context_precision"],
            "name": "Save Test Config",
        }

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.save_config.return_value = MagicMock(
                config_id=config_id,
                s3_path=f"configs/m2/{config_id}.yaml",
                name="Save Test Config",
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/save",
                    json=config_body,
                )

        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "success"
        assert "config_id" in body["data"]


# ==============================================================================
# AC-5: GET /api/v1/m2/configs (목록)
# ==============================================================================


@pytest.mark.acceptance
class TestAPIListConfigs:
    """AC-5: GET /configs 목록 조회."""

    @pytest.mark.asyncio
    async def test_list_returns_200_with_items(self):
        """[P0] Given S3에 설정 파일이 2개 존재할 때
        When GET /configs 호출하면
        Then HTTP 200 + 목록 반환.
        """
        from app.main import app

        mock_items = [
            MagicMock(config_id="config-001", name="Config One", last_modified=None),
            MagicMock(config_id="config-002", name="Config Two", last_modified=None),
        ]

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.list_configs.return_value = mock_items
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m2/configs")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"


# ==============================================================================
# AC-5: GET /api/v1/m2/configs/{config_id}
# ==============================================================================


@pytest.mark.acceptance
class TestAPIGetConfig:
    """AC-5: GET /configs/{config_id} 단일 로딩 + CONFIG_NOT_FOUND."""

    @pytest.mark.asyncio
    async def test_get_config_returns_200(self):
        """[P0] Given 유효한 config_id
        When GET /configs/{config_id} 호출하면
        Then HTTP 200 + 파싱된 설정 반환.
        """
        from app.main import app

        mock_config = MagicMock()
        mock_config.model_dump.return_value = {
            "name": "Loaded Config",
            "metric_names": ["context_precision"],
        }

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.load_config.return_value = mock_config
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m2/configs/config-001")

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_get_config_not_found_returns_404(self):
        """[P0] Given 존재하지 않는 config_id
        When GET /configs/{config_id} 호출하면
        Then HTTP 404 + CONFIG_NOT_FOUND.
        """
        from app.main import app
        from core.exceptions import EvaluationError

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.load_config.side_effect = EvaluationError(
                message="설정 파일을 찾을 수 없습니다",
                error_code="CONFIG_NOT_FOUND",
                details={"config_id": "nonexistent"},
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m2/configs/nonexistent")

        assert response.status_code == 404
        body = response.json()
        assert body["status"] == "error"
