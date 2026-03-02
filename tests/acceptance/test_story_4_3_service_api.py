"""Story 4.3 인수 테스트 -- AC-1+2+3: M3Service, API 엔드포인트, DI 배선, 스키마.

RED 상태: 구현 전 실패해야 함.
새 API 엔드포인트와 스키마가 아직 없으므로 실패한다.

Tests verify:
  - M3Service.run_optimization() 메서드 존재 검증 (AC-1)
  - POST /api/v1/m3/optimization/start → 202 Accepted (AC-1, AC-3)
  - GET /api/v1/m3/optimization/{id} → 200 OK (AC-2)
  - GET /api/v1/m3/optimization/{id}/status → 200 OK (AC-3)
  - DI 배선: get_m3_service() session_factory 불포함 (AC-1)
  - OptimizationStartRequest 스키마 검증 (AC-1, AC-3)
  - OptimizationStartResponse 스키마 검증 (AC-3)
  - OptimizationRunResponse 스키마 검증 (AC-2)

Mock: AutoRAGAdapter, StorageAdapter, DB 세션 (외부 서비스 -- autospec=True, AI-P2)
Internal: M3Service, 스키마 -- 실제 객체
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from modules.m3.analyzer import M3Analyzer

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_autorag_adapter() -> MagicMock:
    """Mock AutoRAGAdapter (외부 CLI 래퍼 -- create_autospec)."""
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
# AC-1: M3Service.run_optimization DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestM3ServiceDIWiring:
    """AC-1: M3Service DI 배선 검증 — session_factory 불포함."""

    def test_get_m3_service_no_session_factory(self) -> None:
        """get_m3_service()는 session_factory 없이 M3Service를 생성한다."""
        import inspect

        from app.dependencies import get_m3_service

        # get_m3_service 함수 소스에서 session_factory 주입이 없는지 확인
        source = inspect.getsource(get_m3_service)
        assert "session_factory" not in source

    def test_m3_service_has_run_optimization(self) -> None:
        """M3Service에 run_optimization 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "run_optimization")

    def test_m3_service_constructor_params(self) -> None:
        """M3Service 생성자에 session_factory가 없다."""
        import inspect

        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.__init__)
        params = list(sig.parameters.keys())
        assert "session_factory" not in params
        assert "autorag_adapter" in params
        assert "storage_adapter" in params
        assert "analyzer" in params


# ==============================================================================
# AC-1, AC-3: Pydantic 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationStartRequestSchema:
    """AC-1, AC-3: OptimizationStartRequest 스키마 검증."""

    def test_optimization_start_request_importable(self) -> None:
        """OptimizationStartRequest가 import 가능하다."""
        from modules.m3.schemas import OptimizationStartRequest

        assert OptimizationStartRequest is not None

    def test_valid_request_creation(self) -> None:
        """유효한 데이터로 OptimizationStartRequest를 생성할 수 있다."""
        from modules.m3.schemas import (
            ModuleSelection,
            NodeSelection,
            OptimizationStartRequest,
            PipelineConfigRequest,
        )

        config = PipelineConfigRequest(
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
        )
        request = OptimizationStartRequest(
            config=config,
            evaluation_run_id="eval-123",
            experiment_id="exp-456",
        )
        assert request.evaluation_run_id == "eval-123"
        assert request.experiment_id == "exp-456"
        assert request.config is not None

    def test_missing_config_raises_validation_error(self) -> None:
        """config 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import OptimizationStartRequest

        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                evaluation_run_id="eval-123",
                experiment_id="exp-456",
            )

    def test_missing_evaluation_run_id_raises_validation_error(self) -> None:
        """evaluation_run_id 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import (
            ModuleSelection,
            NodeSelection,
            OptimizationStartRequest,
            PipelineConfigRequest,
        )

        config = PipelineConfigRequest(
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
        )
        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                config=config,
                experiment_id="exp-456",
            )

    def test_missing_experiment_id_raises_validation_error(self) -> None:
        """experiment_id 누락 시 ValidationError가 발생한다."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import (
            ModuleSelection,
            NodeSelection,
            OptimizationStartRequest,
            PipelineConfigRequest,
        )

        config = PipelineConfigRequest(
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
        )
        with pytest.raises(PydanticValidationError):
            OptimizationStartRequest(
                config=config,
                evaluation_run_id="eval-123",
            )


@pytest.mark.acceptance
class TestOptimizationStartResponseSchema:
    """AC-3: OptimizationStartResponse 스키마 검증."""

    def test_optimization_start_response_importable(self) -> None:
        """OptimizationStartResponse가 import 가능하다."""
        from modules.m3.schemas import OptimizationStartResponse

        assert OptimizationStartResponse is not None

    def test_valid_response_creation(self) -> None:
        """유효한 데이터로 OptimizationStartResponse를 생성할 수 있다."""
        from modules.m3.schemas import OptimizationStartResponse

        response = OptimizationStartResponse(
            task_id="task-abc-123",
            optimization_status="queued",
        )
        assert response.task_id == "task-abc-123"
        assert response.optimization_status == "queued"

    def test_default_status_is_queued(self) -> None:
        """optimization_status의 기본값이 'queued'이다."""
        from modules.m3.schemas import OptimizationStartResponse

        response = OptimizationStartResponse(task_id="task-123")
        assert response.optimization_status == "queued"


@pytest.mark.acceptance
class TestOptimizationRunResponseSchema:
    """AC-2: OptimizationRunResponse 스키마 검증."""

    def test_optimization_run_response_importable(self) -> None:
        """OptimizationRunResponse가 import 가능하다."""
        from modules.m3.schemas import OptimizationRunResponse

        assert OptimizationRunResponse is not None

    def test_valid_response_creation(self) -> None:
        """유효한 데이터로 OptimizationRunResponse를 생성할 수 있다."""
        from datetime import datetime

        from modules.m3.schemas import OptimizationRunResponse

        response = OptimizationRunResponse(
            id="run-123",
            experiment_id="exp-456",
            evaluation_run_id="eval-789",
            status="completed",
            total_trials=5,
            best_trial_id=2,
            improvement_rate=15.5,
            best_config={"retrieval": {"module_type": "bm25"}},
            weak_points=[{"area": "retrieval", "metric_name": "recall"}],
            artifact_path="s3://results/opt.json",
            started_at=datetime.now(),
            completed_at=datetime.now(),
            created_at=datetime.now(),
        )
        assert response.status == "completed"
        assert response.total_trials == 5
        assert response.best_trial_id == 2

    def test_optional_fields_default_none(self) -> None:
        """선택적 필드는 기본값이 None이다."""
        from datetime import datetime

        from modules.m3.schemas import OptimizationRunResponse

        response = OptimizationRunResponse(
            id="run-123",
            experiment_id="exp-456",
            evaluation_run_id="eval-789",
            status="pending",
            total_trials=0,
            created_at=datetime.now(),
        )
        assert response.best_trial_id is None
        assert response.improvement_rate is None
        assert response.best_config is None
        assert response.weak_points is None
        assert response.artifact_path is None
        assert response.started_at is None
        assert response.completed_at is None

    def test_from_attributes_config(self) -> None:
        """OptimizationRunResponse에 from_attributes=True가 설정되어 있다."""
        from modules.m3.schemas import OptimizationRunResponse

        assert OptimizationRunResponse.model_config.get("from_attributes") is True


# ==============================================================================
# AC-1, AC-3: API 엔드포인트 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestOptimizationAPIEndpoints:
    """AC-1, AC-3: M3 최적화 API 엔드포인트 존재 검증."""

    def test_m3_router_has_optimization_start_endpoint(self) -> None:
        """M3 라우터에 POST /optimization/start 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        optimization_start = [
            (path, methods)
            for path, methods in routes
            if path == "/optimization/start" and "POST" in methods
        ]
        assert len(optimization_start) > 0, "POST /optimization/start 엔드포인트가 없음"

    def test_m3_router_has_optimization_get_endpoint(self) -> None:
        """M3 라우터에 GET /optimization/{optimization_run_id} 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        optimization_get = [
            (path, methods)
            for path, methods in routes
            if "optimization" in path
            and "{optimization_run_id}" in path
            and "GET" in methods
            and "status" not in path
        ]
        assert len(optimization_get) > 0, "GET /optimization/{id} 엔드포인트가 없음"

    def test_m3_router_has_optimization_status_endpoint(self) -> None:
        """M3 라우터에 GET /optimization/task/{task_id}/status 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        optimization_status = [
            (path, methods)
            for path, methods in routes
            if path == "/optimization/task/{task_id}/status" and "GET" in methods
        ]
        assert len(optimization_status) > 0, "GET /optimization/task/{task_id}/status 엔드포인트가 없음"

    def test_optimization_start_returns_202(self) -> None:
        """POST /optimization/start 엔드포인트의 status_code가 202이다."""
        from app.api.v1.m3 import router

        for route in router.routes:
            if (
                hasattr(route, "path")
                and route.path == "/optimization/start"
                and hasattr(route, "methods")
                and "POST" in route.methods
            ):
                # FastAPI route에서 status_code 확인
                assert route.status_code == 202, (
                    f"status_code가 202가 아님: {route.status_code}"
                )
                return
        pytest.fail("POST /optimization/start 라우트를 찾을 수 없음")

    def test_optimization_endpoints_in_v1_router(self) -> None:
        """M3 최적화 엔드포인트가 v1_router에 등록되어 있다."""
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        # /m3/optimization 패턴이 하나 이상 존재해야 함
        m3_opt_routes = [p for p in route_paths if "/m3/optimization" in p]
        assert len(m3_opt_routes) > 0, "M3 최적화 라우트가 v1_router에 등록되지 않음"


# ==============================================================================
# AC-1, AC-2: APIResponse 형식 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAPIResponseFormat:
    """AC-1, AC-2: API 엔드포인트가 APIResponse 형식을 사용하는지 검증."""

    def test_api_response_importable(self) -> None:
        """APIResponse가 import 가능하다."""
        from core.schemas.response import APIResponse

        assert APIResponse is not None

    def test_api_response_has_status_field(self) -> None:
        """APIResponse에 status 필드가 있다."""
        from core.schemas.response import APIResponse

        response = APIResponse(status="success", data={"task_id": "abc"})
        assert response.status == "success"
