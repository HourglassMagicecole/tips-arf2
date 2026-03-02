"""Story 4.4 인수 테스트 -- AC-1,2,3,4: 리포트 API 엔드포인트.

RED 상태: 구현 전 실패해야 함.
GET /optimization/{id}/report, GET /optimization/{id}/report/download 엔드포인트가
아직 없으므로 라우트 검증 시 실패한다.

Tests verify:
  - GET /api/v1/m3/optimization/{id}/report 엔드포인트 등록 (AC-1, AC-2, AC-3)
  - GET /api/v1/m3/optimization/{id}/report/download 엔드포인트 등록 (AC-4)
  - 리포트 조회 → APIResponse[OptimizationReportResponse] 형식 (AC-1)
  - 존재하지 않는 ID → 404 (AC-1, AC-4)
  - 미완료 상태 → 400 에러 (AC-1, AC-4)
  - 유효하지 않은 UUID → 400 에러 (AC-1)

Mock: DB 세션(AsyncSession) -- create_autospec (외부 서비스, AI-P2)
Internal: API 라우터, M3ReportService, 스키마 -- 실제 객체
"""

from __future__ import annotations

import pytest

# ==============================================================================
# AC-1, AC-4: API 엔드포인트 라우트 등록 검증
# ==============================================================================


@pytest.mark.acceptance
class TestReportAPIEndpointRoutes:
    """AC-1, AC-4: 리포트 API 엔드포인트가 M3 라우터에 등록되어 있는지 검증."""

    def test_report_endpoint_registered(self) -> None:
        """GET /optimization/{optimization_run_id}/report 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [
            (r.path, list(r.methods))
            for r in router.routes
            if hasattr(r, "methods")
        ]
        report_routes = [
            (path, methods)
            for path, methods in routes
            if "report" in path
            and "{optimization_run_id}" in path
            and "GET" in methods
            and "download" not in path
        ]
        assert len(report_routes) > 0, (
            "GET /optimization/{id}/report 엔드포인트가 없음"
        )

    def test_download_endpoint_registered(self) -> None:
        """GET /optimization/{optimization_run_id}/report/download 엔드포인트가 등록되어 있다."""
        from app.api.v1.m3 import router

        routes = [
            (r.path, list(r.methods))
            for r in router.routes
            if hasattr(r, "methods")
        ]
        download_routes = [
            (path, methods)
            for path, methods in routes
            if "report/download" in path
            and "{optimization_run_id}" in path
            and "GET" in methods
        ]
        assert len(download_routes) > 0, (
            "GET /optimization/{id}/report/download 엔드포인트가 없음"
        )

    def test_report_endpoints_in_v1_router(self) -> None:
        """리포트 엔드포인트가 v1_router에 등록되어 있다."""
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        report_routes = [p for p in route_paths if "/m3/optimization" in p and "report" in p]
        assert len(report_routes) > 0, (
            "리포트 라우트가 v1_router에 등록되지 않음"
        )


# ==============================================================================
# AC-1, AC-2, AC-3: 리포트 조회 API 검증 (TestClient)
# ==============================================================================


@pytest.mark.acceptance
class TestGetOptimizationReportAPI:
    """AC-1, AC-2, AC-3: GET /api/v1/m3/optimization/{id}/report 검증."""

    def test_completed_run_returns_200(self, client) -> None:
        """완료된 최적화 실행의 리포트를 조회하면 200을 반환한다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "completed"
        mock_record.total_trials = 10
        mock_record.best_trial_id = 3
        mock_record.improvement_rate = 12.5
        mock_record.best_config = {
            "node_lines": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "top_k": 10}],
                }
            ]
        }
        mock_record.weak_points = [{"area": "retrieval"}]
        mock_record.artifact_path = "s3://path"
        mock_record.started_at = "2026-03-01T10:00:00"
        mock_record.completed_at = "2026-03-01T11:00:00"

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        assert resp.status_code == 200

        body = resp.json()
        assert body["status"] == "success"
        assert body["data"] is not None
        assert body["data"]["optimization_run_id"] == str(run_id)
        assert body["data"]["total_trials"] == 10
        assert body["data"]["best_trial_id"] == 3
        assert body["data"]["improvement_rate"] == 12.5

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_api_response_format(self, client) -> None:
        """리포트 응답이 APIResponse 형식을 따른다 (status, data, metadata 필드)."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "completed"
        mock_record.total_trials = 5
        mock_record.best_trial_id = 1
        mock_record.improvement_rate = 7.0
        mock_record.best_config = None
        mock_record.weak_points = None
        mock_record.artifact_path = None
        mock_record.started_at = None
        mock_record.completed_at = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        body = resp.json()
        assert "status" in body
        assert "data" in body

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_meets_improvement_target_in_response(self, client) -> None:
        """AC-3: 응답에 meets_improvement_target boolean이 포함된다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "completed"
        mock_record.total_trials = 10
        mock_record.best_trial_id = 3
        mock_record.improvement_rate = 12.5
        mock_record.best_config = None
        mock_record.weak_points = None
        mock_record.artifact_path = None
        mock_record.started_at = None
        mock_record.completed_at = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        body = resp.json()
        assert "meets_improvement_target" in body["data"]
        assert body["data"]["meets_improvement_target"] is True
        assert body["data"]["improvement_target_pct"] == 5.0

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_not_found_returns_404(self, client) -> None:
        """존재하지 않는 ID로 리포트를 조회하면 404를 반환한다."""
        from unittest.mock import AsyncMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        mock_session = create_autospec(AsyncSession, instance=True)
        mock_session.get = AsyncMock(return_value=None)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{uuid4()}/report")
        assert resp.status_code == 404

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_not_completed_returns_error(self, client) -> None:
        """미완료 상태(status='running') 레코드 조회 시 에러를 반환한다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "running"
        mock_record.total_trials = 0
        mock_record.best_trial_id = None
        mock_record.improvement_rate = None
        mock_record.best_config = None
        mock_record.weak_points = None
        mock_record.artifact_path = None
        mock_record.started_at = None
        mock_record.completed_at = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        assert resp.status_code in (400, 409)

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_invalid_uuid_returns_400(self, client) -> None:
        """유효하지 않은 UUID로 리포트를 조회하면 400을 반환한다."""
        resp = client.get("/api/v1/m3/optimization/not-a-valid-uuid/report")
        assert resp.status_code == 400

    def test_datetime_object_conversion(self, client) -> None:
        """M-2: started_at/completed_at이 datetime 객체일 때 isoformat 변환이 동작한다."""
        from datetime import datetime
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "completed"
        mock_record.total_trials = 5
        mock_record.best_trial_id = 1
        mock_record.improvement_rate = 7.0
        mock_record.best_config = None
        mock_record.weak_points = None
        mock_record.artifact_path = None
        mock_record.started_at = datetime(2026, 3, 1, 10, 0, 0)
        mock_record.completed_at = datetime(2026, 3, 1, 11, 30, 0)

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        assert resp.status_code == 200
        body = resp.json()
        assert body["data"]["started_at"] == "2026-03-01T10:00:00"
        assert body["data"]["completed_at"] == "2026-03-01T11:30:00"

        client.app.dependency_overrides.pop(get_db_session, None)

    def test_node_configs_in_response(self, client) -> None:
        """AC-1: 응답에 node_configs가 포함된다."""
        from unittest.mock import AsyncMock, MagicMock, create_autospec
        from uuid import uuid4

        from sqlalchemy.ext.asyncio import AsyncSession

        from app.dependencies import get_db_session

        run_id = uuid4()
        mock_session = create_autospec(AsyncSession, instance=True)
        mock_record = MagicMock()
        mock_record.id = run_id
        mock_record.experiment_id = uuid4()
        mock_record.evaluation_run_id = uuid4()
        mock_record.status = "completed"
        mock_record.total_trials = 10
        mock_record.best_trial_id = 3
        mock_record.improvement_rate = 12.5
        mock_record.best_config = {
            "node_lines": [
                {
                    "node_type": "retrieval",
                    "modules": [{"module_type": "bm25", "top_k": 10}],
                }
            ]
        }
        mock_record.weak_points = None
        mock_record.artifact_path = None
        mock_record.started_at = None
        mock_record.completed_at = None

        mock_session.get = AsyncMock(return_value=mock_record)

        async def override_session():
            yield mock_session

        client.app.dependency_overrides[get_db_session] = override_session

        resp = client.get(f"/api/v1/m3/optimization/{run_id}/report")
        body = resp.json()
        assert "node_configs" in body["data"]
        assert isinstance(body["data"]["node_configs"], list)
        assert len(body["data"]["node_configs"]) == 1
        assert body["data"]["node_configs"][0]["node_type"] == "retrieval"
        assert body["data"]["node_configs"][0]["module_type"] == "bm25"

        client.app.dependency_overrides.pop(get_db_session, None)
