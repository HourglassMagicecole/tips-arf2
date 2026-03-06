"""통합 테스트 — Story 4.7 M3 config API 엔드포인트.

POST /api/v1/m3/config/export  — YAML 내보내기.
POST /api/v1/m3/config/import  — YAML 불러오기.
POST /api/v1/m3/config/save    — S3 저장 (HTTP 201).
GET  /api/v1/m3/config         — 목록 조회.
GET  /api/v1/m3/config/{id}    — 단일 로딩 + CONFIG_NOT_FOUND 404.

Mock: M3Service via patch (API 라우팅 검증 목적).
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import yaml
from httpx import ASGITransport, AsyncClient

from app.main import app
from core.exceptions import OptimizationError
from modules.m3.schemas import (
    OptConfigExportResponse,
    OptConfigImportResponse,
    OptConfigListItem,
    OptConfigSaveResponse,
    OptimizationConfigYAML,
)
from modules.m3.service import M3Service


@pytest.fixture
def valid_node():
    return {
        "node_type": "query_expansion",
        "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
    }


@pytest.fixture
def valid_export_request(valid_node):
    return {
        "nodes": [valid_node],
        "metrics": ["retrieval_f1"],
        "project_dir": "/data/project",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
        "name": "Integration Export Test",
    }


@pytest.fixture
def valid_config_data(valid_node):
    return {
        "nodes": [valid_node],
        "metrics": ["retrieval_f1", "bleu"],
        "project_dir": "/data/project",
        "qa_data_path": "/data/qa.parquet",
        "corpus_data_path": "/data/corpus.parquet",
        "name": "Integration Config",
    }


@pytest.fixture
def valid_yaml_string(valid_config_data):
    return yaml.dump(valid_config_data, default_flow_style=False, allow_unicode=True)


class TestExportEndpoint:
    """POST /api/v1/m3/config/export."""

    @pytest.mark.asyncio
    async def test_export_returns_200_with_yaml(self, valid_export_request):
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = MagicMock(spec=M3Service)
            mock_svc.export_config.return_value = OptConfigExportResponse(
                yaml_content="nodes:\n  - node_type: query_expansion\n",
                name="Integration Export Test",
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/api/v1/m3/config/export", json=valid_export_request)

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "yaml_content" in body["data"]

    @pytest.mark.asyncio
    async def test_export_api_response_format(self, valid_export_request):
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = MagicMock(spec=M3Service)
            mock_svc.export_config.return_value = OptConfigExportResponse(
                yaml_content="test: yaml",
                name="Format",
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/api/v1/m3/config/export", json=valid_export_request)

        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body


class TestImportEndpoint:
    """POST /api/v1/m3/config/import."""

    @pytest.mark.asyncio
    async def test_import_returns_200(self, valid_yaml_string):
        mock_config = OptimizationConfigYAML(
            nodes=[
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
                }
            ],
            metrics=["retrieval_f1"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Import Test",
        )

        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.return_value = OptConfigImportResponse(
                config=mock_config,
                validation_warnings=[],
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": valid_yaml_string},
                )

        assert response.status_code == 200
        assert response.json()["status"] == "success"

    @pytest.mark.asyncio
    async def test_import_invalid_yaml_returns_400(self):
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.side_effect = OptimizationError(
                message="YAML 파싱 실패",
                error_code="YAML_PARSE_FAILED",
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": ": bad {{{{"},
                )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_import_missing_fields_returns_400(self):
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.import_config.side_effect = OptimizationError(
                message="필수 필드 누락",
                error_code="YAML_VALIDATION_FAILED",
                details={"missing": ["nodes"]},
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/m3/config/import",
                    json={"yaml_content": "metrics:\n  - bleu\n"},
                )

        assert response.status_code == 400


class TestSaveEndpoint:
    """POST /api/v1/m3/config/save (HTTP 201)."""

    @pytest.mark.asyncio
    async def test_save_returns_201(self, valid_config_data):
        config_id = uuid4()
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.save_config.return_value = OptConfigSaveResponse(
                config_id=config_id,
                s3_path=f"configs/m3/{config_id}.yaml",
                name="Integration Config",
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post("/api/v1/m3/config/save", json=valid_config_data)

        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "success"
        assert "config_id" in body["data"]


class TestListEndpoint:
    """GET /api/v1/m3/config."""

    @pytest.mark.asyncio
    async def test_list_returns_200(self):
        mock_items = [
            OptConfigListItem(config_id="c1", name="C1", last_modified=None),
            OptConfigListItem(config_id="c2", name="C2", last_modified=None),
        ]
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.list_configs.return_value = mock_items
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config")

        assert response.status_code == 200
        assert response.json()["status"] == "success"


class TestGetConfigEndpoint:
    """GET /api/v1/m3/config/{config_id}."""

    @pytest.mark.asyncio
    async def test_get_returns_200(self):
        mock_config = OptimizationConfigYAML(
            nodes=[
                {
                    "node_type": "query_expansion",
                    "modules": [{"module_type": "query_decompose", "parameters": {"llm": "openai"}}],
                }
            ],
            metrics=["retrieval_f1"],
            project_dir="/data/project",
            qa_data_path="/data/qa.parquet",
            corpus_data_path="/data/corpus.parquet",
            name="Loaded",
        )

        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.load_config.return_value = mock_config
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config/config-001")

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_get_not_found_returns_404(self):
        with patch("app.api.v1.m3.get_m3_service") as mock_get:
            mock_svc = AsyncMock(spec=M3Service)
            mock_svc.load_config.side_effect = OptimizationError(
                message="Not found",
                error_code="CONFIG_NOT_FOUND",
                details={"config_id": "missing"},
            )
            mock_get.return_value = mock_svc

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/api/v1/m3/config/missing")

        assert response.status_code == 404
