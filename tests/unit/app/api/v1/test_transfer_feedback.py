"""POST /api/v1/transfer/feedback 엔드포인트 단위 테스트.

Task 3.1: API 엔드포인트 RED 테스트.
- 정상 응답: 200, APIResponse[TransferFeedbackResponse]
- 스키마 검증 실패: 422
- 서비스 에러: OptimizationError → 400

Mock: M3Service (autospec=True)
Internal: TransferFeedbackRequest/Response (실제 스키마)
"""

from __future__ import annotations

from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from core.exceptions import OptimizationError
from modules.m3.schemas import TransferFeedbackResponse
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_m3_service() -> M3Service:
    """M3Service mock (autospec=True)."""
    return create_autospec(M3Service, instance=True)


@pytest.fixture
def feedback_client(client, mock_m3_service):
    """M3Service를 Mock으로 오버라이드한 TestClient."""
    from app.dependencies import get_m3_service

    client.app.dependency_overrides[get_m3_service] = lambda: mock_m3_service
    yield client
    client.app.dependency_overrides.pop(get_m3_service, None)


@pytest.fixture
def valid_payload():
    """유효한 요청 페이로드."""
    return {
        "optimization_run_id": str(uuid4()),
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


# ==============================================================================
# 정상 응답
# ==============================================================================


class TestPostFeedbackSuccess:
    """POST /api/v1/transfer/feedback 정상 응답."""

    def test_returns_200(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """200 OK 반환."""
        feedback_id = uuid4()
        mock_m3_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=feedback_id,
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=1,
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        assert resp.status_code == 200

    def test_returns_api_response_format(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """APIResponse 형식: status, data 필드 포함."""
        mock_m3_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=1,
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        body = resp.json()
        assert body["status"] == "success"
        assert "data" in body

    def test_data_contains_response_fields(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """data에 feedback_id, artifact_path, counts 포함."""
        feedback_id = uuid4()
        mock_m3_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=feedback_id,
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=1,
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        data = resp.json()["data"]
        assert data["feedback_id"] == str(feedback_id)
        assert data["artifact_path"] == "feedback/test.json"
        assert data["total_weak_points"] == 1
        assert data["total_suggestions"] == 1

    def test_metadata_has_requested_at(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """metadata에 requested_at ISO 형식 포함."""
        mock_m3_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        body = resp.json()
        assert body.get("metadata") is not None
        assert "requested_at" in body["metadata"]

    def test_service_called_once(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """M3Service.transfer_feedback()가 1회 호출된다."""
        mock_m3_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        mock_m3_service.transfer_feedback.assert_called_once()


# ==============================================================================
# 스키마 검증 실패
# ==============================================================================


class TestPostFeedbackValidationError:
    """스키마 검증 실패 시 422."""

    def test_missing_optimization_run_id_returns_422(self, feedback_client):
        """optimization_run_id 누락 → 422."""
        resp = feedback_client.post(
            "/api/v1/transfer/feedback",
            json={"weak_points": [], "suggested_testcases": []},
        )
        assert resp.status_code == 422

    def test_invalid_weak_point_data_returns_422(self, feedback_client):
        """weak_points에 유효하지 않은 데이터 → 422."""
        resp = feedback_client.post(
            "/api/v1/transfer/feedback",
            json={
                "optimization_run_id": str(uuid4()),
                "weak_points": [{"invalid_field": "value"}],
                "suggested_testcases": [],
            },
        )
        assert resp.status_code == 422


# ==============================================================================
# 서비스 에러
# ==============================================================================


class TestPostFeedbackServiceError:
    """서비스 에러 시 적절한 에러 응답."""

    def test_optimization_error_returns_400(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """OptimizationError → 400."""
        mock_m3_service.transfer_feedback.side_effect = OptimizationError(
            message="피드백 전달 실패",
            error_code="M3_TRANSFER_FEEDBACK_FAILED",
            details={"original_error": "S3 connection failed"},
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        assert resp.status_code == 400

    def test_optimization_error_has_error_response(
        self,
        feedback_client,
        mock_m3_service,
        valid_payload,
    ):
        """에러 응답에 error.code 포함."""
        mock_m3_service.transfer_feedback.side_effect = OptimizationError(
            message="피드백 전달 실패",
            error_code="M3_TRANSFER_FEEDBACK_FAILED",
            details={},
        )
        resp = feedback_client.post("/api/v1/transfer/feedback", json=valid_payload)
        body = resp.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "M3_TRANSFER_FEEDBACK_FAILED"
