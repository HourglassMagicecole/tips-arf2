"""M3 API 엔드포인트 단위 테스트.

Task 6: GET /pipeline/registry, POST /pipeline/config 검증.

Mock: M3Service (create_autospec)
Internal: FastAPI TestClient, APIResponse -- 실제 객체
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from modules.m3.pipeline_registry import ModuleInfo
from modules.m3.schemas import PipelineRegistryResponse
from modules.m3.service import M3Service


@pytest.fixture
def mock_m3_service() -> MagicMock:
    """Mock M3Service (create_autospec)."""
    return create_autospec(M3Service, instance=True)


@pytest.fixture
def client(mock_m3_service: MagicMock) -> TestClient:
    """TestClient with mocked M3Service."""
    with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
        yield TestClient(app)


class TestGetPipelineRegistry:
    """Task 6: GET /api/v1/m3/pipeline/registry 검증."""

    def test_returns_200(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.get_pipeline_registry.return_value = PipelineRegistryResponse(
            nodes={
                "retrieval": [
                    ModuleInfo(module_type="bm25", description="BM25", default_parameters={}),
                ],
            },
            metrics={"retrieval": ["retrieval_f1"]},
        )
        response = client.get("/api/v1/m3/pipeline/registry")
        assert response.status_code == 200

    def test_returns_api_response_format(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.get_pipeline_registry.return_value = PipelineRegistryResponse(
            nodes={"retrieval": []},
            metrics={"retrieval": []},
        )
        response = client.get("/api/v1/m3/pipeline/registry")
        data = response.json()
        assert data["status"] == "success"
        assert "data" in data

    def test_returns_nodes_and_metrics(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.get_pipeline_registry.return_value = PipelineRegistryResponse(
            nodes={
                "retrieval": [
                    ModuleInfo(module_type="bm25", description="BM25", default_parameters={"top_k": 10}),
                ],
            },
            metrics={"retrieval": ["retrieval_f1"]},
        )
        response = client.get("/api/v1/m3/pipeline/registry")
        data = response.json()["data"]
        assert "nodes" in data
        assert "metrics" in data


class TestCreatePipelineConfig:
    """Task 6: POST /api/v1/m3/pipeline/config 검증."""

    def test_returns_201(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.create_pipeline_config.return_value = "optimization/test/config.yaml"
        payload = {
            "nodes": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "parameters": {"top_k": 5}}],
                },
            ],
            "metrics": ["retrieval_f1"],
            "project_dir": "/tmp/test",
            "qa_data_path": "s3://qa",
            "corpus_data_path": "s3://corpus",
        }
        response = client.post("/api/v1/m3/pipeline/config", json=payload)
        assert response.status_code == 201

    def test_returns_s3_path(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.create_pipeline_config.return_value = "optimization/test/config.yaml"
        payload = {
            "nodes": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "parameters": {}}],
                },
            ],
            "metrics": ["retrieval_f1"],
            "project_dir": "/tmp/test",
            "qa_data_path": "s3://qa",
            "corpus_data_path": "s3://corpus",
        }
        response = client.post("/api/v1/m3/pipeline/config", json=payload)
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["s3_path"] == "optimization/test/config.yaml"

    def test_returns_metadata_with_timestamp(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.create_pipeline_config.return_value = "s3://path"
        payload = {
            "nodes": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "parameters": {}}],
                },
            ],
            "metrics": ["retrieval_f1"],
            "project_dir": "/tmp/test",
            "qa_data_path": "s3://qa",
            "corpus_data_path": "s3://corpus",
        }
        response = client.post("/api/v1/m3/pipeline/config", json=payload)
        data = response.json()
        assert data["metadata"] is not None
        assert "requested_at" in data["metadata"]

    def test_invalid_payload_returns_422(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        """필수 필드 누락 시 422를 반환한다."""
        payload = {"nodes": [], "metrics": []}
        response = client.post("/api/v1/m3/pipeline/config", json=payload)
        assert response.status_code == 422


class TestM3RouterRegistration:
    """Task 6.3: M3 라우터가 v1에 등록되어 있는지 검증."""

    def test_m3_router_has_pipeline_registry(self) -> None:
        from app.api.v1.m3 import router

        routes = [r.path for r in router.routes]
        assert "/pipeline/registry" in routes

    def test_m3_router_has_pipeline_config(self) -> None:
        from app.api.v1.m3 import router

        routes = [r.path for r in router.routes]
        assert "/pipeline/config" in routes

    def test_m3_router_registered_in_v1(self) -> None:
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        m3_routes = [p for p in route_paths if "/m3/" in p]
        assert len(m3_routes) > 0
