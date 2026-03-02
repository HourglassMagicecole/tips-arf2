"""통합 테스트 — Story 3.8 API 엔드포인트.

POST /api/v1/m2/configs/export  — YAML 내보내기.
POST /api/v1/m2/configs/import  — YAML 불러오기.
POST /api/v1/m2/configs/save    — S3 저장 (HTTP 201).
GET  /api/v1/m2/configs         — 목록 조회.
GET  /api/v1/m2/configs/{id}    — 단일 로딩 + CONFIG_NOT_FOUND.

Mock: StorageAdapter (외부 서비스), M2Service via patch.
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import yaml
from httpx import ASGITransport, AsyncClient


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
        "name": "Integration Export Test",
    }


@pytest.fixture
def valid_import_yaml():
    """유효한 YAML 문자열."""
    data = {
        "agent_endpoint": {
            "url": "http://agent:8080/predict",
            "api_key": "sk-testapikey1234",
        },
        "metric_names": ["context_precision"],
        "name": "Integration Import Test",
    }
    return yaml.dump(data, default_flow_style=False, allow_unicode=True)


class TestExportEndpoint:
    """POST /api/v1/m2/configs/export."""

    @pytest.mark.asyncio
    async def test_export_returns_200(self, valid_export_request):
        """정상 export 시 HTTP 200 + yaml_content 반환."""
        from app.main import app

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.export_config.return_value = MagicMock(
                yaml_content="metric_names:\n- context_precision\n",
                name="Integration Export Test",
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
    async def test_export_api_response_format(self, valid_export_request):
        """APIResponse 표준 형식 확인."""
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


class TestImportEndpoint:
    """POST /api/v1/m2/configs/import."""

    @pytest.mark.asyncio
    async def test_import_returns_200(self, valid_import_yaml):
        """정상 import 시 HTTP 200."""
        from app.main import app

        mock_config = MagicMock()
        mock_config.model_dump.return_value = {"name": "Import Test"}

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

    @pytest.mark.asyncio
    async def test_invalid_yaml_returns_400(self):
        """잘못된 YAML 시 HTTP 400."""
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
                    json={"yaml_content": ": bad yaml {{"},
                )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_missing_fields_returns_400(self):
        """필수 필드 누락 시 HTTP 400."""
        from app.main import app
        from core.exceptions import EvaluationError

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.import_config.side_effect = EvaluationError(
                message="스키마 유효성 검증 실패",
                error_code="YAML_VALIDATION_FAILED",
            )
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m2/configs/import",
                    json={"yaml_content": yaml.dump({"name": "partial"})},
                )

        assert response.status_code == 400


class TestSaveEndpoint:
    """POST /api/v1/m2/configs/save."""

    @pytest.mark.asyncio
    async def test_save_returns_201(self):
        """정상 save 시 HTTP 201."""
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


class TestListEndpoint:
    """GET /api/v1/m2/configs."""

    @pytest.mark.asyncio
    async def test_list_returns_200(self):
        """정상 list 시 HTTP 200."""
        from app.main import app

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.list_configs.return_value = [
                MagicMock(config_id="c1", name="Config 1", last_modified=None),
            ]
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m2/configs")

        assert response.status_code == 200


class TestGetConfigEndpoint:
    """GET /api/v1/m2/configs/{config_id}."""

    @pytest.mark.asyncio
    async def test_get_returns_200(self):
        """정상 get 시 HTTP 200."""
        from app.main import app

        mock_config = MagicMock()
        mock_config.model_dump.return_value = {"name": "Loaded"}

        with patch("app.api.v1.m2.M2Service") as mock_svc_cls:
            mock_svc = AsyncMock()
            mock_svc.load_config.return_value = mock_config
            mock_svc_cls.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m2/configs/config-001")

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_not_found_returns_404(self):
        """존재하지 않는 config_id 시 HTTP 404."""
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
