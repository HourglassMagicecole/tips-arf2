"""DI 배선 통합 테스트 — POST /api/v1/transfer/feedback.

Task 4.1: 엔드포인트 → M3Service.transfer_feedback() → StorageAdapter.upload() 전체 체인 검증.

Mock: StorageAdapter, AutoRAGAdapter (dependency_overrides)
Internal: M3Service, M3Analyzer (실제 객체)
"""

from __future__ import annotations

from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from app.dependencies import get_m3_service
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from modules.m3.analyzer import M3Analyzer
from modules.m3.service import M3Service


@pytest.fixture
def di_client(client):
    """DI 배선 검증용 TestClient.

    실제 M3Service를 사용하되, StorageAdapter만 Mock으로 대체한다.
    """
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.upload.return_value = "feedback/test.json"
    mock_storage.default_bucket = "test-bucket"

    mock_autorag = create_autospec(AutoRAGAdapter, instance=True)
    analyzer = M3Analyzer(threshold=0.7)

    real_service = M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )

    client.app.dependency_overrides[get_m3_service] = lambda: real_service
    yield client, mock_storage
    client.app.dependency_overrides.pop(get_m3_service, None)


class TestTransferFeedbackDI:
    """DI 배선 통합 테스트."""

    def test_endpoint_routes_correctly(self, di_client):
        """POST /api/v1/transfer/feedback가 정상 라우팅된다."""
        test_client, _ = di_client
        payload = {
            "optimization_run_id": str(uuid4()),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = test_client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 200

    def test_full_chain_calls_storage_upload(self, di_client):
        """엔드포인트 → M3Service → StorageAdapter.upload() 체인이 동작한다."""
        test_client, mock_storage = di_client
        opt_run_id = uuid4()
        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [
                {
                    "area": "retrieval",
                    "metric_name": "context_precision",
                    "current_score": 0.45,
                    "target_score": 0.7,
                    "description": "Below threshold",
                },
            ],
            "suggested_testcases": [
                {
                    "test_type": "retrieval_optimization",
                    "focus_area": "retrieval",
                    "description": "Improve precision",
                    "priority": "medium",
                },
            ],
        }
        resp = test_client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 200

        # StorageAdapter.upload()가 호출되었는지 확인
        mock_storage.upload.assert_called_once()

        # 응답 데이터 확인
        body = resp.json()
        assert body["status"] == "success"
        assert body["data"]["total_weak_points"] == 1
        assert body["data"]["total_suggestions"] == 1

    def test_response_has_correct_artifact_path(self, di_client):
        """응답의 artifact_path가 feedback/{optimization_run_id}.json 형식이다."""
        test_client, _ = di_client
        opt_run_id = uuid4()
        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = test_client.post("/api/v1/transfer/feedback", json=payload)
        body = resp.json()
        assert body["data"]["artifact_path"] == f"feedback/{opt_run_id}.json"
