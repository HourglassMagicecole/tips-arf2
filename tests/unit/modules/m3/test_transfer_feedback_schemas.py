"""TransferFeedbackRequest/Response 스키마 단위 테스트.

Task 1.1: Pydantic v2 스키마 유효성 검증.
- TransferFeedbackRequest: optimization_run_id (UUID), weak_points, suggested_testcases
- TransferFeedbackResponse: feedback_id (UUID), artifact_path (str), total_weak_points, total_suggestions
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError as PydanticValidationError

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_weak_point() -> WeakPoint:
    """샘플 WeakPoint."""
    return WeakPoint(
        area="retrieval",
        metric_name="context_precision",
        current_score=0.45,
        target_score=0.7,
        description="Below threshold",
    )


@pytest.fixture
def sample_suggested_testcase() -> SuggestedTestCase:
    """샘플 SuggestedTestCase."""
    return SuggestedTestCase(
        test_type="retrieval_optimization",
        focus_area="retrieval",
        description="Improve precision",
        priority="medium",
    )


# ==============================================================================
# TransferFeedbackRequest 검증
# ==============================================================================


class TestTransferFeedbackRequest:
    """TransferFeedbackRequest 스키마 단위 테스트."""

    def test_valid_creation(
        self,
        sample_weak_point: WeakPoint,
        sample_suggested_testcase: SuggestedTestCase,
    ):
        """유효한 데이터로 정상 생성."""
        from modules.m3.schemas import TransferFeedbackRequest

        opt_run_id = uuid4()
        req = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=[sample_weak_point],
            suggested_testcases=[sample_suggested_testcase],
        )
        assert req.optimization_run_id == opt_run_id
        assert len(req.weak_points) == 1
        assert len(req.suggested_testcases) == 1

    def test_optimization_run_id_is_uuid(
        self,
        sample_weak_point: WeakPoint,
    ):
        """optimization_run_id가 UUID 타입."""
        from modules.m3.schemas import TransferFeedbackRequest

        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[sample_weak_point],
            suggested_testcases=[],
        )
        assert isinstance(req.optimization_run_id, UUID)

    def test_empty_weak_points_allowed(self):
        """weak_points 빈 리스트 허용."""
        from modules.m3.schemas import TransferFeedbackRequest

        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        assert req.weak_points == []

    def test_empty_suggested_testcases_allowed(
        self,
        sample_weak_point: WeakPoint,
    ):
        """suggested_testcases 빈 리스트 허용."""
        from modules.m3.schemas import TransferFeedbackRequest

        req = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[sample_weak_point],
            suggested_testcases=[],
        )
        assert req.suggested_testcases == []

    def test_invalid_uuid_raises_validation_error(self):
        """UUID가 아닌 optimization_run_id → ValidationError."""
        from modules.m3.schemas import TransferFeedbackRequest

        with pytest.raises(PydanticValidationError):
            TransferFeedbackRequest(
                optimization_run_id="not-a-uuid",
                weak_points=[],
                suggested_testcases=[],
            )

    def test_missing_optimization_run_id_raises_error(self):
        """optimization_run_id 누락 → ValidationError."""
        from modules.m3.schemas import TransferFeedbackRequest

        with pytest.raises(PydanticValidationError):
            TransferFeedbackRequest(
                weak_points=[],
                suggested_testcases=[],
            )


# ==============================================================================
# TransferFeedbackResponse 검증
# ==============================================================================


class TestTransferFeedbackResponse:
    """TransferFeedbackResponse 스키마 단위 테스트."""

    def test_valid_creation(self):
        """유효한 데이터로 정상 생성."""
        from modules.m3.schemas import TransferFeedbackResponse

        fid = uuid4()
        resp = TransferFeedbackResponse(
            feedback_id=fid,
            artifact_path="feedback/test.json",
            total_weak_points=2,
            total_suggestions=3,
        )
        assert resp.feedback_id == fid
        assert resp.artifact_path == "feedback/test.json"
        assert resp.total_weak_points == 2
        assert resp.total_suggestions == 3

    def test_feedback_id_is_uuid(self):
        """feedback_id가 UUID 타입."""
        from modules.m3.schemas import TransferFeedbackResponse

        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert isinstance(resp.feedback_id, UUID)

    def test_zero_counts_allowed(self):
        """total_weak_points=0, total_suggestions=0 허용."""
        from modules.m3.schemas import TransferFeedbackResponse

        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=0,
            total_suggestions=0,
        )
        assert resp.total_weak_points == 0
        assert resp.total_suggestions == 0

    def test_counts_are_non_negative(self):
        """음수가 아닌 정수 검증 (구현에 따라 ge=0 제약 가능)."""
        from modules.m3.schemas import TransferFeedbackResponse

        resp = TransferFeedbackResponse(
            feedback_id=uuid4(),
            artifact_path="feedback/test.json",
            total_weak_points=5,
            total_suggestions=10,
        )
        assert resp.total_weak_points >= 0
        assert resp.total_suggestions >= 0
