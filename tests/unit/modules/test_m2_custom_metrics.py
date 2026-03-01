"""CustomMetrics 단위 테스트 + 벤치마크 테스트.

Story 3.3 Task 5, 7: DI 배선, compute_context_f1, compute_ndcg,
compute_all, benchmark_accuracy 검증.

Mock: 없음. CustomMetrics는 내부 모듈이므로 실제 객체 사용.
sklearn은 수학적 유틸리티이므로 실제 사용.
"""

from __future__ import annotations

import pytest

from core.exceptions import EvaluationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)
from modules.m2.custom_metrics import CustomMetrics

# ==============================================================================
# Task 5.1: DI 배선 테스트
# ==============================================================================


class TestCustomMetricsStructure:
    """CustomMetrics 클래스 구조 및 필수 메서드 존재 검증."""

    def test_has_compute_context_f1(self) -> None:
        """compute_context_f1 정적 메서드 존재."""
        assert hasattr(CustomMetrics, "compute_context_f1")
        assert callable(CustomMetrics.compute_context_f1)

    def test_has_compute_ndcg(self) -> None:
        """compute_ndcg 정적 메서드 존재."""
        assert hasattr(CustomMetrics, "compute_ndcg")
        assert callable(CustomMetrics.compute_ndcg)

    def test_has_compute_all(self) -> None:
        """compute_all 정적 메서드 존재."""
        assert hasattr(CustomMetrics, "compute_all")
        assert callable(CustomMetrics.compute_all)

    def test_has_benchmark_accuracy(self) -> None:
        """benchmark_accuracy 정적 메서드 존재."""
        assert hasattr(CustomMetrics, "benchmark_accuracy")
        assert callable(CustomMetrics.benchmark_accuracy)

    def test_implemented_custom_metrics_set(self) -> None:
        """IMPLEMENTED_CUSTOM_METRICS 상수에 context_f1, ndcg 포함."""
        assert "context_f1" in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS
        assert "ndcg" in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS


# ==============================================================================
# Task 5.2: compute_context_f1 테스트
# ==============================================================================


class TestComputeContextF1:
    """compute_context_f1() 단위 테스트."""

    def test_normal_case(self) -> None:
        """precision=0.8, recall=0.6 -> F1 ~= 0.6857."""
        result = CustomMetrics.compute_context_f1(precision=0.8, recall=0.6)
        assert result is not None
        assert result == pytest.approx(2 * 0.8 * 0.6 / (0.8 + 0.6), abs=1e-6)

    def test_perfect_scores(self) -> None:
        """precision=1.0, recall=1.0 -> F1 = 1.0."""
        result = CustomMetrics.compute_context_f1(precision=1.0, recall=1.0)
        assert result == pytest.approx(1.0, abs=1e-6)

    def test_both_zero(self) -> None:
        """precision=0.0, recall=0.0 -> F1 = 0.0 (zero-division 방어)."""
        result = CustomMetrics.compute_context_f1(precision=0.0, recall=0.0)
        assert result == 0.0

    def test_precision_none(self) -> None:
        """precision=None -> F1 = None."""
        result = CustomMetrics.compute_context_f1(precision=None, recall=0.8)
        assert result is None

    def test_recall_none(self) -> None:
        """recall=None -> F1 = None."""
        result = CustomMetrics.compute_context_f1(precision=0.8, recall=None)
        assert result is None

    def test_both_none(self) -> None:
        """precision=None, recall=None -> F1 = None."""
        result = CustomMetrics.compute_context_f1(precision=None, recall=None)
        assert result is None

    def test_one_zero(self) -> None:
        """precision=1.0, recall=0.0 -> F1 = 0.0."""
        result = CustomMetrics.compute_context_f1(precision=1.0, recall=0.0)
        assert result == pytest.approx(0.0, abs=1e-6)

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
    def test_range(self, precision: float, recall: float) -> None:
        """다양한 입력에 대해 F1이 0.0~1.0 범위."""
        result = CustomMetrics.compute_context_f1(precision=precision, recall=recall)
        assert result is not None
        assert 0.0 <= result <= 1.0


# ==============================================================================
# Task 5.3: compute_ndcg 테스트
# ==============================================================================


class TestComputeNDCG:
    """compute_ndcg() 단위 테스트."""

    def test_perfect_ranking(self) -> None:
        """모든 정답이 상위 -> NDCG 높은 값."""
        tc = TestCase(
            input=TestCaseInput(
                query="테스트",
                context=["doc1 관련", "doc2 관련", "무관"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1", "doc2"]
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is not None
        assert result == pytest.approx(1.0, abs=1e-6)

    def test_worst_ranking(self) -> None:
        """정답이 하위 -> NDCG 낮은 값."""
        tc = TestCase(
            input=TestCaseInput(
                query="테스트",
                context=["무관1", "무관2", "doc1 관련"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is not None
        assert result < 1.0
        assert result > 0.0

    def test_no_match(self) -> None:
        """정답이 없음 -> NDCG = 0.0."""
        tc = TestCase(
            input=TestCaseInput(
                query="테스트",
                context=["무관1", "무관2"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["없는문서"]
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is not None
        assert result == pytest.approx(0.0, abs=1e-6)

    def test_empty_retrieval_gt(self) -> None:
        """retrieval_gt 비어있음 -> None."""
        tc = TestCase(
            input=TestCaseInput(query="테스트", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is None

    def test_empty_context(self) -> None:
        """context 비어있음 -> 0.0."""
        tc = TestCase(
            input=TestCaseInput(query="테스트", context=[]),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result == 0.0

    def test_single_document(self) -> None:
        """context 1개, 정답 매칭 -> 1.0."""
        tc = TestCase(
            input=TestCaseInput(query="테스트", context=["doc1 관련"]),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is not None
        assert result == pytest.approx(1.0, abs=1e-6)

    @pytest.mark.parametrize(
        "context,retrieval_gt",
        [
            (["doc1 내용", "doc2 내용", "doc3 내용"], ["doc1"]),
            (["doc1 내용", "무관"], ["doc1", "doc2"]),
            (["a", "b", "c", "d"], ["a", "c"]),
        ],
    )
    def test_range(self, context: list[str], retrieval_gt: list[str]) -> None:
        """다양한 입력에 대해 NDCG가 0.0~1.0 범위."""
        tc = TestCase(
            input=TestCaseInput(query="테스트", context=context),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=retrieval_gt
            ),
            test_type=TestType.TESTING,
        )
        result = CustomMetrics.compute_ndcg(tc)
        assert result is not None
        assert 0.0 <= result <= 1.0


# ==============================================================================
# Task 5.4: compute_all 테스트
# ==============================================================================


class TestComputeAll:
    """compute_all() 단위 테스트."""

    def test_merges_scores(self) -> None:
        """RAGAS 점수에 context_f1, ndcg 병합."""
        test_cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["doc1 관련"]),
                expected_output=TestCaseExpectedOutput(
                    response="r", retrieval_gt=["doc1"]
                ),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores(context_precision=0.8, context_recall=0.6)]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert len(result) == 1
        assert result[0].context_f1 is not None
        assert result[0].ndcg is not None

    def test_preserves_ragas(self) -> None:
        """기존 RAGAS 메트릭 값 보존."""
        test_cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["doc1"]),
                expected_output=TestCaseExpectedOutput(
                    response="r", retrieval_gt=["doc1"]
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

    def test_length_mismatch(self) -> None:
        """test_cases와 ragas_scores 길이 불일치 -> EvaluationError."""
        test_cases = [
            TestCase(
                input=TestCaseInput(query="q1", context=["c1"]),
                expected_output=TestCaseExpectedOutput(response="r1", retrieval_gt=["d1"]),
                test_type=TestType.TESTING,
            ),
            TestCase(
                input=TestCaseInput(query="q2", context=["c2"]),
                expected_output=TestCaseExpectedOutput(response="r2", retrieval_gt=["d2"]),
                test_type=TestType.TESTING,
            ),
        ]
        ragas_scores = [MetricScores(context_precision=0.8)]

        with pytest.raises(EvaluationError):
            CustomMetrics.compute_all(test_cases, ragas_scores)

    def test_empty(self) -> None:
        """빈 리스트 -> 빈 리스트."""
        result = CustomMetrics.compute_all([], [])
        assert result == []


# ==============================================================================
# Task 7: 벤치마크 테스트
# ==============================================================================


class TestBenchmarkAccuracy:
    """benchmark_accuracy() 단위 테스트."""

    def test_context_f1_deterministic(self) -> None:
        """Context F1은 결정적 -> MAE = 0.0."""
        precision, recall = 0.8, 0.6
        expected_f1 = 2 * precision * recall / (precision + recall)

        gold = [MetricScores(context_f1=expected_f1)]
        computed = [
            MetricScores(
                context_f1=CustomMetrics.compute_context_f1(precision, recall)
            )
        ]

        result = CustomMetrics.benchmark_accuracy(gold, computed, ["context_f1"])
        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)

    def test_ndcg_deterministic(self) -> None:
        """NDCG는 결정적 -> MAE = 0.0."""
        tc = TestCase(
            input=TestCaseInput(
                query="q", context=["doc1 관련 문서", "무관"]
            ),
            expected_output=TestCaseExpectedOutput(
                response="r", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )

        ndcg_val = CustomMetrics.compute_ndcg(tc)
        gold = [MetricScores(ndcg=ndcg_val)]
        computed = [MetricScores(ndcg=CustomMetrics.compute_ndcg(tc))]

        result = CustomMetrics.benchmark_accuracy(gold, computed, ["ndcg"])
        assert result["ndcg_mae"] == pytest.approx(0.0, abs=1e-10)

    def test_nfr_p04_satisfaction(self) -> None:
        """NFR-P04: 모든 메트릭 MAE <= 0.1."""
        samples = [(0.9, 0.7), (0.5, 0.5), (1.0, 0.8)]
        test_cases = [
            TestCase(
                input=TestCaseInput(
                    query=f"q{i}", context=[f"doc{i} 내용", "무관"]
                ),
                expected_output=TestCaseExpectedOutput(
                    response=f"r{i}", retrieval_gt=[f"doc{i}"]
                ),
                test_type=TestType.TESTING,
            )
            for i in range(len(samples))
        ]

        gold_scores = []
        computed_scores = []
        for tc, (p, r) in zip(test_cases, samples, strict=True):
            f1 = 2 * p * r / (p + r)
            ndcg = CustomMetrics.compute_ndcg(tc)
            gold_scores.append(MetricScores(context_f1=f1, ndcg=ndcg))
            computed_scores.append(
                MetricScores(
                    context_f1=CustomMetrics.compute_context_f1(p, r),
                    ndcg=CustomMetrics.compute_ndcg(tc),
                )
            )

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, ["context_f1", "ndcg"]
        )

        for _key, value in result.items():
            assert value is not None
            assert value <= 0.1

    def test_no_valid_pairs_returns_none(self) -> None:
        """유효 쌍이 없으면 None."""
        gold = [MetricScores(context_f1=None)]
        computed = [MetricScores(context_f1=None)]

        result = CustomMetrics.benchmark_accuracy(gold, computed, ["context_f1"])
        assert result["context_f1_mae"] is None

    def test_length_mismatch_raises_error(self) -> None:
        """gold와 computed 길이 불일치 -> ValueError."""
        gold = [MetricScores(context_f1=0.5)]
        computed = [MetricScores(context_f1=0.5), MetricScores(context_f1=0.6)]

        with pytest.raises(ValueError):
            CustomMetrics.benchmark_accuracy(gold, computed, ["context_f1"])

    def test_empty_lists(self) -> None:
        """빈 리스트 -> 메트릭별 None."""
        result = CustomMetrics.benchmark_accuracy([], [], ["context_f1"])
        assert result["context_f1_mae"] is None

    def test_mixed_none_and_values(self) -> None:
        """일부만 None인 경우 유효 쌍만으로 MAE 계산."""
        gold = [
            MetricScores(context_f1=0.7),
            MetricScores(context_f1=None),
            MetricScores(context_f1=0.5),
        ]
        computed = [
            MetricScores(context_f1=0.7),
            MetricScores(context_f1=0.6),
            MetricScores(context_f1=0.5),
        ]

        result = CustomMetrics.benchmark_accuracy(gold, computed, ["context_f1"])
        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)

    def test_invalid_metric_name_raises_value_error(self) -> None:
        """이슈 2: 잘못된 메트릭 이름 -> ValueError."""
        gold = [MetricScores(context_f1=0.7)]
        computed = [MetricScores(context_f1=0.7)]

        with pytest.raises(ValueError, match="유효한 필드가 아닙니다"):
            CustomMetrics.benchmark_accuracy(gold, computed, ["typo_metric"])

    def test_invalid_metric_name_with_typo(self) -> None:
        """이슈 2: 오타가 포함된 메트릭 이름 -> ValueError."""
        gold = [MetricScores(context_f1=0.7)]
        computed = [MetricScores(context_f1=0.7)]

        with pytest.raises(ValueError, match="유효한 필드가 아닙니다"):
            CustomMetrics.benchmark_accuracy(gold, computed, ["contxt_f1"])

    def test_valid_metric_names_still_work(self) -> None:
        """유효한 메트릭 이름은 정상 동작."""
        gold = [MetricScores(context_f1=0.7, ndcg=0.8)]
        computed = [MetricScores(context_f1=0.7, ndcg=0.8)]

        result = CustomMetrics.benchmark_accuracy(
            gold, computed, ["context_f1", "ndcg"]
        )
        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)
        assert result["ndcg_mae"] == pytest.approx(0.0, abs=1e-10)
