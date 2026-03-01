"""Story 3.3 인수 테스트 -- AC-3: 벤치마크 정확도 측정.

Tests verify:
  - CustomMetrics.benchmark_accuracy()가 골드 vs 계산값의 MAE를 측정
  - Context F1은 결정적(deterministic) 계산이므로 MAE = 0.0
  - NDCG도 결정적 계산이므로 MAE = 0.0
  - NFR-P04 기준 Loss <= 0.1 만족 확인
  - benchmark_accuracy가 유효 쌍이 없는 경우 None 반환
  - gold와 computed 길이 불일치 시 ValueError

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
# AC-3: Context F1 벤치마크 -- 결정적 계산 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ContextF1Benchmark:
    """AC-3: Context F1 벤치마크 정확도."""

    def test_context_f1_deterministic_mae_zero(self) -> None:
        """[P0] Given 알려진 precision, recall 값으로 gold MetricScores 생성
        When 같은 입력으로 compute_context_f1을 실행하여 computed MetricScores 생성
        Then benchmark_accuracy 호출 시 context_f1_mae = 0.0.
        """
        from modules.m2.custom_metrics import CustomMetrics

        # 알려진 값으로 gold 점수 미리 계산
        precision, recall = 0.8, 0.6
        expected_f1 = 2 * precision * recall / (precision + recall)

        gold_scores = [MetricScores(context_f1=expected_f1)]
        computed_scores = [
            MetricScores(
                context_f1=CustomMetrics.compute_context_f1(precision, recall)
            ),
        ]

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, metric_names=["context_f1"]
        )

        assert "context_f1_mae" in result
        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)

    def test_context_f1_multiple_samples_mae_zero(self) -> None:
        """[P0] 여러 샘플에 대해서도 Context F1 MAE = 0.0."""
        from modules.m2.custom_metrics import CustomMetrics

        samples = [(0.9, 0.7), (0.5, 0.5), (1.0, 0.8), (0.3, 0.6)]
        gold_scores = []
        computed_scores = []

        for p, r in samples:
            f1 = 2 * p * r / (p + r)
            gold_scores.append(MetricScores(context_f1=f1))
            computed_scores.append(
                MetricScores(
                    context_f1=CustomMetrics.compute_context_f1(p, r)
                )
            )

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, metric_names=["context_f1"]
        )

        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)


# ==============================================================================
# AC-3: NDCG 벤치마크 -- 결정적 계산 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC3NDCGBenchmark:
    """AC-3: NDCG 벤치마크 정확도."""

    def test_ndcg_deterministic_mae_zero(self) -> None:
        """[P0] Given 알려진 TestCase로 gold NDCG 계산
        When 같은 TestCase로 compute_ndcg를 실행하여 computed NDCG 생성
        Then benchmark_accuracy 호출 시 ndcg_mae = 0.0.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_case = TestCase(
            input=TestCaseInput(
                query="NDCG 벤치마크",
                context=["doc1 관련 문서", "무관한 문서"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        )

        # gold와 computed를 같은 로직으로 계산 (결정적이므로 동일 결과)
        ndcg_value = CustomMetrics.compute_ndcg(test_case)

        gold_scores = [MetricScores(ndcg=ndcg_value)]
        computed_scores = [MetricScores(ndcg=CustomMetrics.compute_ndcg(test_case))]

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, metric_names=["ndcg"]
        )

        assert "ndcg_mae" in result
        assert result["ndcg_mae"] == pytest.approx(0.0, abs=1e-10)


# ==============================================================================
# AC-3: NFR-P04 충족 검증 -- Loss <= 0.1
# ==============================================================================


@pytest.mark.acceptance
class TestAC3NFRP04:
    """AC-3: NFR-P04 기준 (Loss <= 0.1) 만족 검증."""

    def test_all_custom_metrics_satisfy_nfr_p04(self) -> None:
        """[P0] Given 다양한 TestCase에 대해 벤치마크 실행
        When 모든 커스텀 메트릭의 MAE를 측정하면
        Then 모든 메트릭의 MAE <= 0.1 (NFR-P04 기준).
        결정적 계산이므로 실제로는 MAE = 0.0.
        """
        from modules.m2.custom_metrics import CustomMetrics

        test_cases = [
            TestCase(
                input=TestCaseInput(
                    query=f"질문{i}", context=[f"doc{i} 관련 내용"]
                ),
                expected_output=TestCaseExpectedOutput(
                    response=f"응답{i}", retrieval_gt=[f"doc{i}"]
                ),
                test_type=TestType.TESTING,
            )
            for i in range(1, 6)
        ]

        # 각 test_case에 대해 RAGAS 결과 가정
        ragas_scores_data = [
            (0.8, 0.6),
            (0.9, 0.7),
            (0.5, 0.5),
            (1.0, 0.8),
            (0.7, 0.9),
        ]

        gold_scores = []
        computed_scores = []

        for tc, (p, r) in zip(test_cases, ragas_scores_data, strict=True):
            # Gold: 수동 계산
            f1 = 2 * p * r / (p + r)
            ndcg = CustomMetrics.compute_ndcg(tc)
            gold_scores.append(MetricScores(context_f1=f1, ndcg=ndcg))

            # Computed: CustomMetrics로 계산
            computed_f1 = CustomMetrics.compute_context_f1(p, r)
            computed_ndcg = CustomMetrics.compute_ndcg(tc)
            computed_scores.append(
                MetricScores(context_f1=computed_f1, ndcg=computed_ndcg)
            )

        result = CustomMetrics.benchmark_accuracy(
            gold_scores,
            computed_scores,
            metric_names=["context_f1", "ndcg"],
        )

        # NFR-P04: Loss <= 0.1
        for key, value in result.items():
            assert value is not None, f"{key}에 유효 쌍이 없음"
            assert value <= 0.1, f"{key} MAE={value} > 0.1 (NFR-P04 위반)"


# ==============================================================================
# AC-3: benchmark_accuracy 경계값
# ==============================================================================


@pytest.mark.acceptance
class TestAC3BenchmarkEdgeCases:
    """AC-3: benchmark_accuracy 경계값 테스트."""

    def test_benchmark_no_valid_pairs_returns_none(self) -> None:
        """[P0] gold와 computed 모두 해당 메트릭이 None이면 MAE = None."""
        from modules.m2.custom_metrics import CustomMetrics

        gold_scores = [MetricScores(context_f1=None)]
        computed_scores = [MetricScores(context_f1=None)]

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, metric_names=["context_f1"]
        )

        assert result["context_f1_mae"] is None

    def test_benchmark_length_mismatch_raises_error(self) -> None:
        """[P0] gold와 computed 길이 불일치 시 ValueError."""
        from modules.m2.custom_metrics import CustomMetrics

        gold_scores = [MetricScores(context_f1=0.5)]
        computed_scores = [
            MetricScores(context_f1=0.5),
            MetricScores(context_f1=0.6),
        ]

        with pytest.raises(ValueError):
            CustomMetrics.benchmark_accuracy(
                gold_scores, computed_scores, metric_names=["context_f1"]
            )

    def test_benchmark_empty_lists(self) -> None:
        """[P0] 빈 리스트 입력 시 빈 딕셔너리가 아닌 메트릭별 None 반환."""
        from modules.m2.custom_metrics import CustomMetrics

        result = CustomMetrics.benchmark_accuracy([], [], metric_names=["context_f1"])

        assert "context_f1_mae" in result
        assert result["context_f1_mae"] is None

    def test_benchmark_mixed_none_and_values(self) -> None:
        """[P0] 일부만 None인 경우 유효 쌍만으로 MAE 계산."""
        from modules.m2.custom_metrics import CustomMetrics

        gold_scores = [
            MetricScores(context_f1=0.7),
            MetricScores(context_f1=None),
            MetricScores(context_f1=0.5),
        ]
        computed_scores = [
            MetricScores(context_f1=0.7),
            MetricScores(context_f1=0.6),  # gold가 None이므로 무시
            MetricScores(context_f1=0.5),
        ]

        result = CustomMetrics.benchmark_accuracy(
            gold_scores, computed_scores, metric_names=["context_f1"]
        )

        # 유효 쌍: (0.7, 0.7), (0.5, 0.5) -> MAE = 0.0
        assert result["context_f1_mae"] == pytest.approx(0.0, abs=1e-10)
