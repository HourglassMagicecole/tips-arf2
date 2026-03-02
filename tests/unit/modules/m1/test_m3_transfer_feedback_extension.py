"""Task 2 단위 테스트 — TransferFeedbackResponse/Request 확장 필드 검증.

Mock: 없음 (스키마 유효성 검증)
Internal: TransferFeedbackRequest, TransferFeedbackResponse
"""

from __future__ import annotations

from uuid import uuid4

from core.schemas.optimization_result import WeakPoint
from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse


class TestTransferFeedbackResponseExtension:
    """TransferFeedbackResponse 확장 필드 검증."""

    def test_generation_task_id_default_none(self):
        """generation_task_id 기본값은 None."""
        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=0,
        )
        assert resp.generation_task_id is None

    def test_generation_task_id_accepts_string(self):
        """generation_task_id에 문자열 설정 가능."""
        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=1,
            total_suggestions=0,
            generation_task_id="celery-task-id-123",
        )
        assert resp.generation_task_id == "celery-task-id-123"

    def test_backward_compatible(self):
        """기존 필드만으로 인스턴스 생성 가능 (하위 호환)."""
        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert resp.feedback_id is not None
        assert resp.artifact_path == "feedback/test.json"


class TestTransferFeedbackRequestExtension:
    """TransferFeedbackRequest 확장 필드 검증."""

    def test_new_fields_default_none(self):
        """새 필드들 기본값 None (하위 호환)."""
        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
        )
        assert req.experiment_id is None
        assert req.template_id is None
        assert req.seed_data_path is None

    def test_new_fields_accept_values(self):
        """새 필드에 값 설정 가능."""
        exp_id = uuid4()
        tmpl_id = uuid4()
        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            experiment_id=exp_id,
            template_id=tmpl_id,
            seed_data_path="datasets/test/corpus.json",
        )
        assert req.experiment_id == exp_id
        assert req.template_id == tmpl_id
        assert req.seed_data_path == "datasets/test/corpus.json"

    def test_backward_compatible_without_new_fields(self):
        """기존 필드만으로 인스턴스 생성 가능."""
        wp = WeakPoint(
            area="retrieval",
            metric_name="test",
            current_score=0.5,
            target_score=0.8,
            description="test",
        )
        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[wp],
        )
        assert len(req.weak_points) == 1
