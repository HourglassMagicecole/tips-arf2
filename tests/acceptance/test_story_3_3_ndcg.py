"""Story 3.3 인수 테스트 -- AC-2: NDCG 계산.

Tests verify:
  - CustomMetrics.compute_ndcg()이 sklearn ndcg_score 기반 NDCG를 올바르게 계산
  - context와 retrieval_gt의 부분 문자열 포함 매칭으로 관련도 벡터 생성
  - retrieval_gt 비어있으면 None 반환 (계산 불가)
  - context 비어있으면 0.0 반환 (검색 결과 없음)
  - 결과가 0~1 사이 범위
  - compute_all()이 MetricScores에 ndcg를 병합

Mock: 없음. CustomMetrics는 내부 모듈이므로 실제 객체 사용.
sklearn은 수학적 유틸리티이므로 실제 사용.
"""

from __future__ import annotations

import pytest

from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)

# ==============================================================================
# AC-2: NDCG 계산 -- 정상 케이스
# ==============================================================================


@pytest.mark.acceptance
class TestAC2NDCGCalculation:
    """AC-2: NDCG 계산 정상 케이스."""

    def test_ndcg_perfect_ranking(self) -> None:
        """[P0] Given 모든 정답 문서가 context 상위에 위치할 때
        When compute_ndcg를 호출하면
        Then NDCG가 높은 값(1.0에 가까운)으로 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        # context 텍스트에 retrieval_gt ID가 부분 문자열로 포함됨
        test_case = TestCase(
            input=TestCaseInput(
                query="검색 테스트",
                context=["doc1 관련 내용", "doc2 관련 내용", "무관한 문서"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1", "doc2"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        # 정답 문서가 상위 2개에 위치하므로 NDCG가 1.0이어야 함
        assert result == pytest.approx(1.0, abs=1e-6)

    def test_ndcg_worst_ranking(self) -> None:
        """[P0] Given 정답 문서가 context 하위에만 위치할 때
        When compute_ndcg를 호출하면
        Then NDCG가 상대적으로 낮은 값으로 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        # 정답 문서는 맨 마지막에만 있음
        test_case = TestCase(
            input=TestCaseInput(
                query="검색 테스트",
                context=["무관한1", "무관한2", "doc1 관련 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        # 정답이 마지막에 있으므로 NDCG < 1.0
        assert result < 1.0
        assert result > 0.0

    def test_ndcg_no_match(self) -> None:
        """[P0] Given context에 정답 문서가 없을 때
        When compute_ndcg를 호출하면
        Then NDCG = 0.0이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="검색 테스트",
                context=["무관한 문서1", "무관한 문서2"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["존재하지않는문서"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        assert result == pytest.approx(0.0, abs=1e-6)

    def test_ndcg_single_document_match(self) -> None:
        """[P0] Given context 1개, retrieval_gt 1개가 매칭될 때
        When compute_ndcg를 호출하면
        Then NDCG = 1.0이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="단일 문서 검색",
                context=["doc1 관련 내용입니다"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        assert result == pytest.approx(1.0, abs=1e-6)

    def test_ndcg_partial_match(self) -> None:
        """[P0] Given 일부 정답 문서만 context에 포함될 때
        When compute_ndcg를 호출하면
        Then 0 < NDCG < 1 범위의 값이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="부분 매칭 테스트",
                context=["doc1 관련 내용", "무관한 문서"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1", "doc2"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        assert 0.0 < result <= 1.0


# ==============================================================================
# AC-2: NDCG -- 경계값 (빈 리스트, None 조건)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2NDCGEdgeCases:
    """AC-2: NDCG 경계값 테스트."""

    def test_empty_retrieval_gt_returns_none(self) -> None:
        """[P0] Given retrieval_gt가 빈 리스트일 때
        When compute_ndcg를 호출하면
        Then None이 반환된다 (계산 불가).
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="정답 없는 질문",
                context=["문서1", "문서2"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=[]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is None

    def test_empty_context_returns_zero(self) -> None:
        """[P0] Given context가 빈 리스트일 때
        When compute_ndcg를 호출하면
        Then 0.0이 반환된다 (검색 결과 없음).
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="컨텍스트 없는 질문",
                context=[],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result == 0.0


# ==============================================================================
# AC-2: NDCG -- 범위 검증 (0.0 ~ 1.0)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2NDCGRange:
    """AC-2: NDCG 결과가 0.0~1.0 범위 내."""

    @pytest.mark.parametrize(
        "context,retrieval_gt",
        [
            (["doc1 내용", "doc2 내용", "doc3 내용"], ["doc1"]),
            (["doc1 내용", "무관"], ["doc1", "doc2"]),
            (["a", "b", "c", "d"], ["a", "c"]),
            (["관련doc 데이터"], ["관련doc"]),
        ],
    )
    def test_ndcg_in_valid_range(
        self, context: list[str], retrieval_gt: list[str]
    ) -> None:
        """[P0] 다양한 입력에 대해 NDCG가 0.0~1.0 범위 내."""
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(query="범위 테스트", context=context),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=retrieval_gt
            ),
            test_type=TestType.TESTING,
        )

        result = CustomMetrics.compute_ndcg(test_case)

        assert result is not None
        assert 0.0 <= result <= 1.0


# ==============================================================================
# AC-2: compute_all -- MetricScores에 ndcg 병합
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ComputeAllNDCG:
    """AC-2: compute_all이 ndcg를 MetricScores에 병합."""

    def test_compute_all_merges_ndcg(self) -> None:
        """[P0] compute_all 호출 시 MetricScores에 ndcg가 병합된다."""
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(
                    query="NDCG 테스트", context=["doc1 관련 내용"]
                ),
                expected_output=TestCaseExpectedOutput(
                    response="응답", retrieval_gt=["doc1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores(context_precision=0.8, context_recall=0.6)]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert len(result) == 1
        assert result[0].ndcg is not None
        assert 0.0 <= result[0].ndcg <= 1.0

    def test_compute_all_ndcg_none_when_no_retrieval_gt(self) -> None:
        """[P0] retrieval_gt 비어있으면 compute_all의 ndcg도 None."""
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(query="질문", context=["문서"]),
                expected_output=TestCaseExpectedOutput(
                    response="응답", retrieval_gt=[]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores()]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert result[0].ndcg is None

    def test_compute_all_both_f1_and_ndcg(self) -> None:
        """[P0] compute_all이 context_f1과 ndcg를 동시에 병합."""
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(
                    query="복합 테스트", context=["doc1 관련 내용"]
                ),
                expected_output=TestCaseExpectedOutput(
                    response="응답", retrieval_gt=["doc1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores(context_precision=0.8, context_recall=0.6)]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert result[0].context_f1 is not None
        assert result[0].ndcg is not None


# ==============================================================================
# AC-2: DI 배선 검증 -- CustomMetrics.compute_ndcg 존재
# ==============================================================================


@pytest.mark.acceptance
class TestAC2DIWiring:
    """AC-2: CustomMetrics.compute_ndcg 메서드 존재 검증."""

    def test_custom_metrics_has_compute_ndcg(self) -> None:
        """[P0] CustomMetrics에 compute_ndcg 정적 메서드가 존재한다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert hasattr(CustomMetrics, "compute_ndcg")
        assert callable(CustomMetrics.compute_ndcg)

    def test_ndcg_in_implemented_set(self) -> None:
        """[P0] IMPLEMENTED_CUSTOM_METRICS에 ndcg가 포함되어 있다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert "ndcg" in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS
