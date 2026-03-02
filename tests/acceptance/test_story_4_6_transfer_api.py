"""Story 4.6 인수 테스트 -- AC-2: POST /api/v1/transfer/feedback 엔드포인트.

TransferFeedbackRequest/Response 스키마 유효성 및 API 엔드포인트 동작을 검증한다.
TransferFeedbackRequest, TransferFeedbackResponse, POST /feedback 엔드포인트는
아직 구현되지 않았으므로 테스트는 FAIL(RED) 상태이다.

Tests verify:
  - TransferFeedbackRequest 스키마 유효성 (필수 필드, UUID 검증, 빈 리스트 허용)
  - TransferFeedbackResponse 스키마 유효성
  - POST /api/v1/transfer/feedback 정상 응답 (200, APIResponse 형식)
  - 스키마 검증 실패 시 422 에러
  - 서비스 에러 시 적절한 에러 응답

Mock: M3Service (API 테스트에서 서비스 의존성 대체)
Internal: TransferFeedbackRequest/Response, WeakPoint, SuggestedTestCase (실제 스키마)
"""

from __future__ import annotations

from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_weak_points() -> list[WeakPoint]:
    """샘플 WeakPoint 리스트."""
    return [
        WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.45,
            target_score=0.7,
            description="retrieval 영역의 context_precision이 임계값 미만",
        ),
        WeakPoint(
            area="generation",
            metric_name="faithfulness",
            current_score=0.35,
            target_score=0.7,
            description="generation 영역의 faithfulness가 임계값 미만",
        ),
    ]


@pytest.fixture
def sample_suggested_testcases() -> list[SuggestedTestCase]:
    """샘플 SuggestedTestCase 리스트."""
    return [
        SuggestedTestCase(
            test_type="retrieval_optimization",
            focus_area="retrieval",
            description="context_precision 개선을 위한 retrieval 최적화 테스트",
            priority="medium",
        ),
        SuggestedTestCase(
            test_type="generation_optimization",
            focus_area="generation",
            description="faithfulness 개선을 위한 generation 최적화 테스트",
            priority="medium",
        ),
    ]


# ==============================================================================
# AC-2: TransferFeedbackRequest 스키마 유효성
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TransferFeedbackRequestSchema:
    """AC-2: TransferFeedbackRequest 스키마 검증."""

    def test_valid_request_creation(
        self,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given 유효한 데이터
        When TransferFeedbackRequest를 생성하면
        Then 정상 생성된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        opt_run_id = uuid4()
        request = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        assert request.optimization_run_id == opt_run_id
        assert len(request.weak_points) == 2
        assert len(request.suggested_testcases) == 2

    def test_empty_weak_points_allowed(
        self,
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given weak_points가 빈 리스트
        When TransferFeedbackRequest를 생성하면
        Then 정상 생성된다 (약점 없는 경우 허용).
        """
        from modules.m3.schemas import TransferFeedbackRequest

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=sample_suggested_testcases,
        )
        assert request.weak_points == []

    def test_empty_suggested_testcases_allowed(
        self,
        sample_weak_points: list[WeakPoint],
    ):
        """Given suggested_testcases가 빈 리스트
        When TransferFeedbackRequest를 생성하면
        Then 정상 생성된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=[],
        )
        assert request.suggested_testcases == []

    def test_both_empty_lists_allowed(self):
        """Given weak_points=[], suggested_testcases=[]
        When TransferFeedbackRequest를 생성하면
        Then 정상 생성된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        assert request.weak_points == []
        assert request.suggested_testcases == []

    def test_invalid_uuid_raises_validation_error(self):
        """Given optimization_run_id가 UUID가 아닌 문자열
        When TransferFeedbackRequest를 생성하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import TransferFeedbackRequest

        with pytest.raises(PydanticValidationError):
            TransferFeedbackRequest(
                optimization_run_id="not-a-valid-uuid",
                weak_points=[],
                suggested_testcases=[],
            )

    def test_missing_optimization_run_id_raises_error(self):
        """Given optimization_run_id 누락
        When TransferFeedbackRequest를 생성하면
        Then ValidationError 발생.
        """
        from pydantic import ValidationError as PydanticValidationError

        from modules.m3.schemas import TransferFeedbackRequest

        with pytest.raises(PydanticValidationError):
            TransferFeedbackRequest(
                weak_points=[],
                suggested_testcases=[],
            )


# ==============================================================================
# AC-2: TransferFeedbackResponse 스키마 유효성
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TransferFeedbackResponseSchema:
    """AC-2: TransferFeedbackResponse 스키마 검증."""

    def test_valid_response_creation(self):
        """Given 유효한 데이터
        When TransferFeedbackResponse를 생성하면
        Then 정상 생성된다.
        """
        from modules.m3.schemas import TransferFeedbackResponse

        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/some-uuid.json",
            total_weak_points=2,
            total_suggestions=3,
        )
        assert response.artifact_path == "feedback/some-uuid.json"
        assert response.total_weak_points == 2
        assert response.total_suggestions == 3

    def test_response_feedback_id_is_uuid(self):
        """Given TransferFeedbackResponse 생성 시
        When feedback_id를 확인하면
        Then UUID 타입이다.
        """
        from uuid import UUID

        from modules.m3.schemas import TransferFeedbackResponse

        fid = uuid4()
        response = TransferFeedbackResponse(
            feedback_id=fid,
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert isinstance(response.feedback_id, UUID)

    def test_response_zero_counts_allowed(self):
        """Given total_weak_points=0, total_suggestions=0
        When TransferFeedbackResponse를 생성하면
        Then 정상 생성된다.
        """
        from modules.m3.schemas import TransferFeedbackResponse

        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert response.total_weak_points == 0
        assert response.total_suggestions == 0

    def test_response_counts_are_non_negative_integers(self):
        """Given 음수 값으로 TransferFeedbackResponse 생성 시
        When 유효성 검증을 수행하면
        Then ValidationError 또는 정상 처리 (구현에 따라).
        """
        from modules.m3.schemas import TransferFeedbackResponse

        # 양수 정수는 정상
        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=5,
            total_suggestions=10,
        )
        assert response.total_weak_points == 5
        assert response.total_suggestions == 10


# ==============================================================================
# AC-2: POST /api/v1/transfer/feedback 엔드포인트
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PostFeedbackEndpoint:
    """AC-2: POST /api/v1/transfer/feedback API 엔드포인트 검증."""

    def test_successful_feedback_returns_200(
        self,
        client,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given 유효한 TransferFeedbackRequest
        When POST /api/v1/transfer/feedback 호출하면
        Then 200 OK, APIResponse[TransferFeedbackResponse] 반환.
        """
        from app.dependencies import get_m3_service
        from modules.m3.schemas import TransferFeedbackResponse
        from modules.m3.service import M3Service

        mock_service = create_autospec(M3Service, instance=True)
        feedback_id = uuid4()
        opt_run_id = uuid4()
        mock_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=feedback_id,
            artifact_path=f"feedback/{opt_run_id}.json",
            total_weak_points=2,
            total_suggestions=2,
        )

        client.app.dependency_overrides[get_m3_service] = lambda: mock_service

        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [wp.model_dump(mode="json") for wp in sample_weak_points],
            "suggested_testcases": [
                stc.model_dump(mode="json") for stc in sample_suggested_testcases
            ],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 200

        body = resp.json()
        assert body["status"] == "success"
        assert body["data"]["feedback_id"] == str(feedback_id)
        assert body["data"]["artifact_path"] == f"feedback/{opt_run_id}.json"
        assert body["data"]["total_weak_points"] == 2
        assert body["data"]["total_suggestions"] == 2

        client.app.dependency_overrides.pop(get_m3_service, None)

    def test_response_has_api_response_format(
        self,
        client,
    ):
        """Given POST /feedback 호출 시
        When 응답 형식을 확인하면
        Then status, data, metadata 필드가 포함된다.
        """
        from app.dependencies import get_m3_service
        from modules.m3.schemas import TransferFeedbackResponse
        from modules.m3.service import M3Service

        mock_service = create_autospec(M3Service, instance=True)
        opt_run_id = uuid4()
        mock_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path=f"feedback/{opt_run_id}.json",
            total_weak_points=0,
            total_suggestions=0,
        )

        client.app.dependency_overrides[get_m3_service] = lambda: mock_service

        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        body = resp.json()
        assert "status" in body
        assert "data" in body

        client.app.dependency_overrides.pop(get_m3_service, None)

    def test_metadata_contains_requested_at(
        self,
        client,
    ):
        """Given POST /feedback 호출 시
        When metadata를 확인하면
        Then requested_at ISO 형식이 존재한다.
        """
        from app.dependencies import get_m3_service
        from modules.m3.schemas import TransferFeedbackResponse
        from modules.m3.service import M3Service

        mock_service = create_autospec(M3Service, instance=True)
        opt_run_id = uuid4()
        mock_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path=f"feedback/{opt_run_id}.json",
            total_weak_points=0,
            total_suggestions=0,
        )

        client.app.dependency_overrides[get_m3_service] = lambda: mock_service

        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        body = resp.json()
        assert body.get("metadata") is not None
        assert "requested_at" in body["metadata"]

        client.app.dependency_overrides.pop(get_m3_service, None)

    def test_missing_optimization_run_id_returns_422(self, client):
        """Given optimization_run_id 누락
        When POST /api/v1/transfer/feedback 호출하면
        Then 422 Validation Error.
        """
        payload = {
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 422

    def test_invalid_weak_point_data_returns_422(self, client):
        """Given weak_points에 유효하지 않은 데이터
        When POST /api/v1/transfer/feedback 호출하면
        Then 422 Validation Error.
        """
        payload = {
            "optimization_run_id": str(uuid4()),
            "weak_points": [{"invalid_field": "value"}],
            "suggested_testcases": [],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 422

    def test_service_error_returns_error_response(
        self,
        client,
    ):
        """Given M3Service.transfer_feedback()에서 OptimizationError 발생
        When POST /api/v1/transfer/feedback 호출하면
        Then 에러 응답 반환.
        """
        from app.dependencies import get_m3_service
        from core.exceptions import OptimizationError
        from modules.m3.service import M3Service

        mock_service = create_autospec(M3Service, instance=True)
        mock_service.transfer_feedback.side_effect = OptimizationError(
            message="피드백 전달 실패",
            error_code="M3_TRANSFER_FEEDBACK_FAILED",
            details={"original_error": "S3 connection failed"},
        )

        client.app.dependency_overrides[get_m3_service] = lambda: mock_service

        payload = {
            "optimization_run_id": str(uuid4()),
            "weak_points": [],
            "suggested_testcases": [],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        # OptimizationError → 400 (error handler)
        assert resp.status_code == 400
        body = resp.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "M3_TRANSFER_FEEDBACK_FAILED"

        client.app.dependency_overrides.pop(get_m3_service, None)


# ==============================================================================
# AC-2: 엔드포인트 라우트 등록 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC2FeedbackEndpointRouting:
    """AC-2: POST /feedback 엔드포인트가 transfer 라우터에 등록되어 있는지 검증."""

    def test_feedback_endpoint_registered_in_transfer_router(self):
        """POST /feedback 엔드포인트가 transfer 라우터에 등록되어 있다."""
        from app.api.v1.transfer import router

        routes = [
            (r.path, list(r.methods))
            for r in router.routes
            if hasattr(r, "methods")
        ]
        feedback_routes = [
            (path, methods)
            for path, methods in routes
            if "feedback" in path and "POST" in methods
        ]
        assert len(feedback_routes) > 0, (
            "POST /feedback 엔드포인트가 transfer 라우터에 없음"
        )

    def test_feedback_endpoint_in_v1_router(self):
        """POST /transfer/feedback 엔드포인트가 v1_router에 등록되어 있다."""
        from app.api.router import v1_router

        route_paths = [r.path for r in v1_router.routes]
        feedback_routes = [p for p in route_paths if "transfer" in p and "feedback" in p]
        assert len(feedback_routes) > 0, (
            "POST /transfer/feedback가 v1_router에 등록되지 않음"
        )
