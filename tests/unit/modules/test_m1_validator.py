"""M1Validator 단위 테스트.

validate_test_cases, _pre_validate, benchmark_accuracy 검증.
Mock: RAGASAdapter, LLMCostTracker (외부) — Mock 허용.
Internal: TestCase, MetricScores, ValidationResult, BenchmarkResult — 실제 객체.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.exceptions import DataGenerationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

_HIGH_SCORES = MetricScores(
    faithfulness=0.85,
    answer_relevancy=0.92,
    context_precision=None,
    context_recall=None,
    context_f1=None,
    ndcg=None,
)
_LOW_SCORES = MetricScores(
    faithfulness=0.2,
    answer_relevancy=0.1,
    context_precision=None,
    context_recall=None,
    context_f1=None,
    ndcg=None,
)


@pytest.fixture
def mock_ragas_adapter():
    """RAGASAdapter mock (외부 래퍼)."""
    from core.adapters.ragas_adapter import RAGASAdapter

    adapter = MagicMock(spec=RAGASAdapter)
    adapter.run_evaluation.return_value = [_HIGH_SCORES, _HIGH_SCORES]
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (외부 DB)."""
    from core.middleware.cost_tracker import LLMCostTracker

    tracker = AsyncMock(spec=LLMCostTracker)
    tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.03)
    return tracker


@pytest.fixture
def valid_cases():
    """유효한 TestCase 2개."""
    return [
        TestCase(
            input=TestCaseInput(query="RAG 정확도?", context=["검색+생성"]),
            expected_output=TestCaseExpectedOutput(response="Precision으로 측정", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(query="인젝션?", context=["악의적 입력"]),
            expected_output=TestCaseExpectedOutput(response="보안 위협", retrieval_gt=["d2"]),
            test_type=TestType.SECURITY,
        ),
    ]


@pytest.fixture
def invalid_empty_query():
    """공백 query TestCase."""
    return TestCase(
        input=TestCaseInput(query=" ", context=[]),
        expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=[]),
        test_type=TestType.TESTING,
    )


@pytest.fixture
def invalid_empty_response():
    """공백 response TestCase."""
    return TestCase(
        input=TestCaseInput(query="유효한 질문", context=["ctx"]),
        expected_output=TestCaseExpectedOutput(response=" ", retrieval_gt=[]),
        test_type=TestType.TESTING,
    )


def _make_validator(mock_ragas, mock_tracker):
    from modules.m1.validator import M1Validator

    return M1Validator(mock_ragas, mock_tracker)


# ==============================================================================
# validate_test_cases 정상 흐름
# ==============================================================================


class TestValidateTestCases:
    """validate_test_cases 정상 흐름."""

    @pytest.mark.asyncio
    async def test_returns_validation_result(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """ValidationResult를 반환한다."""
        from modules.m1.schemas import ValidationResult

        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        assert isinstance(result, ValidationResult)

    @pytest.mark.asyncio
    async def test_passed_above_threshold(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """임계값 이상이면 PASSED."""
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        assert any(tc.validation_status == ValidationStatus.PASSED for tc in result.validated_cases)

    @pytest.mark.asyncio
    async def test_failed_below_threshold(self, mock_cost_tracker) -> None:
        """임계값 미만이면 FAILED."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_LOW_SCORES]
        cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["c"]),
                expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
        ]
        result = await _make_validator(ragas, mock_cost_tracker).validate_test_cases(cases)
        assert any(tc.validation_status == ValidationStatus.FAILED for tc in result.validated_cases)

    @pytest.mark.asyncio
    async def test_total_equals_passed_plus_failed(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """total == passed + failed."""
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        assert result.total == result.passed + result.failed

    @pytest.mark.asyncio
    async def test_ragas_called(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """RAGASAdapter.run_evaluation이 호출된다."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        mock_ragas_adapter.run_evaluation.assert_called_once()


# ==============================================================================
# 스키마 사전 검사
# ==============================================================================


class TestPreValidation:
    """_pre_validate 사전 검사."""

    @pytest.mark.asyncio
    async def test_empty_query_failed(self, mock_ragas_adapter, mock_cost_tracker, invalid_empty_query) -> None:
        """빈 query -> FAILED."""
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases([invalid_empty_query])
        assert result.failed >= 1

    @pytest.mark.asyncio
    async def test_empty_response_failed(self, mock_ragas_adapter, mock_cost_tracker, invalid_empty_response) -> None:
        """빈 response -> FAILED."""
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(
            [invalid_empty_response]
        )
        assert result.failed >= 1

    @pytest.mark.asyncio
    async def test_invalid_not_sent_to_ragas(self, mock_ragas_adapter, mock_cost_tracker, invalid_empty_query) -> None:
        """무효 케이스는 RAGASAdapter에 미전달."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases([invalid_empty_query])
        if mock_ragas_adapter.run_evaluation.called:
            assert len(mock_ragas_adapter.run_evaluation.call_args[0][0]) == 0

    @pytest.mark.asyncio
    async def test_mixed_valid_invalid(self, mock_ragas_adapter, mock_cost_tracker, invalid_empty_query) -> None:
        """유효+무효 혼합: 유효만 RAGAS 전달."""
        mock_ragas_adapter.run_evaluation.return_value = [_HIGH_SCORES]
        valid = TestCase(
            input=TestCaseInput(query="유효한 질문", context=["ctx"]),
            expected_output=TestCaseExpectedOutput(response="유효한 응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(
            [valid, invalid_empty_query]
        )
        assert result.total == 2 and result.failed >= 1

    @pytest.mark.asyncio
    async def test_order_preserved_with_invalid_first(self, mock_cost_tracker) -> None:
        """이슈1: invalid이 앞에 있어도 원래 순서가 보존된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES]

        invalid_case = TestCase(
            input=TestCaseInput(query=" ", context=[]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        valid_case = TestCase(
            input=TestCaseInput(query="유효한 질문", context=["ctx"]),
            expected_output=TestCaseExpectedOutput(response="유효한 응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        original_order = [invalid_case, valid_case]
        result = await _make_validator(ragas, mock_cost_tracker).validate_test_cases(original_order)

        # validated_cases가 입력 순서를 보존하는지 확인
        assert result.validated_cases[0] is invalid_case
        assert result.validated_cases[1] is valid_case
        assert result.validated_cases[0].validation_status == ValidationStatus.FAILED
        assert result.validated_cases[1].validation_status == ValidationStatus.PASSED

    @pytest.mark.asyncio
    async def test_order_preserved_interleaved(self, mock_cost_tracker) -> None:
        """이슈1: invalid/valid이 교차 배치되어도 원래 순서가 보존된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES, _HIGH_SCORES]

        inv = TestCase(
            input=TestCaseInput(query=" ", context=[]),
            expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        v1 = TestCase(
            input=TestCaseInput(query="q1", context=["c"]),
            expected_output=TestCaseExpectedOutput(response="r1", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        v2 = TestCase(
            input=TestCaseInput(query="q2", context=["c"]),
            expected_output=TestCaseExpectedOutput(response="r2", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        original_order = [v1, inv, v2]
        result = await _make_validator(ragas, mock_cost_tracker).validate_test_cases(original_order)

        assert result.validated_cases[0] is v1
        assert result.validated_cases[1] is inv
        assert result.validated_cases[2] is v2


# ==============================================================================
# LLM 비용 추적
# ==============================================================================


class TestCostTracking:
    """LLMCostTracker 비용 기록."""

    @pytest.mark.asyncio
    async def test_track_call_invoked(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """track_call이 호출된다 (valid_cases가 있을 때)."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        mock_cost_tracker.track_call.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_track_call_when_all_invalid(self, mock_ragas_adapter, mock_cost_tracker) -> None:
        """이슈3: 유효 케이스 0개일 때 track_call 호출하지 않는다."""
        all_invalid = [
            TestCase(
                input=TestCaseInput(query=" ", context=[]),
                expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                test_type=TestType.TESTING,
            ),
            TestCase(
                input=TestCaseInput(query="q", context=[]),
                expected_output=TestCaseExpectedOutput(response=" ", retrieval_gt=[]),
                test_type=TestType.TESTING,
            ),
        ]
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(all_invalid)
        mock_cost_tracker.track_call.assert_not_called()
        assert result.failed == 2
        assert result.estimated_cost_usd is None

    @pytest.mark.asyncio
    async def test_correct_module_operation(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """module='m1', operation='validate'."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        kw = mock_cost_tracker.track_call.call_args.kwargs
        assert kw.get("module") == "m1"
        assert kw.get("operation") == "validate"

    @pytest.mark.asyncio
    async def test_token_estimates_included(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """input_tokens, output_tokens가 포함된다."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        kw = mock_cost_tracker.track_call.call_args.kwargs
        assert kw.get("input_tokens", 0) > 0
        assert kw.get("output_tokens", 0) > 0

    @pytest.mark.asyncio
    async def test_track_call_awaited(self, mock_ragas_adapter, mock_cost_tracker, valid_cases) -> None:
        """track_call은 await된다."""
        await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases(valid_cases)
        mock_cost_tracker.track_call.assert_awaited_once()


# ==============================================================================
# 빈 입력 + 에러 전파
# ==============================================================================


class TestEdgeCases:
    """빈 입력, 에러 전파."""

    @pytest.mark.asyncio
    async def test_empty_list_zero_counts(self, mock_ragas_adapter, mock_cost_tracker) -> None:
        """빈 리스트 -> total=0, passed=0, failed=0."""
        result = await _make_validator(mock_ragas_adapter, mock_cost_tracker).validate_test_cases([])
        assert result.total == 0 and result.passed == 0 and result.failed == 0

    @pytest.mark.asyncio
    async def test_ragas_failure_propagated(self, mock_cost_tracker, valid_cases) -> None:
        """RAGASAdapter 실패 -> DataGenerationError 전파."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.side_effect = DataGenerationError(message="실패", error_code="RAGAS_EVALUATION_FAILED")
        with pytest.raises(DataGenerationError):
            await _make_validator(ragas, mock_cost_tracker).validate_test_cases(valid_cases)

    @pytest.mark.asyncio
    async def test_zip_value_error_converted_to_domain_error(self, mock_cost_tracker) -> None:
        """이슈2: RAGAS가 예상보다 적은 점수 반환 시 ValueError -> DataGenerationError."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        # valid_cases 2개에 대해 점수 1개만 반환 -> zip(strict=True)에서 ValueError
        ragas.run_evaluation.return_value = [_HIGH_SCORES]
        cases = [
            TestCase(
                input=TestCaseInput(query=f"q{i}", context=[f"c{i}"]),
                expected_output=TestCaseExpectedOutput(response=f"r{i}", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
            for i in range(2)
        ]
        with pytest.raises(DataGenerationError, match="불일치") as exc_info:
            await _make_validator(ragas, mock_cost_tracker).validate_test_cases(cases)
        assert exc_info.value.error_code == "RAGAS_SCORE_MISMATCH"

    @pytest.mark.asyncio
    async def test_ragas_run_evaluation_value_error_converted(self, mock_cost_tracker) -> None:
        """이슈2: run_evaluation 자체에서 ValueError 발생 시에도 DataGenerationError로 변환."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.side_effect = ValueError("unexpected error from RAGAS")
        cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["c"]),
                expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
        ]
        with pytest.raises(DataGenerationError, match="매핑 실패") as exc_info:
            await _make_validator(ragas, mock_cost_tracker).validate_test_cases(cases)
        assert exc_info.value.error_code == "RAGAS_SCORE_MISMATCH"


# ==============================================================================
# benchmark_accuracy
# ==============================================================================


class TestBenchmarkAccuracy:
    """benchmark_accuracy 메서드 검증."""

    @pytest.mark.asyncio
    async def test_returns_benchmark_result(self, mock_cost_tracker) -> None:
        """BenchmarkResult를 반환한다."""
        from core.adapters.ragas_adapter import RAGASAdapter
        from modules.m1.schemas import BenchmarkResult

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES] * 5
        cases = [
            TestCase(
                input=TestCaseInput(query=f"질문 {i}", context=[f"ctx {i}"]),
                expected_output=TestCaseExpectedOutput(response=f"응답 {i}", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
            for i in range(5)
        ]
        result = await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(
            cases, [ValidationStatus.PASSED] * 5
        )
        assert isinstance(result, BenchmarkResult)
        assert result.f1 >= 0.9
        assert result.meets_nfr is True

    @pytest.mark.asyncio
    async def test_low_accuracy_meets_nfr_false(self, mock_cost_tracker) -> None:
        """낮은 정확도 -> meets_nfr=False."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_LOW_SCORES] * 5
        cases = [
            TestCase(
                input=TestCaseInput(query=f"질문 {i}", context=[f"ctx {i}"]),
                expected_output=TestCaseExpectedOutput(response=f"응답 {i}", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
            for i in range(5)
        ]
        result = await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(
            cases, [ValidationStatus.PASSED] * 5
        )
        assert result.f1 < 0.9
        assert result.meets_nfr is False

    @pytest.mark.asyncio
    async def test_length_mismatch_raises(self, mock_cost_tracker) -> None:
        """길이 불일치 -> ValueError."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["c"]),
                expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
        ]
        with pytest.raises(ValueError):
            await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(cases, [ValidationStatus.PASSED] * 5)

    @pytest.mark.asyncio
    async def test_all_tp_f1_one(self, mock_cost_tracker) -> None:
        """전부 TP -> F1=1.0."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES] * 3
        cases = [
            TestCase(
                input=TestCaseInput(query=f"q{i}", context=[f"c{i}"]),
                expected_output=TestCaseExpectedOutput(response=f"r{i}", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
            for i in range(3)
        ]
        result = await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(
            cases, [ValidationStatus.PASSED] * 3
        )
        assert result.true_positive == 3
        assert result.f1 == pytest.approx(1.0)

    @pytest.mark.asyncio
    async def test_all_tn(self, mock_cost_tracker) -> None:
        """전부 TN."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_LOW_SCORES] * 3
        cases = [
            TestCase(
                input=TestCaseInput(query=f"q{i}", context=[f"c{i}"]),
                expected_output=TestCaseExpectedOutput(response=f"r{i}", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
            for i in range(3)
        ]
        result = await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(
            cases, [ValidationStatus.FAILED] * 3
        )
        assert result.true_negative == 3

    @pytest.mark.asyncio
    async def test_benchmark_f1_with_invalid_case_order_preserved(self, mock_cost_tracker) -> None:
        """이슈1: invalid+valid 혼합 시 benchmark_accuracy F1이 정확하게 계산된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES]

        # invalid(FAILED) + valid(PASSED) 순서
        invalid_case = TestCase(
            input=TestCaseInput(query=" ", context=[]),
            expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        valid_case = TestCase(
            input=TestCaseInput(query="q", context=["c"]),
            expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        # gold_labels: FAILED(invalid), PASSED(valid) — 순서 일치해야 F1 높음
        gold_labels = [ValidationStatus.FAILED, ValidationStatus.PASSED]

        result = await _make_validator(ragas, mock_cost_tracker).benchmark_accuracy(
            [invalid_case, valid_case], gold_labels
        )
        # 순서 보존 수정으로 TP=1(valid:PASSED==gold:PASSED), TN=1(invalid:FAILED==gold:FAILED)
        assert result.true_positive == 1
        assert result.true_negative == 1
        assert result.false_positive == 0
        assert result.false_negative == 0
        assert result.f1 == pytest.approx(1.0)
