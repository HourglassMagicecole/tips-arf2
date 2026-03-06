"""Task 3 단위 테스트 — FeedbackMapper 매핑 로직 검증.

WeakPoint/SuggestedTestCase → GenerationRequest 매핑을 단위 테스트한다.
중복 area 합산, priority별 건수 조정을 검증한다.

Mock: 없음 (내부 모듈 간 테스트)
Internal: FeedbackMapper, WeakPoint, SuggestedTestCase, GenerationRequest
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import TestType
from modules.m1.feedback_mapper import FeedbackMapper
from modules.m1.schemas import FeedbackGenerationRequest


@pytest.fixture
def mapper() -> FeedbackMapper:
    return FeedbackMapper()


@pytest.fixture
def template_id():
    return uuid4()


@pytest.fixture
def seed_path() -> str:
    return "datasets/test/corpus.json"


class TestMapWeakPoints:
    """WeakPoint → GenerationRequest 매핑."""

    def test_retrieval_area(self, mapper, template_id, seed_path):
        """retrieval WeakPoint → domain='retrieval'."""
        wps = [
            WeakPoint(area="retrieval", metric_name="ctx_prec", current_score=0.4, target_score=0.7, description="t")
        ]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert len(result) == 1
        assert result[0].domain == "retrieval"
        assert result[0].test_type == TestType.TESTING

    def test_generation_area(self, mapper, template_id, seed_path):
        """generation WeakPoint → domain='generation'."""
        wps = [WeakPoint(area="generation", metric_name="faith", current_score=0.3, target_score=0.7, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert result[0].domain == "generation"

    def test_metric_name_in_description(self, mapper, template_id, seed_path):
        """metric_name이 domain_description에 포함."""
        wps = [
            WeakPoint(
                area="retrieval", metric_name="context_precision", current_score=0.4, target_score=0.7, description="t"
            )
        ]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert "context_precision" in result[0].domain_description

    def test_priority_high(self, mapper, template_id, seed_path):
        """current_score가 매우 낮으면 high → base*2."""
        wps = [WeakPoint(area="retrieval", metric_name="t", current_score=0.1, target_score=0.9, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert result[0].num_questions == 40

    def test_priority_medium(self, mapper, template_id, seed_path):
        """current_score가 중간이면 medium → base."""
        wps = [WeakPoint(area="retrieval", metric_name="t", current_score=0.5, target_score=0.7, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert result[0].num_questions == 20

    def test_priority_low(self, mapper, template_id, seed_path):
        """current_score가 높으면 low → max(base*0.5, 5)."""
        wps = [WeakPoint(area="retrieval", metric_name="t", current_score=0.65, target_score=0.7, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert result[0].num_questions == 10

    def test_priority_low_min_five(self, mapper, template_id, seed_path):
        """base 작을 때 low → min 5건."""
        wps = [WeakPoint(area="retrieval", metric_name="t", current_score=0.65, target_score=0.7, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 6)
        assert result[0].num_questions == 5

    def test_empty_returns_empty(self, mapper, template_id, seed_path):
        """빈 리스트 → 빈 결과."""
        result = mapper.map_weak_points([], template_id, seed_path, 20)
        assert result == []

    def test_template_id_and_seed_path(self, mapper, template_id, seed_path):
        """template_id, seed_data_path 전달 확인."""
        wps = [WeakPoint(area="retrieval", metric_name="t", current_score=0.4, target_score=0.7, description="t")]
        result = mapper.map_weak_points(wps, template_id, seed_path, 20)
        assert result[0].template_id == template_id
        assert result[0].seed_data_path == seed_path


class TestMapSuggestions:
    """SuggestedTestCase → GenerationRequest 매핑."""

    def test_retrieval_optimization(self, mapper, template_id, seed_path):
        """retrieval_optimization → TestType.TESTING, domain=focus_area."""
        stcs = [
            SuggestedTestCase(
                test_type="retrieval_optimization", focus_area="retrieval", description="test", priority="medium"
            )
        ]
        result = mapper.map_suggestions(stcs, template_id, seed_path, 20)
        assert result[0].test_type == TestType.TESTING
        assert result[0].domain == "retrieval"

    def test_generation_optimization(self, mapper, template_id, seed_path):
        """generation_optimization → TestType.TESTING."""
        stcs = [
            SuggestedTestCase(
                test_type="generation_optimization", focus_area="generation", description="test", priority="medium"
            )
        ]
        result = mapper.map_suggestions(stcs, template_id, seed_path, 20)
        assert result[0].test_type == TestType.TESTING
        assert result[0].domain == "generation"

    def test_description_in_domain_description(self, mapper, template_id, seed_path):
        """description이 domain_description에 포함."""
        stcs = [
            SuggestedTestCase(
                test_type="retrieval_optimization", focus_area="retrieval", description="custom desc", priority="medium"
            )
        ]
        result = mapper.map_suggestions(stcs, template_id, seed_path, 20)
        assert "custom desc" in result[0].domain_description

    def test_priority_high(self, mapper, template_id, seed_path):
        """high → base*2."""
        stcs = [
            SuggestedTestCase(
                test_type="retrieval_optimization", focus_area="retrieval", description="t", priority="high"
            )
        ]
        result = mapper.map_suggestions(stcs, template_id, seed_path, 20)
        assert result[0].num_questions == 40

    def test_empty_returns_empty(self, mapper, template_id, seed_path):
        """빈 리스트 → 빈 결과."""
        result = mapper.map_suggestions([], template_id, seed_path, 20)
        assert result == []


class TestMapAll:
    """map_all 통합 매핑 + 중복 제거."""

    def test_combines_both(self, mapper, template_id, seed_path):
        """weak_points + suggestions 모두 처리."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(area="retrieval", metric_name="t", current_score=0.4, target_score=0.7, description="t"),
            ],
            suggested_testcases=[
                SuggestedTestCase(
                    test_type="generation_optimization", focus_area="generation", description="t", priority="medium"
                ),
            ],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path=seed_path,
            base_num_questions=20,
        )
        result = mapper.map_all(req)
        assert len(result) == 2  # retrieval + generation

    def test_empty_both_returns_empty(self, mapper, template_id, seed_path):
        """둘 다 빈 리스트이면 빈 결과."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path=seed_path,
        )
        result = mapper.map_all(req)
        assert result == []

    def test_deduplicates_same_area(self, mapper, template_id, seed_path):
        """같은 area WeakPoint 2개 → 합산하여 1개."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="retrieval", metric_name="ctx_prec", current_score=0.4, target_score=0.7, description="w1"
                ),
                WeakPoint(
                    area="retrieval", metric_name="ctx_recall", current_score=0.5, target_score=0.8, description="w2"
                ),
            ],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path=seed_path,
            base_num_questions=20,
        )
        result = mapper.map_all(req)
        retrieval_reqs = [r for r in result if r.domain == "retrieval"]
        assert len(retrieval_reqs) == 1

    def test_deduplicates_across_wp_and_suggestion(self, mapper, template_id, seed_path):
        """WeakPoint와 SuggestedTestCase에서 같은 area → 중복 방지."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(area="retrieval", metric_name="t", current_score=0.4, target_score=0.7, description="wp"),
            ],
            suggested_testcases=[
                SuggestedTestCase(
                    test_type="retrieval_optimization", focus_area="retrieval", description="sg", priority="medium"
                ),
            ],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path=seed_path,
            base_num_questions=20,
        )
        result = mapper.map_all(req)
        retrieval_reqs = [r for r in result if r.domain == "retrieval"]
        assert len(retrieval_reqs) == 1

    def test_merged_num_questions_sum(self, mapper, template_id, seed_path):
        """같은 area 합산 시 num_questions가 합산."""
        req = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="retrieval", metric_name="ctx_prec", current_score=0.5, target_score=0.7, description="w1"
                ),  # medium → 20
            ],
            suggested_testcases=[
                SuggestedTestCase(
                    test_type="retrieval_optimization", focus_area="retrieval", description="sg", priority="high"
                ),  # high → 40
            ],
            experiment_id=uuid4(),
            template_id=template_id,
            seed_data_path=seed_path,
            base_num_questions=20,
        )
        result = mapper.map_all(req)
        retrieval_req = [r for r in result if r.domain == "retrieval"][0]
        # 합산: 20 + 40 = 60
        assert retrieval_req.num_questions == 60
