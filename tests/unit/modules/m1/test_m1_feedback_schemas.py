"""Task 1 단위 테스트 — FeedbackGenerationRequest/Response 스키마 검증.

Pydantic v2 모델의 필드 유효성, 기본값, 범위 제약을 검증한다.

Mock: 없음 (스키마 유효성 검증)
Internal: FeedbackGenerationRequest, FeedbackGenerationResponse
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m1.schemas import FeedbackGenerationRequest, FeedbackGenerationResponse


class TestFeedbackGenerationRequest:
    """FeedbackGenerationRequest 스키마 검증."""

    def test_valid_request_minimal(self):
        """필수 필드만으로 인스턴스 생성."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
        )
        assert req.weak_points == []
        assert req.suggested_testcases == []
        assert req.base_num_questions == 20

    def test_valid_request_full(self):
        """모든 필드를 설정한 인스턴스 생성."""
        wp = WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.4,
            target_score=0.7,
            description="test",
        )
        stc = SuggestedTestCase(
            test_type="retrieval_optimization",
            focus_area="retrieval",
            description="test",
            priority="medium",
        )
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[wp],
            suggested_testcases=[stc],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=30,
        )
        assert len(req.weak_points) == 1
        assert len(req.suggested_testcases) == 1
        assert req.base_num_questions == 30

    def test_base_num_questions_default_20(self):
        """base_num_questions 기본값은 20."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
        )
        assert req.base_num_questions == 20

    def test_base_num_questions_min_1(self):
        """base_num_questions 최솟값은 1."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                optimization_run_id=uuid4(),
                experiment_id=uuid4(),
                template_id=uuid4(),
                seed_data_path="datasets/test/corpus.json",
                base_num_questions=0,
            )

    def test_base_num_questions_max_500(self):
        """base_num_questions 최댓값은 500."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                optimization_run_id=uuid4(),
                experiment_id=uuid4(),
                template_id=uuid4(),
                seed_data_path="datasets/test/corpus.json",
                base_num_questions=501,
            )

    def test_missing_optimization_run_id_raises(self):
        """optimization_run_id 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                experiment_id=uuid4(),
                template_id=uuid4(),
                seed_data_path="datasets/test/corpus.json",
            )

    def test_missing_experiment_id_raises(self):
        """experiment_id 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                optimization_run_id=uuid4(),
                template_id=uuid4(),
                seed_data_path="datasets/test/corpus.json",
            )

    def test_missing_template_id_raises(self):
        """template_id 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                optimization_run_id=uuid4(),
                experiment_id=uuid4(),
                seed_data_path="datasets/test/corpus.json",
            )

    def test_missing_seed_data_path_raises(self):
        """seed_data_path 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationRequest(
                optimization_run_id=uuid4(),
                experiment_id=uuid4(),
                template_id=uuid4(),
            )


class TestFeedbackGenerationResponse:
    """FeedbackGenerationResponse 스키마 검증."""

    def test_valid_response(self):
        """정상 응답 인스턴스 생성."""
        resp = FeedbackGenerationResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/test.json",
            total_generated=10,
            generation_sources=["weak_point: retrieval (20건)"],
        )
        assert resp.total_generated == 10
        assert len(resp.generation_sources) == 1

    def test_response_empty_sources(self):
        """빈 generation_sources 허용."""
        resp = FeedbackGenerationResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/test.json",
            total_generated=0,
            generation_sources=[],
        )
        assert resp.generation_sources == []
        assert resp.total_generated == 0

    def test_response_requires_suite_id(self):
        """suite_id 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationResponse(
                artifact_path="test-suites/test.json",
                total_generated=10,
                generation_sources=[],
            )

    def test_response_requires_artifact_path(self):
        """artifact_path 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            FeedbackGenerationResponse(
                suite_id=uuid4(),
                total_generated=10,
                generation_sources=[],
            )
