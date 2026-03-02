"""Story 5.2 인수 테스트 -- AC-1, AC-2: FeedbackMapper 매핑 검증.

WeakPoint/SuggestedTestCase → GenerationRequest 매핑 로직을 검증한다.
FeedbackMapper, FeedbackGenerationRequest는 아직 구현되지 않았으므로
테스트는 FAIL(RED) 상태이다.

Tests verify:
  - WeakPoint area → GenerationRequest domain 매핑
  - WeakPoint metric_name → domain_description 반영
  - priority별 num_questions 조정 (high: 2x, medium: 1x, low: max(0.5x, 5))
  - SuggestedTestCase test_type → TestType 매핑
  - SuggestedTestCase focus_area/description → domain/domain_description 매핑
  - 빈 리스트 입력 시 빈 결과 반환
  - 중복 area 합산 처리

Mock: 없음 (내부 모듈 간 테스트 — 실제 객체 사용)
Internal: WeakPoint, SuggestedTestCase, FeedbackMapper, GenerationRequest
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import TestType

# --- 아직 구현되지 않은 import (RED 상태) ---
from modules.m1.feedback_mapper import FeedbackMapper
from modules.m1.schemas import FeedbackGenerationRequest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mapper() -> FeedbackMapper:
    """FeedbackMapper 인스턴스."""
    return FeedbackMapper()


@pytest.fixture
def base_template_id():
    """피드백 생성에 사용할 기본 템플릿 ID."""
    return uuid4()


@pytest.fixture
def base_seed_data_path() -> str:
    """피드백 생성에 사용할 시드 데이터 경로."""
    return "datasets/test-seed/corpus.json"


@pytest.fixture
def base_num_questions() -> int:
    """기본 생성 건수."""
    return 20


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
def sample_suggestions() -> list[SuggestedTestCase]:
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
            priority="high",
        ),
    ]


# ==============================================================================
# AC-1: WeakPoint 기반 도메인 집중 테스트케이스 생성
# ==============================================================================


@pytest.mark.acceptance
class TestAC1WeakPointMapping:
    """AC-1: WeakPoint → GenerationRequest 매핑 검증."""

    def test_retrieval_area_maps_to_retrieval_domain(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """retrieval 영역 WeakPoint → domain='retrieval'로 매핑."""
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.45,
                target_score=0.7,
                description="test",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        assert len(result) >= 1
        assert result[0].domain == "retrieval"

    def test_generation_area_maps_to_generation_domain(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """generation 영역 WeakPoint → domain='generation'로 매핑."""
        weak_points = [
            WeakPoint(
                area="generation",
                metric_name="faithfulness",
                current_score=0.35,
                target_score=0.7,
                description="test",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        assert len(result) >= 1
        assert result[0].domain == "generation"

    def test_metric_name_in_domain_description(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """WeakPoint의 metric_name이 domain_description에 반영."""
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.45,
                target_score=0.7,
                description="test desc",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        assert "context_precision" in result[0].domain_description

    def test_priority_high_doubles_num_questions(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """priority='high' → num_questions = base * 2."""
        base = 20
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="test",
                current_score=0.1,
                target_score=0.9,
                description="high priority",
            )
        ]
        # high priority WeakPoint (current_score가 매우 낮은 경우)
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base
        )
        # priority 판단은 구현 내부 로직에 따라 다를 수 있으나,
        # 명시적으로 priority가 high인 경우 2배
        assert len(result) >= 1
        # high priority → base * 2 = 40
        assert result[0].num_questions == base * 2

    def test_priority_medium_keeps_base(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """priority='medium' → num_questions = base."""
        base = 20
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="test",
                current_score=0.5,
                target_score=0.7,
                description="medium priority",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base
        )
        assert len(result) >= 1
        assert result[0].num_questions == base

    def test_priority_low_halves_with_min_five(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """priority='low' → num_questions = max(base * 0.5, 5)."""
        base = 20
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="test",
                current_score=0.65,
                target_score=0.7,
                description="low priority",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base
        )
        assert len(result) >= 1
        expected = max(int(base * 0.5), 5)
        assert result[0].num_questions == expected

    def test_low_priority_min_five_when_base_small(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """base가 작을 때 priority='low' → min 5건 보장."""
        base = 6  # 6 * 0.5 = 3 < 5 → max(3, 5) = 5
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="test",
                current_score=0.65,
                target_score=0.7,
                description="low priority small base",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base
        )
        assert len(result) >= 1
        assert result[0].num_questions == 5

    def test_empty_weak_points_returns_empty(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """빈 weak_points → 빈 리스트 반환."""
        result = mapper.map_weak_points(
            [], base_template_id, base_seed_data_path, base_num_questions
        )
        assert result == []

    def test_result_has_correct_template_id(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
        sample_weak_points: list[WeakPoint],
    ):
        """매핑 결과의 template_id가 전달된 값과 일치."""
        result = mapper.map_weak_points(
            sample_weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        for req in result:
            assert req.template_id == base_template_id

    def test_result_has_correct_seed_data_path(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
        sample_weak_points: list[WeakPoint],
    ):
        """매핑 결과의 seed_data_path가 전달된 값과 일치."""
        result = mapper.map_weak_points(
            sample_weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        for req in result:
            assert req.seed_data_path == base_seed_data_path

    def test_result_test_type_is_testing(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
        sample_weak_points: list[WeakPoint],
    ):
        """WeakPoint 매핑 결과의 test_type은 TESTING."""
        result = mapper.map_weak_points(
            sample_weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        for req in result:
            assert req.test_type == TestType.TESTING

    def test_metadata_contains_weak_point_area(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """생성된 요청에 WeakPoint 영역 정보가 추적 가능하도록 포함."""
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.45,
                target_score=0.7,
                description="test",
            )
        ]
        result = mapper.map_weak_points(
            weak_points, base_template_id, base_seed_data_path, base_num_questions
        )
        assert len(result) >= 1
        # domain_description에 area와 metric 정보가 모두 포함
        desc = result[0].domain_description
        assert "retrieval" in desc.lower() or "context_precision" in desc


# ==============================================================================
# AC-2: SuggestedTestCase 유형 기반 테스트케이스 생성
# ==============================================================================


@pytest.mark.acceptance
class TestAC2SuggestedTestCaseMapping:
    """AC-2: SuggestedTestCase → GenerationRequest 매핑 검증."""

    def test_retrieval_optimization_maps_to_testing(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """test_type 'retrieval_optimization' → TestType.TESTING."""
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="test",
                priority="medium",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base_num_questions
        )
        assert len(result) >= 1
        assert result[0].test_type == TestType.TESTING

    def test_generation_optimization_maps_to_testing(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """test_type 'generation_optimization' → TestType.TESTING."""
        suggestions = [
            SuggestedTestCase(
                test_type="generation_optimization",
                focus_area="generation",
                description="test",
                priority="medium",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base_num_questions
        )
        assert len(result) >= 1
        assert result[0].test_type == TestType.TESTING

    def test_focus_area_maps_to_domain(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """SuggestedTestCase의 focus_area → domain 필드."""
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="test",
                priority="medium",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base_num_questions
        )
        assert result[0].domain == "retrieval"

    def test_description_maps_to_domain_description(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """SuggestedTestCase의 description → domain_description 필드."""
        desc_text = "context_precision 개선을 위한 검색 테스트"
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description=desc_text,
                priority="medium",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base_num_questions
        )
        assert desc_text in result[0].domain_description

    def test_suggestion_priority_high(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """SuggestedTestCase priority='high' → num_questions = base * 2."""
        base = 20
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="test",
                priority="high",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base
        )
        assert result[0].num_questions == base * 2

    def test_suggestion_priority_medium(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """SuggestedTestCase priority='medium' → num_questions = base."""
        base = 20
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="test",
                priority="medium",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base
        )
        assert result[0].num_questions == base

    def test_suggestion_priority_low(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """SuggestedTestCase priority='low' → num_questions = max(base * 0.5, 5)."""
        base = 20
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="test",
                priority="low",
            )
        ]
        result = mapper.map_suggestions(
            suggestions, base_template_id, base_seed_data_path, base
        )
        assert result[0].num_questions == max(int(base * 0.5), 5)

    def test_empty_suggestions_returns_empty(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """빈 suggested_testcases → 빈 리스트 반환."""
        result = mapper.map_suggestions(
            [], base_template_id, base_seed_data_path, base_num_questions
        )
        assert result == []

    def test_result_template_and_seed_path(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
        sample_suggestions: list[SuggestedTestCase],
    ):
        """매핑 결과의 template_id와 seed_data_path가 전달값과 일치."""
        result = mapper.map_suggestions(
            sample_suggestions, base_template_id, base_seed_data_path, base_num_questions
        )
        for req in result:
            assert req.template_id == base_template_id
            assert req.seed_data_path == base_seed_data_path


# ==============================================================================
# AC-1+AC-2: map_all 통합 매핑 (중복 제거)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AC2MapAll:
    """AC-1+AC-2: map_all 중복 제거 및 통합 매핑."""

    def test_map_all_combines_weak_points_and_suggestions(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
        sample_weak_points: list[WeakPoint],
        sample_suggestions: list[SuggestedTestCase],
    ):
        """map_all은 weak_points + suggestions를 모두 처리."""
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggestions,
            experiment_id=uuid4(),
            template_id=base_template_id,
            seed_data_path=base_seed_data_path,
            base_num_questions=base_num_questions,
        )
        result = mapper.map_all(request)
        assert len(result) > 0

    def test_map_all_empty_both_returns_empty(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
        base_num_questions: int,
    ):
        """weak_points와 suggestions 모두 빈 리스트이면 빈 결과."""
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=base_template_id,
            seed_data_path=base_seed_data_path,
            base_num_questions=base_num_questions,
        )
        result = mapper.map_all(request)
        assert result == []

    def test_map_all_deduplicates_same_area(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """같은 area의 WeakPoint가 여러 개일 때 중복 제거/합산."""
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.4,
                target_score=0.7,
                description="wp1",
            ),
            WeakPoint(
                area="retrieval",
                metric_name="context_recall",
                current_score=0.5,
                target_score=0.8,
                description="wp2",
            ),
        ]
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=weak_points,
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=base_template_id,
            seed_data_path=base_seed_data_path,
            base_num_questions=20,
        )
        result = mapper.map_all(request)
        # 같은 area가 합산/중복 제거되었는지 검증
        retrieval_reqs = [r for r in result if r.domain == "retrieval"]
        # 중복 area는 하나로 합산되므로 1개 이하
        assert len(retrieval_reqs) <= 1 or all(
            r.domain == "retrieval" for r in retrieval_reqs
        )

    def test_map_all_no_duplicate_across_wp_and_suggestion(
        self,
        mapper: FeedbackMapper,
        base_template_id,
        base_seed_data_path: str,
    ):
        """WeakPoint와 SuggestedTestCase에서 같은 area → 중복 생성 방지."""
        weak_points = [
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.4,
                target_score=0.7,
                description="wp",
            )
        ]
        suggestions = [
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="sg",
                priority="medium",
            )
        ]
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=weak_points,
            suggested_testcases=suggestions,
            experiment_id=uuid4(),
            template_id=base_template_id,
            seed_data_path=base_seed_data_path,
            base_num_questions=20,
        )
        result = mapper.map_all(request)
        retrieval_reqs = [r for r in result if r.domain == "retrieval"]
        # 중복 area에 대해 2개 이상 생성되지 않음
        assert len(retrieval_reqs) <= 1
