"""Story 3.3 인수 테스트 -- AC-1: Context F1 계산.

Tests verify:
  - CustomMetrics.compute_context_f1()이 F1 = 2*P*R/(P+R)을 올바르게 계산
  - Precision 또는 Recall이 None이면 F1 = None
  - Precision + Recall = 0이면 F1 = 0.0 (zero-division 방어)
  - 결과가 0~1 사이 범위
  - compute_all()이 MetricScores에 context_f1을 병합
  - DI 배선: CustomMetrics 인스턴스 생성 및 필수 메서드 존재

Mock: 없음. CustomMetrics는 내부 모듈이므로 실제 객체 사용.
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
# AC-1: Context F1 계산 -- 기본 수식 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ContextF1Formula:
    """AC-1: F1 = 2 * P * R / (P + R) 공식 검증."""

    def test_context_f1_normal_case(self) -> None:
        """[P0] Given precision=0.8, recall=0.6
        When compute_context_f1을 호출하면
        Then F1 = 2*0.8*0.6/(0.8+0.6) ~= 0.6857 이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=0.8, recall=0.6)

        assert result is not None
        assert result == pytest.approx(2 * 0.8 * 0.6 / (0.8 + 0.6), abs=1e-6)

    def test_context_f1_perfect_scores(self) -> None:
        """[P0] Given precision=1.0, recall=1.0
        When compute_context_f1을 호출하면
        Then F1 = 1.0 이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=1.0, recall=1.0)

        assert result == pytest.approx(1.0, abs=1e-6)

    def test_context_f1_symmetric(self) -> None:
        """[P0] F1은 precision과 recall에 대해 대칭이다.
        compute_context_f1(0.3, 0.7) == compute_context_f1(0.7, 0.3).
        """
        from modules.m2.custom_metrics import CustomMetrics

        result_a = CustomMetrics.compute_context_f1(precision=0.3, recall=0.7)
        result_b = CustomMetrics.compute_context_f1(precision=0.7, recall=0.3)

        assert result_a is not None
        assert result_b is not None
        assert result_a == pytest.approx(result_b, abs=1e-6)


# ==============================================================================
# AC-1: Context F1 -- 경계값 (None, zero-division)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ContextF1EdgeCases:
    """AC-1: None 입력, zero-division 방어 테스트."""

    def test_precision_none_returns_none(self) -> None:
        """[P0] Given precision=None
        When compute_context_f1을 호출하면
        Then None이 반환된다 (계산 불가).
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=None, recall=0.8)

        assert result is None

    def test_recall_none_returns_none(self) -> None:
        """[P0] Given recall=None
        When compute_context_f1을 호출하면
        Then None이 반환된다 (계산 불가).
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=0.8, recall=None)

        assert result is None

    def test_both_none_returns_none(self) -> None:
        """[P0] Given precision=None, recall=None
        When compute_context_f1을 호출하면
        Then None이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=None, recall=None)

        assert result is None

    def test_both_zero_returns_zero(self) -> None:
        """[P0] Given precision=0.0, recall=0.0
        When compute_context_f1을 호출하면
        Then F1 = 0.0이 반환된다 (zero-division 방어).
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=0.0, recall=0.0)

        assert result == 0.0

    def test_one_zero_returns_zero(self) -> None:
        """[P0] Given precision=1.0, recall=0.0
        When compute_context_f1을 호출하면
        Then F1 = 0.0이 반환된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=1.0, recall=0.0)

        assert result == pytest.approx(0.0, abs=1e-6)


# ==============================================================================
# AC-1: Context F1 -- 범위 검증 (0.0 ~ 1.0)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ContextF1Range:
    """AC-1: F1 결과가 0.0~1.0 범위 내."""

    @pytest.mark.parametrize(
        "precision,recall",
        [
            (0.1, 0.9),
            (0.5, 0.5),
            (0.3, 0.7),
            (0.99, 0.01),
            (1.0, 0.5),
            (0.0, 1.0),
        ],
    )
    def test_f1_in_valid_range(self, precision: float, recall: float) -> None:
        """[P0] 다양한 입력에 대해 F1이 0.0~1.0 범위 내."""
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_context_f1(precision=precision, recall=recall)

        assert result is not None
        assert 0.0 <= result <= 1.0


# ==============================================================================
# AC-1: compute_all -- MetricScores에 context_f1 병합
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ComputeAllContextF1:
    """AC-1: compute_all이 context_f1을 MetricScores에 병합."""

    def test_compute_all_merges_context_f1(self) -> None:
        """[P0] Given RAGAS가 precision=0.8, recall=0.6을 반환했을 때
        When compute_all을 호출하면
        Then MetricScores에 context_f1이 병합된다.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(query="테스트 질문", context=["문서 내용"]),
                expected_output=TestCaseExpectedOutput(
                    response="기대 응답", retrieval_gt=["doc1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [
            MetricScores(context_precision=0.8, context_recall=0.6),
        ]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert len(result) == 1
        assert result[0].context_f1 is not None
        expected_f1 = 2 * 0.8 * 0.6 / (0.8 + 0.6)
        assert result[0].context_f1 == pytest.approx(expected_f1, abs=1e-6)

    def test_compute_all_preserves_ragas_scores(self) -> None:
        """[P0] compute_all 호출 후에도 기존 RAGAS 메트릭 값이 보존된다."""
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(query="질문", context=["컨텍스트"]),
                expected_output=TestCaseExpectedOutput(
                    response="응답", retrieval_gt=["d1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [
            MetricScores(
                context_precision=0.9,
                context_recall=0.7,
                answer_relevancy=0.85,
                faithfulness=0.88,
            ),
        ]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert result[0].context_precision == pytest.approx(0.9, abs=1e-6)
        assert result[0].context_recall == pytest.approx(0.7, abs=1e-6)
        assert result[0].answer_relevancy == pytest.approx(0.85, abs=1e-6)
        assert result[0].faithfulness == pytest.approx(0.88, abs=1e-6)

    def test_compute_all_context_f1_none_when_ragas_none(self) -> None:
        """[P0] RAGAS precision/recall이 None이면 context_f1도 None."""
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(query="질문", context=["컨텍스트"]),
                expected_output=TestCaseExpectedOutput(
                    response="응답", retrieval_gt=["d1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [
            MetricScores(context_precision=None, context_recall=None),
        ]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert result[0].context_f1 is None

    def test_compute_all_length_mismatch_raises_error(self) -> None:
        """[P0] test_cases와 ragas_scores 길이 불일치 시 에러."""
        from core.exceptions import EvaluationError
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(query="질문1", context=["c1"]),
                expected_output=TestCaseExpectedOutput(
                    response="응답1", retrieval_gt=["d1"]
                ),
                test_type=TestType.TESTING,
            ),
            TestCase(
                input=TestCaseInput(query="질문2", context=["c2"]),
                expected_output=TestCaseExpectedOutput(
                    response="응답2", retrieval_gt=["d2"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores(context_precision=0.8)]

        with pytest.raises(EvaluationError):
            CustomMetrics.compute_all(test_cases, ragas_scores)

    def test_compute_all_empty_lists(self) -> None:
        """[P0] 빈 리스트 입력 시 빈 리스트 반환."""
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.compute_all([], [])

        assert result == []


# ==============================================================================
# AC-1: DI 배선 검증 -- CustomMetrics 클래스 구조
# ==============================================================================


@pytest.mark.acceptance
class TestAC1DIWiring:
    """AC-1: CustomMetrics 클래스 구조 및 DI 배선 검증."""

    def test_custom_metrics_has_compute_context_f1(self) -> None:
        """[P0] CustomMetrics에 compute_context_f1 정적 메서드가 존재한다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert hasattr(CustomMetrics, "compute_context_f1")
        assert callable(CustomMetrics.compute_context_f1)

    def test_custom_metrics_has_compute_all(self) -> None:
        """[P0] CustomMetrics에 compute_all 정적 메서드가 존재한다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert hasattr(CustomMetrics, "compute_all")
        assert callable(CustomMetrics.compute_all)

    def test_custom_metrics_has_implemented_set(self) -> None:
        """[P0] CustomMetrics에 IMPLEMENTED_CUSTOM_METRICS 상수가 존재한다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert hasattr(CustomMetrics, "IMPLEMENTED_CUSTOM_METRICS")
        assert "context_f1" in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS

    def test_custom_metrics_has_benchmark_accuracy(self) -> None:
        """[P0] CustomMetrics에 benchmark_accuracy 정적 메서드가 존재한다."""
        from modules.m2.custom_metrics import CustomMetrics

        assert hasattr(CustomMetrics, "benchmark_accuracy")
        assert callable(CustomMetrics.benchmark_accuracy)
