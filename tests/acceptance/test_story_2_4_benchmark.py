"""Story 2.4 인수 테스트 — AC-3: 벤치마크 정확도 측정.

Tests verify:
  - BenchmarkResult 스키마 (precision, recall, f1, meets_nfr, confusion matrix)
  - benchmark_accuracy: F1 >= 0.9 -> meets_nfr=True / F1 < 0.9 -> False
  - 입력 길이 불일치 -> ValueError
  - 경계값: 전부 PASSED, 전부 FAILED, F1=0.9, 단일 케이스

Mock: RAGASAdapter, LLMCostTracker (외부) mock 허용.
Internal: TestCase, BenchmarkResult, M1Validator 실제 객체.
"""

import inspect
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

_HIGH = MetricScores(
    faithfulness=0.9, answer_relevancy=0.9, context_precision=None, context_recall=None, context_f1=None, ndcg=None
)
_LOW = MetricScores(
    faithfulness=0.1, answer_relevancy=0.1, context_precision=None, context_recall=None, context_f1=None, ndcg=None
)


@pytest.fixture
def mock_tracker():
    """LLMCostTracker mock."""
    from core.middleware.cost_tracker import LLMCostTracker

    t = AsyncMock(spec=LLMCostTracker)
    t.track_call.return_value = MagicMock(estimated_cost_usd=0.03)
    return t


def _ragas(scores: list[MetricScores]):
    """지정 점수를 반환하는 RAGASAdapter mock."""
    from core.adapters.ragas_adapter import RAGASAdapter

    a = MagicMock(spec=RAGASAdapter)
    a.run_evaluation.return_value = scores
    return a


def _cases(n: int) -> list[TestCase]:
    """TestCase n개 생성."""
    return [
        TestCase(
            input=TestCaseInput(query=f"질문 {i}", context=[f"ctx {i}"]),
            expected_output=TestCaseExpectedOutput(response=f"응답 {i}", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        for i in range(n)
    ]


def _validator(ragas, tracker):
    from modules.m1.validator import M1Validator

    return M1Validator(ragas, tracker)


# ==============================================================================
# AC-3: BenchmarkResult 스키마
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Schema:
    """AC-3: BenchmarkResult 스키마."""

    def test_importable(self) -> None:
        """[P0] BenchmarkResult import 가능."""
        from modules.m1.schemas import BenchmarkResult

        assert BenchmarkResult is not None

    def test_required_fields(self) -> None:
        """[P0] precision, recall, f1, meets_nfr, total 필드."""
        from modules.m1.schemas import BenchmarkResult

        f = BenchmarkResult.model_fields
        for k in ("precision", "recall", "f1", "meets_nfr", "total"):
            assert k in f

    def test_confusion_matrix_fields(self) -> None:
        """[P1] TP, FP, TN, FN 필드."""
        from modules.m1.schemas import BenchmarkResult

        f = BenchmarkResult.model_fields
        for k in ("true_positive", "false_positive", "true_negative", "false_negative"):
            assert k in f

    def test_can_create(self) -> None:
        """[P0] 인스턴스 생성 가능."""
        from modules.m1.schemas import BenchmarkResult

        r = BenchmarkResult(
            precision=0.95,
            recall=0.90,
            f1=0.925,
            meets_nfr=True,
            total=10,
            true_positive=9,
            false_positive=0,
            true_negative=0,
            false_negative=1,
        )
        assert r.f1 == 0.925 and r.meets_nfr is True


# ==============================================================================
# AC-3: benchmark_accuracy 메서드 기본 구조
# ==============================================================================


@pytest.mark.acceptance
class TestAC3MethodStructure:
    """AC-3: benchmark_accuracy 기본 구조."""

    def test_method_exists(self) -> None:
        """[P0] benchmark_accuracy 메서드 존재."""
        from modules.m1.validator import M1Validator

        assert hasattr(M1Validator, "benchmark_accuracy")

    def test_is_async(self) -> None:
        """[P0] async 메서드."""
        from modules.m1.validator import M1Validator

        assert inspect.iscoroutinefunction(M1Validator.benchmark_accuracy)

    def test_accepts_cases_and_gold_labels(self) -> None:
        """[P0] cases, gold_labels 파라미터."""
        from modules.m1.validator import M1Validator

        params = [p for p in inspect.signature(M1Validator.benchmark_accuracy).parameters if p != "self"]
        assert "cases" in params and "gold_labels" in params


# ==============================================================================
# AC-3: 높은 정확도 + 낮은 정확도
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Accuracy:
    """AC-3: F1 기반 meets_nfr 판정."""

    @pytest.mark.asyncio
    async def test_all_passed_high_f1(self, mock_tracker) -> None:
        """[P0] 모두 PASSED + 골드 PASSED -> F1=1.0, meets_nfr=True."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_HIGH] * 5), mock_tracker).benchmark_accuracy(
            _cases(5), [ValidationStatus.PASSED] * 5
        )
        assert isinstance(r, BenchmarkResult) and r.f1 >= 0.9 and r.meets_nfr is True

    @pytest.mark.asyncio
    async def test_precision_recall_calculation(self, mock_tracker) -> None:
        """[P0] Precision/Recall/F1 올바른 계산 (9P+1F gold -> 높은 F1)."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_HIGH] * 10), mock_tracker).benchmark_accuracy(
            _cases(10), [ValidationStatus.PASSED] * 9 + [ValidationStatus.FAILED]
        )
        assert isinstance(r, BenchmarkResult) and r.meets_nfr is True

    @pytest.mark.asyncio
    async def test_all_failed_low_f1(self, mock_tracker) -> None:
        """[P0] 시스템 FAILED + 골드 PASSED -> F1=0, meets_nfr=False."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_LOW] * 5), mock_tracker).benchmark_accuracy(
            _cases(5), [ValidationStatus.PASSED] * 5
        )
        assert isinstance(r, BenchmarkResult) and r.f1 < 0.9 and r.meets_nfr is False

    @pytest.mark.asyncio
    async def test_mixed_low_f1(self, mock_tracker) -> None:
        """[P1] 혼합 낮은 정확도 -> meets_nfr=False."""
        from modules.m1.schemas import BenchmarkResult

        scores = [_HIGH] * 5 + [_LOW] * 5
        r = await _validator(_ragas(scores), mock_tracker).benchmark_accuracy(
            _cases(10), [ValidationStatus.PASSED] * 10
        )
        assert isinstance(r, BenchmarkResult) and r.f1 < 0.9 and r.meets_nfr is False


# ==============================================================================
# AC-3: 입력 검증 + 경계값
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Validation:
    """AC-3: 입력 검증."""

    @pytest.mark.asyncio
    async def test_length_mismatch_raises(self, mock_tracker) -> None:
        """[P0] cases/gold_labels 길이 불일치 -> ValueError."""
        with pytest.raises(ValueError):
            await _validator(_ragas([_HIGH] * 3), mock_tracker).benchmark_accuracy(
                _cases(3), [ValidationStatus.PASSED] * 5
            )


@pytest.mark.acceptance
class TestAC3EdgeCases:
    """AC-3: 경계값."""

    @pytest.mark.asyncio
    async def test_all_tp(self, mock_tracker) -> None:
        """[P1] 전부 TP -> F1=1.0."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_HIGH] * 3), mock_tracker).benchmark_accuracy(
            _cases(3), [ValidationStatus.PASSED] * 3
        )
        assert isinstance(r, BenchmarkResult) and r.true_positive == 3 and r.f1 == pytest.approx(1.0)

    @pytest.mark.asyncio
    async def test_all_tn(self, mock_tracker) -> None:
        """[P1] 전부 TN."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_LOW] * 3), mock_tracker).benchmark_accuracy(
            _cases(3), [ValidationStatus.FAILED] * 3
        )
        assert isinstance(r, BenchmarkResult) and r.true_negative == 3

    @pytest.mark.asyncio
    async def test_f1_exactly_0_9(self, mock_tracker) -> None:
        """[P1] F1 = 0.9 -> meets_nfr=True.

        11개: 시스템 10 PASSED + 1 FAILED
        골드: 9 PASSED + 1 FAILED + 1 PASSED
        TP=9, FP=1, FN=1 -> P=0.9, R=0.9, F1=0.9
        """
        from modules.m1.schemas import BenchmarkResult

        scores = [_HIGH] * 10 + [_LOW]
        gold = [ValidationStatus.PASSED] * 9 + [ValidationStatus.FAILED, ValidationStatus.PASSED]
        r = await _validator(_ragas(scores), mock_tracker).benchmark_accuracy(_cases(11), gold)
        assert isinstance(r, BenchmarkResult) and r.f1 == pytest.approx(0.9, abs=0.01) and r.meets_nfr is True

    @pytest.mark.asyncio
    async def test_single_case(self, mock_tracker) -> None:
        """[P1] 단일 케이스."""
        from modules.m1.schemas import BenchmarkResult

        r = await _validator(_ragas([_HIGH]), mock_tracker).benchmark_accuracy(_cases(1), [ValidationStatus.PASSED])
        assert isinstance(r, BenchmarkResult) and r.total == 1 and r.f1 == pytest.approx(1.0)
