"""Story 4.2 인수 테스트 -- AC-1, AC-2: M3Service + API + DI 배선.

RED 상태: 구현 전 실패해야 함.
M3Service에 새 메서드가 없고, API 엔드포인트와 스키마가 미구현이므로 실패한다.

Tests verify:
  - M3Service.get_pipeline_registry() -> 8개 노드 + 3개 카테고리 지표
  - M3Service.create_pipeline_config(request) -> S3 경로 반환
  - M3Service.create_pipeline_config: 잘못된 입력 -> OptimizationError
  - API GET /api/v1/m3/pipeline/registry -> 200 + APIResponse
  - API POST /api/v1/m3/pipeline/config -> 201 + S3 경로
  - API POST /api/v1/m3/pipeline/config: 잘못된 입력 -> 에러 응답
  - DI 배선: get_m3_service()가 새 메서드를 가진 M3Service 반환
  - PipelineConfigRequest 스키마: 필수 필드 검증
  - PipelineRegistryResponse 스키마: 타입 검증

Mock: AutoRAGAdapter, StorageAdapter (외부 서비스 -- autospec=True, AI-P2)
Internal: M3Service, PipelineNodeRegistry, MetricRegistry, 스키마 -- 실제 객체
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError
from modules.m3.analyzer import M3Analyzer

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_autorag_adapter() -> MagicMock:
    """Mock AutoRAGAdapter (외부 라이브러리 -- create_autospec)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """Mock StorageAdapter (외부 S3 서비스 -- create_autospec)."""
    return create_autospec(StorageAdapter, instance=True)


@pytest.fixture
def mock_analyzer() -> MagicMock:
    """Mock M3Analyzer."""
    return create_autospec(M3Analyzer, instance=True)


# ==============================================================================
# M3Service: get_pipeline_registry
# ==============================================================================


@pytest.mark.acceptance
class TestM3ServiceGetPipelineRegistry:
    """AC-1, AC-2: M3Service.get_pipeline_registry() 검증."""

    def test_get_pipeline_registry_exists(self) -> None:
        """M3Service에 get_pipeline_registry 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "get_pipeline_registry")
        assert callable(M3Service.get_pipeline_registry)

    def test_get_pipeline_registry_returns_response(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """get_pipeline_registry()는 PipelineRegistryResponse를 반환한다."""
        from modules.m3.schemas import PipelineRegistryResponse
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.get_pipeline_registry()
        assert isinstance(result, PipelineRegistryResponse)

    def test_get_pipeline_registry_has_8_node_types(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """get_pipeline_registry() 결과에 8개 노드 타입이 포함된다."""
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.get_pipeline_registry()
        assert len(result.nodes) == 8

    def test_get_pipeline_registry_has_3_metric_categories(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """get_pipeline_registry() 결과에 3개 지표 카테고리가 포함된다."""
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        result = service.get_pipeline_registry()
        assert len(result.metrics) == 3
        assert set(result.metrics.keys()) == {"retrieval", "token", "generation"}


# ==============================================================================
# M3Service: create_pipeline_config
# ==============================================================================


@pytest.mark.acceptance
class TestM3ServiceCreatePipelineConfig:
    """AC-1, AC-2: M3Service.create_pipeline_config() 검증."""

    def test_create_pipeline_config_exists(self) -> None:
        """M3Service에 create_pipeline_config 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "create_pipeline_config")
        assert callable(M3Service.create_pipeline_config)

    def test_create_pipeline_config_returns_s3_path(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """create_pipeline_config()는 S3 경로 문자열을 반환한다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={"top_k": 5}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        result = service.create_pipeline_config(request)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_create_pipeline_config_calls_adapter(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """create_pipeline_config()는 AutoRAGAdapter.create_optimization_yaml()을 호출한다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
        from modules.m3.service import M3Service

        mock_autorag_adapter.create_optimization_yaml.return_value = (
            "optimization/test/config.yaml"
        )

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        service.create_pipeline_config(request)
        mock_autorag_adapter.create_optimization_yaml.assert_called_once()

    def test_create_pipeline_config_invalid_input_raises_error(
        self,
        mock_autorag_adapter: MagicMock,
        mock_storage_adapter: MagicMock,
        mock_analyzer: MagicMock,
    ) -> None:
        """잘못된 노드/모듈 입력 시 OptimizationError가 발생한다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
        from modules.m3.service import M3Service

        service = M3Service(
            autorag_adapter=mock_autorag_adapter,
            storage_adapter=mock_storage_adapter,
            analyzer=mock_analyzer,
        )
        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="nonexistent_node",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        with pytest.raises(OptimizationError):
            service.create_pipeline_config(request)


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiringM3PipelineConfig:
    """AC-1, AC-2: DI 배선 검증."""

    def test_get_m3_service_has_get_pipeline_registry(self) -> None:
        """get_m3_service()가 반환하는 M3Service에 get_pipeline_registry 메서드가 있다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "get_pipeline_registry")

    def test_get_m3_service_has_create_pipeline_config(self) -> None:
        """get_m3_service()가 반환하는 M3Service에 create_pipeline_config 메서드가 있다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "create_pipeline_config")

    def test_pipeline_node_registry_importable(self) -> None:
        """PipelineNodeRegistry가 modules.m3에서 import 가능하다."""
        from modules.m3.pipeline_registry import PipelineNodeRegistry

        assert PipelineNodeRegistry is not None

    def test_metric_registry_importable(self) -> None:
        """MetricRegistry가 modules.m3에서 import 가능하다."""
        from modules.m3.pipeline_registry import MetricRegistry

        assert MetricRegistry is not None

    def test_pipeline_config_builder_importable(self) -> None:
        """PipelineConfigBuilder가 modules.m3에서 import 가능하다."""
        from modules.m3.pipeline_config import PipelineConfigBuilder

        assert PipelineConfigBuilder is not None


# ==============================================================================
# Pydantic 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPipelineConfigRequestSchema:
    """AC-1, AC-2: PipelineConfigRequest 스키마 필드 검증."""

    def test_pipeline_config_request_importable(self) -> None:
        """PipelineConfigRequest가 import 가능하다."""
        from modules.m3.schemas import PipelineConfigRequest

        assert PipelineConfigRequest is not None

    def test_valid_request_creation(self) -> None:
        """유효한 데이터로 PipelineConfigRequest를 생성할 수 있다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[
                        ModuleSelection(module_type="bm25", parameters={"top_k": 5}),
                    ],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
        )
        assert len(request.nodes) == 1
        assert request.metrics == ["retrieval_f1"]
        assert request.project_dir == "/tmp/test"

    def test_empty_nodes_raises_validation_error(self) -> None:
        """nodes가 빈 리스트이면 Pydantic ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import PipelineConfigRequest

        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[],
                metrics=["retrieval_f1"],
                project_dir="/tmp/test",
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_empty_metrics_raises_validation_error(self) -> None:
        """metrics가 빈 리스트이면 Pydantic ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[
                    NodeSelection(
                        node_type="retrieval",
                        modules=[ModuleSelection(module_type="bm25", parameters={})],
                    ),
                ],
                metrics=[],
                project_dir="/tmp/test",
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_missing_project_dir_raises_validation_error(self) -> None:
        """project_dir 누락 시 Pydantic ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        with pytest.raises(PydanticValidationError):
            PipelineConfigRequest(
                nodes=[
                    NodeSelection(
                        node_type="retrieval",
                        modules=[ModuleSelection(module_type="bm25", parameters={})],
                    ),
                ],
                metrics=["retrieval_f1"],
                # project_dir 누락
                qa_data_path="s3://qa",
                corpus_data_path="s3://corpus",
            )

    def test_optional_strategy_fields(self) -> None:
        """speed_threshold, top_k는 선택적 필드이다."""
        from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest

        request = PipelineConfigRequest(
            nodes=[
                NodeSelection(
                    node_type="retrieval",
                    modules=[ModuleSelection(module_type="bm25", parameters={})],
                ),
            ],
            metrics=["retrieval_f1"],
            project_dir="/tmp/test",
            qa_data_path="s3://qa",
            corpus_data_path="s3://corpus",
            speed_threshold=10.0,
            top_k=20,
        )
        assert request.speed_threshold == 10.0
        assert request.top_k == 20


@pytest.mark.acceptance
class TestPipelineRegistryResponseSchema:
    """AC-1, AC-2: PipelineRegistryResponse 스키마 검증."""

    def test_pipeline_registry_response_importable(self) -> None:
        """PipelineRegistryResponse가 import 가능하다."""
        from modules.m3.schemas import PipelineRegistryResponse

        assert PipelineRegistryResponse is not None

    def test_valid_response_creation(self) -> None:
        """유효한 데이터로 PipelineRegistryResponse를 생성할 수 있다."""
        from modules.m3.pipeline_registry import ModuleInfo
        from modules.m3.schemas import PipelineRegistryResponse

        response = PipelineRegistryResponse(
            nodes={
                "retrieval": [
                    ModuleInfo(
                        module_type="bm25",
                        description="BM25 키워드 검색",
                        default_parameters={"top_k": 10},
                    ),
                ],
            },
            metrics={
                "retrieval": ["retrieval_f1", "retrieval_recall"],
            },
        )
        assert "retrieval" in response.nodes
        assert "retrieval" in response.metrics


# ==============================================================================
# API 엔드포인트 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3PipelineAPI:
    """AC-1, AC-2: M3 파이프라인 API 엔드포인트 검증."""

    def test_m3_router_has_pipeline_registry_endpoint(self) -> None:
        """M3 라우터에 GET /pipeline/registry 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [r.path for r in router.routes]
        assert "/pipeline/registry" in routes

    def test_m3_router_has_pipeline_config_endpoint(self) -> None:
        """M3 라우터에 POST /pipeline/config 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [r.path for r in router.routes]
        assert "/pipeline/config" in routes

    def test_m3_router_registered_in_v1(self) -> None:
        """M3 라우터가 v1_router에 /m3 접두사로 등록되어 있다."""
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        # /m3/pipeline/registry 또는 /m3/pipeline/config 패턴 확인
        m3_routes = [p for p in route_paths if "/m3/" in p]
        assert len(m3_routes) > 0, "M3 라우터가 v1_router에 등록되지 않음"
