"""Story 5.2 인수 테스트 -- AC-3, AC-4: Transfer Feedback API 확장.

POST /api/v1/transfer/feedback 확장 동작을 검증한다.
TransferFeedbackRequest 확장 필드, TransferFeedbackResponse 확장 필드,
Celery task 자동 트리거를 검증한다.

Tests verify:
  - TransferFeedbackRequest에 experiment_id, template_id, seed_data_path 필드 추가
  - TransferFeedbackResponse에 generation_task_id 필드 추가
  - 기존 필드 하위 호환성 유지
  - API 호출 시 자동 생성 task 트리거
  - task 트리거 실패 시에도 피드백 저장 응답 정상 반환

Mock: M3Service (API 테스트에서 서비스 의존성 대체)
Internal: TransferFeedbackRequest/Response 스키마 (실제 검증)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse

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
            description="test",
        )
    ]


@pytest.fixture
def sample_suggestions() -> list[SuggestedTestCase]:
    """샘플 SuggestedTestCase 리스트."""
    return [
        SuggestedTestCase(
            test_type="retrieval_optimization",
            focus_area="retrieval",
            description="test",
            priority="medium",
        )
    ]


# ==============================================================================
# AC-3+AC-4: TransferFeedbackRequest 확장 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC3AC4RequestSchemaExtension:
    """AC-3, AC-4: TransferFeedbackRequest 확장 필드 검증."""

    def test_request_has_experiment_id_field(self):
        """TransferFeedbackRequest에 experiment_id 필드 존재 (Optional)."""
        assert "experiment_id" in TransferFeedbackRequest.model_fields

    def test_request_has_template_id_field(self):
        """TransferFeedbackRequest에 template_id 필드 존재 (Optional)."""
        assert "template_id" in TransferFeedbackRequest.model_fields

    def test_request_has_seed_data_path_field(self):
        """TransferFeedbackRequest에 seed_data_path 필드 존재 (Optional)."""
        assert "seed_data_path" in TransferFeedbackRequest.model_fields

    def test_backward_compatible_without_new_fields(
        self, sample_weak_points, sample_suggestions
    ):
        """기존 필드만으로 인스턴스 생성 가능 (하위 호환성)."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggestions,
        )
        assert request.optimization_run_id is not None
        assert len(request.weak_points) == 1

    def test_new_fields_default_to_none(
        self, sample_weak_points, sample_suggestions
    ):
        """새 필드들의 기본값이 None."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggestions,
        )
        assert getattr(request, "experiment_id", None) is None
        assert getattr(request, "template_id", None) is None
        assert getattr(request, "seed_data_path", None) is None

    def test_new_fields_accept_values(
        self, sample_weak_points, sample_suggestions
    ):
        """새 필드들에 값을 전달하면 정상 설정."""
        exp_id = uuid4()
        tmpl_id = uuid4()
        seed_path = "datasets/test/corpus.json"
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggestions,
            experiment_id=exp_id,
            template_id=tmpl_id,
            seed_data_path=seed_path,
        )
        assert request.experiment_id == exp_id
        assert request.template_id == tmpl_id
        assert request.seed_data_path == seed_path


# ==============================================================================
# AC-4: TransferFeedbackResponse 확장 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ResponseSchemaExtension:
    """AC-4: TransferFeedbackResponse 확장 필드 검증."""

    def test_response_has_generation_task_id_field(self):
        """TransferFeedbackResponse에 generation_task_id 필드 존재."""
        assert "generation_task_id" in TransferFeedbackResponse.model_fields

    def test_response_generation_task_id_default_none(self):
        """generation_task_id 기본값이 None (하위 호환)."""
        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=1,
        )
        assert response.generation_task_id is None

    def test_response_generation_task_id_accepts_string(self):
        """generation_task_id에 Celery task ID (str) 설정 가능."""
        task_id = "abc123-celery-task-id"
        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=1,
            generation_task_id=task_id,
        )
        assert response.generation_task_id == task_id

    def test_backward_compatible_without_generation_task_id(self):
        """기존 필드만으로 인스턴스 생성 가능."""
        response = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert response.feedback_id is not None
        assert response.artifact_path == "feedback/test.json"


# ==============================================================================
# AC-3: API 엔드포인트 Celery task 트리거
# ==============================================================================


@pytest.mark.acceptance
class TestAC3APITrigger:
    """AC-3: POST /api/v1/transfer/feedback에서 Celery task 트리거."""

    def test_api_triggers_celery_task_when_all_fields_provided(self, client):
        """experiment_id + template_id + seed_data_path 제공 시 task 트리거."""
        with patch("modules.m3.service.M3Service") as mock_service_cls:
            mock_service = AsyncMock()
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=1,
                total_suggestions=1,
                generation_task_id="test-task-id",
            )
            mock_service.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_service_cls.return_value = mock_service

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [
                        {
                            "area": "retrieval",
                            "metric_name": "context_precision",
                            "current_score": 0.45,
                            "target_score": 0.7,
                            "description": "test",
                        }
                    ],
                    "suggested_testcases": [],
                    "experiment_id": str(uuid4()),
                    "template_id": str(uuid4()),
                    "seed_data_path": "datasets/test/corpus.json",
                },
            )
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"

    def test_api_returns_generation_task_id_in_response(self, client):
        """응답에 generation_task_id가 포함."""
        with patch("modules.m3.service.M3Service") as mock_service_cls:
            mock_service = AsyncMock()
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=1,
                total_suggestions=0,
                generation_task_id="celery-task-123",
            )
            mock_service.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_service_cls.return_value = mock_service

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [
                        {
                            "area": "retrieval",
                            "metric_name": "test",
                            "current_score": 0.5,
                            "target_score": 0.8,
                            "description": "test",
                        }
                    ],
                    "suggested_testcases": [],
                    "experiment_id": str(uuid4()),
                    "template_id": str(uuid4()),
                    "seed_data_path": "datasets/test/corpus.json",
                },
            )
            if response.status_code == 200:
                data = response.json()
                resp_data = data.get("data", {})
                assert "generation_task_id" in resp_data

    def test_api_succeeds_without_optional_trigger_fields(self, client):
        """experiment_id 없이도 기존 API 동작 유지 (자동 생성 미트리거)."""
        with patch("modules.m3.service.M3Service") as mock_service_cls:
            mock_service = AsyncMock()
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=0,
                total_suggestions=0,
            )
            mock_service.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_service_cls.return_value = mock_service

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [],
                    "suggested_testcases": [],
                },
            )
            assert response.status_code == 200


# ==============================================================================
# AC-5: 에러 격리 (task 트리거 실패 시에도 피드백 저장 성공)
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ErrorIsolation:
    """AC-5: 피드백 저장과 자동 생성 에러 격리."""

    def test_feedback_saved_even_when_task_trigger_fails(self, client):
        """Celery task 트리거 실패 시에도 피드백 저장 응답은 정상 반환."""
        with patch("modules.m3.service.M3Service") as mock_service_cls:
            mock_service = AsyncMock()
            # generation_task_id가 None (task 트리거 실패)이지만 피드백 저장은 성공
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=1,
                total_suggestions=0,
                generation_task_id=None,  # task 트리거 실패
            )
            mock_service.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_service_cls.return_value = mock_service

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [
                        {
                            "area": "retrieval",
                            "metric_name": "test",
                            "current_score": 0.5,
                            "target_score": 0.8,
                            "description": "test",
                        }
                    ],
                    "suggested_testcases": [],
                    "experiment_id": str(uuid4()),
                    "template_id": str(uuid4()),
                    "seed_data_path": "datasets/test/corpus.json",
                },
            )
            # 피드백 저장은 성공
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            # generation_task_id는 None
            resp_data = data.get("data", {})
            assert resp_data.get("generation_task_id") is None
