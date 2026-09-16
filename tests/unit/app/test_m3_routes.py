"""M3 API 엔드포인트 단위 테스트.

Task 6: GET /pipeline/registry, POST /pipeline/config 검증.
Task 5 (Story 4.3): POST /optimization/start, GET /optimization/{id}, GET /optimization/{id}/status 검증.

Mock: M3Service (create_autospec), Celery run_optimization (외부 서비스 -- autospec=True, AI-P2)
Internal: FastAPI TestClient, APIResponse -- 실제 객체
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, create_autospec, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from core.exceptions import OptimizationError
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
            metrics={"ragas": ["faithfulness"]},
            baseline_metrics=["faithfulness"],
        )
        response = client.get("/api/v1/m3/pipeline/registry")
        assert response.status_code == 200

    def test_returns_api_response_format(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        mock_m3_service.get_pipeline_registry.return_value = PipelineRegistryResponse(
            nodes={"retrieval": []},
            metrics={"ragas": []},
            baseline_metrics=["faithfulness"],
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
            metrics={"ragas": ["faithfulness"]},
            baseline_metrics=["faithfulness"],
        )
        response = client.get("/api/v1/m3/pipeline/registry")
        data = response.json()["data"]
        assert "nodes" in data
        assert "metrics" in data
        assert "baseline_metrics" in data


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
            "metrics": ["faithfulness"],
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
            "metrics": ["faithfulness"],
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
            "metrics": ["faithfulness"],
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


# ==============================================================================
# Task 5 (Story 4.3): 최적화 API 엔드포인트 검증
# ==============================================================================


class TestStartOptimization:
    """Task 5: POST /api/v1/m3/optimization/start 검증."""

    @pytest.fixture
    def mock_run_optimization(self) -> MagicMock:
        """Mock run_optimization Celery task."""
        mock_task = MagicMock()
        mock_task.delay.return_value = MagicMock(id="celery-task-123")
        return mock_task

    @pytest.fixture
    def opt_client(self, mock_m3_service: MagicMock, mock_run_optimization: MagicMock) -> TestClient:
        """TestClient with mocked M3Service and run_optimization."""
        with (
            patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service),
            patch("app.api.v1.m3.run_optimization", mock_run_optimization),
        ):
            yield TestClient(app)

    @pytest.fixture
    def valid_payload(self) -> dict:
        """유효한 OptimizationStartRequest 페이로드."""
        return {
            "config": {
                "nodes": [
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {"top_k": 10}}],
                    },
                    {
                        "node_type": "prompt_maker",
                        "modules": [{"module_type": "fstring", "parameters": {}}],
                    },
                    {
                        "node_type": "generator",
                        "modules": [{"module_type": "openai_llm", "parameters": {"llm": "gpt-4o-mini"}}],
                    },
                ],
                "metrics": ["faithfulness", "context_precision"],
                "project_dir": "/tmp/test",
                "qa_data_path": "s3://qa",
                "corpus_data_path": "s3://corpus",
            },
            "evaluation_run_id": str(uuid4()),
            "experiment_id": str(uuid4()),
            "objective_metrics": ["context_precision"],
        }

    def test_returns_202(
        self,
        opt_client: TestClient,
        mock_run_optimization: MagicMock,
        valid_payload: dict,
    ) -> None:
        """유효한 요청 시 202 Accepted를 반환한다."""
        response = opt_client.post("/api/v1/m3/optimization/start", json=valid_payload)
        assert response.status_code == 202

    def test_returns_task_id(
        self,
        opt_client: TestClient,
        mock_run_optimization: MagicMock,
        valid_payload: dict,
    ) -> None:
        """응답에 task_id가 포함된다."""
        response = opt_client.post("/api/v1/m3/optimization/start", json=valid_payload)
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["task_id"] == "celery-task-123"
        assert data["data"]["optimization_status"] == "queued"

    def test_calls_celery_delay(
        self,
        opt_client: TestClient,
        mock_run_optimization: MagicMock,
        valid_payload: dict,
    ) -> None:
        """Celery run_optimization.delay()가 호출된다."""
        opt_client.post("/api/v1/m3/optimization/start", json=valid_payload)
        mock_run_optimization.delay.assert_called_once()
        call_kwargs = mock_run_optimization.delay.call_args[1]
        assert "config_json" in call_kwargs
        assert call_kwargs["evaluation_run_id"] == valid_payload["evaluation_run_id"]
        assert call_kwargs["experiment_id"] == valid_payload["experiment_id"]
        assert call_kwargs["objective_metrics"] == valid_payload["objective_metrics"]

    def test_returns_api_response_format(
        self,
        opt_client: TestClient,
        mock_run_optimization: MagicMock,
        valid_payload: dict,
    ) -> None:
        """APIResponse 형식을 준수한다."""
        response = opt_client.post("/api/v1/m3/optimization/start", json=valid_payload)
        data = response.json()
        assert data["status"] == "success"
        assert "data" in data
        assert data["metadata"] is not None
        assert "requested_at" in data["metadata"]

    def test_invalid_payload_returns_422(
        self,
        opt_client: TestClient,
        mock_run_optimization: MagicMock,
    ) -> None:
        """필수 필드 누락 시 422를 반환한다."""
        payload = {"evaluation_run_id": "abc"}
        response = opt_client.post("/api/v1/m3/optimization/start", json=payload)
        assert response.status_code == 422

    def test_validation_error_returns_400(
        self,
        opt_client: TestClient,
        mock_m3_service: MagicMock,
        mock_run_optimization: MagicMock,
        valid_payload: dict,
    ) -> None:
        """validate_optimization_request에서 OptimizationError가 발생하면 400을 반환한다."""
        mock_m3_service.validate_optimization_request.side_effect = OptimizationError(
            message="잘못된 조합",
            error_code="MISSING_UPSTREAM_NODE",
        )

        response = opt_client.post("/api/v1/m3/optimization/start", json=valid_payload)

        assert response.status_code == 400
        assert response.json()["error"]["code"] == "MISSING_UPSTREAM_NODE"
        mock_run_optimization.delay.assert_not_called()


class TestOptimizationStartEndpointRedesign:
    """M3-D4 Task 9: objective_metrics 리스트 전달 검증."""

    @pytest.fixture
    def mock_run_optimization(self) -> MagicMock:
        mock_task = MagicMock()
        mock_task.delay.return_value = MagicMock(id="celery-task-redesign")
        return mock_task

    @pytest.fixture
    def opt_client(self, mock_m3_service: MagicMock, mock_run_optimization: MagicMock) -> TestClient:
        with (
            patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service),
            patch("app.api.v1.m3.run_optimization", mock_run_optimization),
        ):
            yield TestClient(app)

    def _build_payload(self, objective_metrics: list[str] | None = None) -> dict:
        return {
            "config": {
                "nodes": [
                    {"node_type": "retrieval", "modules": [{"module_type": "bm25", "parameters": {}}]},
                ],
                "metrics": ["faithfulness"],
                "project_dir": "/tmp/test",
                "qa_data_path": "/tmp/qa",
                "corpus_data_path": "/tmp/corpus",
            },
            "experiment_id": str(uuid4()),
            "objective_metrics": objective_metrics,
        }

    def test_objective_metrics_list_returns_202(self, opt_client: TestClient, mock_run_optimization: MagicMock) -> None:
        """objective_metrics=['faithfulness']로 HTTP 202 반환."""
        response = opt_client.post(
            "/api/v1/m3/optimization/start",
            json=self._build_payload(objective_metrics=["faithfulness"]),
        )
        assert response.status_code == 202

    def test_objective_metrics_none_returns_202(self, opt_client: TestClient, mock_run_optimization: MagicMock) -> None:
        """objective_metrics=None으로 HTTP 202 반환."""
        response = opt_client.post(
            "/api/v1/m3/optimization/start",
            json=self._build_payload(objective_metrics=None),
        )
        assert response.status_code == 202

    def test_celery_receives_objective_metrics_list(
        self, opt_client: TestClient, mock_run_optimization: MagicMock
    ) -> None:
        """Celery delay()에 objective_metrics 리스트가 전달된다."""
        opt_client.post(
            "/api/v1/m3/optimization/start",
            json=self._build_payload(objective_metrics=["context_precision"]),
        )
        call_kwargs = mock_run_optimization.delay.call_args[1]
        assert call_kwargs["objective_metrics"] == ["context_precision"]

    def test_celery_receives_objective_metrics_none(
        self, opt_client: TestClient, mock_run_optimization: MagicMock
    ) -> None:
        """Celery delay()에 objective_metrics=None이 전달된다."""
        opt_client.post(
            "/api/v1/m3/optimization/start",
            json=self._build_payload(objective_metrics=None),
        )
        call_kwargs = mock_run_optimization.delay.call_args[1]
        assert call_kwargs["objective_metrics"] is None


class TestGetOptimizationRun:
    """Task 5: GET /api/v1/m3/optimization/{optimization_run_id} 검증."""

    def test_returns_200_with_valid_id(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """존재하는 optimization_run_id로 200을 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        run_id = str(uuid4())
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = str(uuid4())
        mock_record.evaluation_run_id = str(uuid4())
        mock_record.status = "completed"
        mock_record.total_trials = 5
        mock_record.best_trial_id = 2
        mock_record.improvement_rate = 15.0
        mock_record.best_config = {"retrieval": {"module_type": "bm25"}}
        mock_record.weak_points = [{"area": "retrieval"}]
        mock_record.artifact_path = "s3://results/opt.json"
        mock_record.started_at = datetime.now(UTC)
        mock_record.completed_at = datetime.now(UTC)
        mock_record.created_at = datetime.now(UTC)

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}")
                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "success"
                assert data["data"]["id"] == run_id
                assert data["data"]["status"] == "completed"
        finally:
            app.dependency_overrides.pop(get_db_session, None)

    def test_returns_404_for_nonexistent_id(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """존재하지 않는 id로 404를 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        run_id = str(uuid4())
        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=None)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}")
                assert response.status_code == 404
        finally:
            app.dependency_overrides.pop(get_db_session, None)


class TestGetOptimizationReport:
    """GET /api/v1/m3/optimization/{id}/report 검증."""

    def test_returns_candidate_comparisons_from_artifact(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session, get_storage_adapter

        run_id = str(uuid4())
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.total_trials = 1
        mock_record.best_trial_id = 0
        mock_record.improvement_rate = 5.6
        mock_record.best_config = {"retrieval": {"module_type": "bm25"}}
        mock_record.weak_points = []
        mock_record.artifact_path = "optimizations/run/result.json"
        mock_record.started_at = datetime.now(UTC)
        mock_record.completed_at = datetime.now(UTC)

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_get_db_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"candidate_comparisons":[{"node_type":"retrieval","module_type":"bm25","parameters":{"top_k":10},'
            b'"metric_scores":{"retrieval_f1":0.82},"primary_metric_name":"retrieval_f1",'
            b'"improvement_vs_worst_pct":11.1,"is_selected":true}],'
            b'"trials":[{"trial_id":0,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":[{"node_type":"retrieval","modules":[{"module_type":"bm25","top_k":10}]}]}]},"metrics":{"retrieval_f1":0.82},"duration_seconds":12.5,"status":"completed"}]}'
        )

        app.dependency_overrides[get_db_session] = override_get_db_session
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")
                assert response.status_code == 200
                data = response.json()["data"]
                assert data["candidate_comparisons"][0]["module_type"] == "bm25"
                assert data["candidate_comparisons"][0]["improvement_vs_worst_pct"] == 11.1
                assert data["trial_comparisons"][0]["trial_id"] == 0
                assert data["trial_comparisons"][0]["node_configs"][0]["module_type"] == "bm25"
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            app.dependency_overrides.pop(get_storage_adapter, None)

    def test_prefers_artifact_feedback_fields_over_db_snapshot(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session, get_storage_adapter

        run_id = str(uuid4())
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.total_trials = 1
        mock_record.best_trial_id = 0
        mock_record.improvement_rate = None
        mock_record.best_config = {"retrieval": {"module_type": "bm25"}}
        mock_record.weak_points = [{"area": "retrieval", "metric_name": "stale"}]
        mock_record.artifact_path = "optimizations/run/result.json"
        mock_record.evaluation_run_id = None
        mock_record.started_at = datetime.now(UTC)
        mock_record.completed_at = datetime.now(UTC)

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_get_db_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"weak_points":[{"area":"generation","metric_name":"faithfulness"}],'
            b'"suggested_testcases":[{"test_type":"generation_optimization","focus_area":"generation"}],'
            b'"candidate_comparisons":[],"trials":[],"improvement_basis":"unavailable","improvement_metric_names":[]}'
        )

        app.dependency_overrides[get_db_session] = override_get_db_session
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")
                assert response.status_code == 200
                data = response.json()["data"]
                assert data["weak_points"] == [{"area": "generation", "metric_name": "faithfulness"}]
                assert data["suggested_testcases"] == [
                    {"test_type": "generation_optimization", "focus_area": "generation"}
                ]
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            app.dependency_overrides.pop(get_storage_adapter, None)

    def test_recomputes_improvement_rate_from_m2_baseline(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session, get_storage_adapter

        run_id = str(uuid4())
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.total_trials = 2
        mock_record.best_trial_id = 1
        mock_record.improvement_rate = 5.6
        mock_record.best_config = {"retrieval": {"module_type": "bm25"}}
        mock_record.weak_points = []
        mock_record.artifact_path = "optimizations/run/result.json"
        mock_record.evaluation_run_id = uuid4()
        mock_record.started_at = datetime.now(UTC)
        mock_record.completed_at = datetime.now(UTC)

        mock_evaluation_record = MagicMock()
        mock_evaluation_record.aggregate_metrics = {"context_f1": 0.70}

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(side_effect=[mock_record, mock_evaluation_record])

        async def override_get_db_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"candidate_comparisons":[],"improvement_metric_names":["retrieval_f1"],"trials":['
            b'{"trial_id":0,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":[{"node_type":"retrieval","modules":[{"module_type":"bm25","top_k":10}]}]}]},"metrics":{"retrieval_f1":0.75},"duration_seconds":12.5,"status":"completed"},'
            b'{"trial_id":1,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":[{"node_type":"retrieval","modules":[{"module_type":"vectordb","top_k":10}]}]}]},"metrics":{"retrieval_f1":0.84},"duration_seconds":11.0,"status":"completed"}]}'
        )

        mock_m3_service.calculate_improvement_summary.return_value = {
            "improvement_rate": 20.0,
            "improvement_basis": "m2_baseline",
            "baseline_score": 0.70,
            "optimized_score": 0.84,
            "improvement_metric_names": ["retrieval_f1"],
        }

        app.dependency_overrides[get_db_session] = override_get_db_session
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")
                assert response.status_code == 200
                data = response.json()["data"]
                assert data["improvement_rate"] == pytest.approx(20.0)
                assert data["improvement_basis"] == "m2_baseline"
                assert data["baseline_score"] == pytest.approx(0.70)
                assert data["optimized_score"] == pytest.approx(0.84)
                assert data["improvement_metric_names"] == ["retrieval_f1"]
                assert "M2 평가 테스트 케이스 평균(baseline)" in data["improvement_reference"]
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            app.dependency_overrides.pop(get_storage_adapter, None)

    def test_marks_improvement_unavailable_when_metric_contract_is_missing(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session, get_storage_adapter

        run_id = str(uuid4())
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.status = "completed"
        mock_record.total_trials = 1
        mock_record.best_trial_id = 0
        mock_record.improvement_rate = 5.6
        mock_record.best_config = {"retrieval": {"module_type": "bm25"}}
        mock_record.weak_points = []
        mock_record.artifact_path = "optimizations/run/result.json"
        mock_record.evaluation_run_id = str(uuid4())
        mock_record.started_at = datetime.now(UTC)
        mock_record.completed_at = datetime.now(UTC)

        mock_evaluation_record = MagicMock()
        mock_evaluation_record.aggregate_metrics = {"context_f1": 0.70}

        mock_session = AsyncMock()
        mock_session.get = AsyncMock(side_effect=[mock_record, mock_evaluation_record])

        async def override_get_db_session():
            yield mock_session

        mock_storage = MagicMock()
        mock_storage.default_bucket = "tips-arf2"
        mock_storage.download.return_value = (
            b'{"candidate_comparisons":[],"trials":['
            b'{"trial_id":0,"config":{"node_lines":[{"node_line_name":"retrieve_node_line","nodes":[{"node_type":"retrieval","modules":[{"module_type":"bm25","top_k":10}]}]}]},"metrics":{"retrieval_f1":0.84,"bleu":0.31},"duration_seconds":12.5,"status":"completed"}]}'
        )

        app.dependency_overrides[get_db_session] = override_get_db_session
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/optimization/{run_id}/report")
                assert response.status_code == 200
                data = response.json()["data"]
                assert data["improvement_rate"] is None
                assert data["improvement_basis"] == "unavailable"
                assert data["improvement_metric_names"] == []
                assert "개선율을 계산하지 못했습니다" in data["improvement_reference"]
        finally:
            app.dependency_overrides.pop(get_db_session, None)
            app.dependency_overrides.pop(get_storage_adapter, None)


class TestGetOptimizationStatus:
    """Task 5: GET /api/v1/m3/optimization/task/{task_id}/status 검증."""

    @pytest.fixture
    def mock_celery_app(self) -> MagicMock:
        """Mock celery_app.AsyncResult."""
        return MagicMock()

    @pytest.fixture
    def opt_client(self, mock_m3_service: MagicMock, mock_celery_app: MagicMock) -> TestClient:
        """TestClient with mocked dependencies."""
        with (
            patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service),
            patch("app.api.v1.m3.celery_app", mock_celery_app),
        ):
            yield TestClient(app)

    def test_returns_200(
        self,
        opt_client: TestClient,
        mock_celery_app: MagicMock,
    ) -> None:
        """Celery 작업 상태 조회 시 200을 반환한다."""
        mock_result = MagicMock()
        mock_result.state = "PROGRESS"
        mock_result.info = {"step": "running", "completed": 2, "total": 5}
        mock_celery_app.AsyncResult.return_value = mock_result

        task_id = "celery-task-123"
        response = opt_client.get(f"/api/v1/m3/optimization/task/{task_id}/status")
        assert response.status_code == 200

    def test_returns_state_in_response(
        self,
        opt_client: TestClient,
        mock_celery_app: MagicMock,
    ) -> None:
        """응답에 state가 포함된다."""
        mock_result = MagicMock()
        mock_result.state = "SUCCESS"
        mock_result.result = {"optimization_run_id": "abc", "status": "completed"}
        mock_result.info = None
        mock_celery_app.AsyncResult.return_value = mock_result

        task_id = "celery-task-123"
        response = opt_client.get(f"/api/v1/m3/optimization/task/{task_id}/status")
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["state"] == "SUCCESS"

    def test_returns_progress_info(
        self,
        opt_client: TestClient,
        mock_celery_app: MagicMock,
    ) -> None:
        """PROGRESS 상태일 때 progress 정보가 포함된다."""
        mock_result = MagicMock()
        mock_result.state = "PROGRESS"
        mock_result.info = {"step": "optimizing", "completed": 3, "total": 5}
        mock_celery_app.AsyncResult.return_value = mock_result

        task_id = "celery-task-123"
        response = opt_client.get(f"/api/v1/m3/optimization/task/{task_id}/status")
        data = response.json()
        # Story 4.8: 응답이 OptimizationProgressResponse로 구조화됨
        assert data["data"]["step"] == "optimizing"


class TestOptimizationRouterRegistration:
    """Task 5: 최적화 라우트 등록 검증."""

    def test_m3_router_has_optimization_start(self) -> None:
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        opt_start = [(path, methods) for path, methods in routes if path == "/optimization/start" and "POST" in methods]
        assert len(opt_start) > 0

    def test_m3_router_has_optimization_get(self) -> None:
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        opt_get = [
            (path, methods)
            for path, methods in routes
            if "optimization" in path and "{optimization_run_id}" in path and "GET" in methods and "status" not in path
        ]
        assert len(opt_get) > 0

    def test_m3_router_has_optimization_status(self) -> None:
        from app.api.v1.m3 import router

        routes = [(r.path, list(r.methods)) for r in router.routes if hasattr(r, "methods")]
        opt_status = [
            (path, methods)
            for path, methods in routes
            if path == "/optimization/task/{task_id}/status" and "GET" in methods
        ]
        assert len(opt_status) > 0

    def test_optimization_start_status_code_202(self) -> None:
        from app.api.v1.m3 import router

        for route in router.routes:
            if (
                hasattr(route, "path")
                and route.path == "/optimization/start"
                and hasattr(route, "methods")
                and "POST" in route.methods
            ):
                assert route.status_code == 202
                return
        pytest.fail("POST /optimization/start 라우트를 찾을 수 없음")


class TestListExperimentTestSuites:
    """Hotfix: GET /api/v1/m3/experiments/{id}/test-suites 검증."""

    def test_returns_suites_for_experiment(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """실험에 속한 TestSuite 목록을 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        exp_id = str(uuid4())
        suite_id = str(uuid4())

        mock_record = MagicMock()
        mock_record.id = suite_id
        mock_record.name = "Test Suite 1"
        mock_record.total_cases = 10
        mock_record.artifact_path = "test-suites/suite1.json"
        mock_record.source_document_path = "seeds/doc.txt"
        mock_record.created_at = datetime.now(UTC)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_record]

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/experiments/{exp_id}/test-suites")
                assert response.status_code == 200
                data = response.json()["data"]
                assert len(data) == 1
                assert data[0]["id"] == suite_id
                assert data[0]["name"] == "Test Suite 1"
                assert data[0]["artifact_path"] == "test-suites/suite1.json"
                assert data[0]["source_document_path"] == "seeds/doc.txt"
        finally:
            app.dependency_overrides.pop(get_db_session, None)

    def test_returns_empty_list_when_no_suites(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """TestSuite가 없으면 빈 목록을 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        exp_id = str(uuid4())

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/experiments/{exp_id}/test-suites")
                assert response.status_code == 200
                assert response.json()["data"] == []
        finally:
            app.dependency_overrides.pop(get_db_session, None)

    def test_returns_400_for_invalid_uuid(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """잘못된 UUID 형식이면 400을 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        mock_session = AsyncMock()

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get("/api/v1/m3/experiments/not-a-uuid/test-suites")
                assert response.status_code == 400
        finally:
            app.dependency_overrides.pop(get_db_session, None)


class TestGetExperimentDataHints:
    """Hotfix: GET /api/v1/m3/experiments/{id}/data-hints 검증."""

    def test_returns_paths_from_optimization_run(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """완료된 최적화 실행이 있으면 best_config에서 경로를 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        exp_id = str(uuid4())

        mock_opt_record = MagicMock()
        mock_opt_record.best_config = {
            "project_dir": "/data/project",
            "qa_data_path": "datasets/qa.parquet",
            "corpus_data_path": "datasets/corpus.parquet",
        }

        mock_opt_result = MagicMock()
        mock_opt_result.scalar_one_or_none.return_value = mock_opt_record

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_opt_result)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/experiments/{exp_id}/data-hints")
                assert response.status_code == 200
                data = response.json()["data"]
                assert data["project_dir"] == "/data/project"
                assert data["qa_data_path"] == "datasets/qa.parquet"
                assert data["corpus_data_path"] == "datasets/corpus.parquet"
                assert data["source"] == "optimization_run"
        finally:
            app.dependency_overrides.pop(get_db_session, None)

    def test_returns_empty_when_no_optimization_run(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """최적화 실행이 없으면 빈 hints를 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        exp_id = str(uuid4())

        mock_empty_result = MagicMock()
        mock_empty_result.scalar_one_or_none.return_value = None

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_empty_result)

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get(f"/api/v1/m3/experiments/{exp_id}/data-hints")
                assert response.status_code == 200
                data = response.json()["data"]
                assert "project_dir" not in data
                assert "qa_data_path" not in data
        finally:
            app.dependency_overrides.pop(get_db_session, None)

    def test_returns_400_for_invalid_uuid(
        self,
        mock_m3_service: MagicMock,
    ) -> None:
        """잘못된 UUID 형식이면 400을 반환한다."""
        from unittest.mock import AsyncMock

        from app.dependencies import get_db_session

        mock_session = AsyncMock()

        async def override_get_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_get_db_session
        try:
            with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
                client = TestClient(app)
                response = client.get("/api/v1/m3/experiments/not-a-uuid/data-hints")
                assert response.status_code == 400
        finally:
            app.dependency_overrides.pop(get_db_session, None)


class TestStartLlmOptimizationEndpoint:
    """POST /api/v1/m3/optimization/llm/start — LLM 트랙 시작 (PLAN stage3 Task E)."""

    @pytest.fixture
    def mock_llm_optimize(self) -> MagicMock:
        mock_task = MagicMock()
        mock_task.delay.return_value = MagicMock(id="celery-llm-task-1")
        return mock_task

    @pytest.fixture
    def llm_client(self, mock_llm_optimize: MagicMock) -> TestClient:
        with patch("app.api.v1.m3.llm_optimize", mock_llm_optimize):
            yield TestClient(app)

    @pytest.fixture
    def llm_payload(self) -> dict:
        return {
            "config": {
                "dataset_id": str(uuid4()),
                "category": "보안",
                "source_measurement_id": str(uuid4()),
                "models": ["gpt-5.6-luna"],
                "efforts": ["none"],
                "prompt_variants": [
                    {"name": "v2", "system_prompt": "기본"},
                    {"name": "v2+D9", "system_prompt": "기본+도구금지"},
                ],
            },
            "experiment_id": str(uuid4()),
        }

    def test_returns_202_and_task_id(self, llm_client, mock_llm_optimize, llm_payload) -> None:
        response = llm_client.post("/api/v1/m3/optimization/llm/start", json=llm_payload)
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["task_id"] == "celery-llm-task-1"
        mock_llm_optimize.delay.assert_called_once()

    def test_invalid_config_returns_400(self, llm_client, mock_llm_optimize, llm_payload) -> None:
        """검증 실패(채점기 모델 후보)는 큐에 넣기 전에 400으로 거절된다."""
        llm_payload["config"]["models"] = ["gpt-5.6-terra"]
        response = llm_client.post("/api/v1/m3/optimization/llm/start", json=llm_payload)
        assert response.status_code == 400
        mock_llm_optimize.delay.assert_not_called()


class TestStartRagOptimizationEndpoint:
    """POST /api/v1/m3/optimization/rag/start — RAG 판 시작 (PLAN stage4 Task C)."""

    @pytest.fixture
    def mock_rag_optimize(self) -> MagicMock:
        mock_task = MagicMock()
        mock_task.delay.return_value = MagicMock(id="celery-rag-task-1")
        return mock_task

    @pytest.fixture
    def rag_client(self, mock_rag_optimize: MagicMock) -> TestClient:
        with patch("app.api.v1.m3.rag_optimize", mock_rag_optimize):
            yield TestClient(app)

    def test_returns_202_and_task_id(self, rag_client, mock_rag_optimize) -> None:
        payload = {
            "dataset_id": str(uuid4()),
            "experiment_id": str(uuid4()),
            "pipeline": {
                "nodes": [
                    {"node_type": "retrieval", "modules": [{"module_type": "vectordb", "parameters": {"top_k": 5}}]},
                    {"node_type": "prompt_maker", "modules": [{"module_type": "fstring", "parameters": {}}]},
                    {
                        "node_type": "generator",
                        "modules": [{"module_type": "openai_llm", "parameters": {"llm": "gpt-5.6-luna"}}],
                    },
                ],
                "metrics": ["retrieval_f1"],
                "project_dir": "/tmp/kolas-rag",
                "qa_data_path": "placeholder",
                "corpus_data_path": "placeholder",
            },
        }
        response = rag_client.post("/api/v1/m3/optimization/rag/start", json=payload)
        assert response.status_code == 202
        assert response.json()["data"]["task_id"] == "celery-rag-task-1"
        mock_rag_optimize.delay.assert_called_once()


class TestRerunFailedRoute:
    def test_route_exists(self) -> None:
        from app.api.v1.m3 import router

        paths = {route.path for route in router.routes if hasattr(route, "path")}
        assert any(p.endswith("/optimization/{optimization_run_id}/rerun-failed") for p in paths)
