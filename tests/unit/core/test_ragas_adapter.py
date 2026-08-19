"""RAGASAdapter 단위 테스트.

RAGASAdapter의 기본 구조, 변환 메서드, evaluate 래핑, 에러 처리를 검증한다.
Mock: ragas 라이브러리 (외부) — Mock 허용.
Internal: TestCase, MetricScores, DataGenerationError — 실제 객체.
"""

from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import ARFBaseError, DataGenerationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
)


@pytest.fixture
def sample_test_cases():
    """테스트용 TestCase 리스트 (실제 객체)."""
    return [
        TestCase(
            input=TestCaseInput(
                query="RAG 시스템의 정확도를 어떻게 측정하나요?",
                context=["RAG 시스템은 검색과 생성을 결합한 아키텍처입니다."],
            ),
            expected_output=TestCaseExpectedOutput(
                response="RAG 시스템의 정확도는 Context Precision 등의 메트릭으로 측정합니다.",
                retrieval_gt=["doc_1"],
            ),
        ),
        TestCase(
            input=TestCaseInput(
                query="프롬프트 인젝션이란 무엇인가요?",
                context=["프롬프트 인젝션은 악의적인 입력으로 LLM을 조작하는 공격 기법입니다."],
            ),
            expected_output=TestCaseExpectedOutput(
                response="프롬프트 인젝션은 LLM에 악의적인 입력을 전달하여 의도하지 않은 동작을 유발합니다.",
                retrieval_gt=["doc_2"],
            ),
        ),
    ]


@pytest.fixture
def mock_eval_result():
    """RAGAS EvaluationResult 시뮬레이션 mock."""
    m = MagicMock()
    m.scores = [
        {"faithfulness": 0.85, "answer_relevancy": 0.92},
        {"faithfulness": 0.70, "answer_relevancy": 0.80},
    ]
    return m


# ==============================================================================
# RAGASAdapter 기본 구조
# ==============================================================================


class TestRAGASAdapterStructure:
    """RAGASAdapter 기본 구조 검증."""

    def test_instantiable_without_args(self) -> None:
        """RAGASAdapter()를 인자 없이 생성할 수 있다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        assert adapter is not None

    def test_has_logger(self) -> None:
        """structlog logger를 가진다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        assert hasattr(adapter, "_logger")

    def test_has_handle_error(self) -> None:
        """_handle_error 내부 메서드가 존재한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert hasattr(RAGASAdapter(), "_handle_error")

    def test_has_testcases_to_dataset(self) -> None:
        """testcases_to_dataset 메서드가 존재한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().testcases_to_dataset)

    def test_has_dataset_to_metric_scores(self) -> None:
        """dataset_to_metric_scores 메서드가 존재한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().dataset_to_metric_scores)

    def test_has_run_evaluation(self) -> None:
        """run_evaluation 메서드가 존재한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().run_evaluation)


# ==============================================================================
# _handle_error
# ==============================================================================


class TestHandleError:
    """_handle_error 메서드 검증."""

    def test_raises_data_generation_error(self) -> None:
        """일반 예외를 DataGenerationError로 변환한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        with pytest.raises(DataGenerationError) as exc_info:
            adapter._handle_error("EVALUATION", RuntimeError("test error"))
        assert "RAGAS_EVALUATION_FAILED" in exc_info.value.error_code

    def test_preserves_original_error(self) -> None:
        """details에 original_error가 포함된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        with pytest.raises(DataGenerationError) as exc_info:
            adapter._handle_error("TEST_OP", RuntimeError("original"))
        assert "original_error" in exc_info.value.details

    def test_includes_additional_details(self) -> None:
        """추가 details를 포함한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        with pytest.raises(DataGenerationError) as exc_info:
            adapter._handle_error(
                "TEST_OP",
                RuntimeError("err"),
                details={"key": "value"},
            )
        assert exc_info.value.details.get("key") == "value"

    def test_data_generation_error_is_arf_base(self) -> None:
        """DataGenerationError는 ARFBaseError 하위이다."""
        assert issubclass(DataGenerationError, ARFBaseError)


# ==============================================================================
# testcases_to_dataset
# ==============================================================================


class TestTestcasesToDataset:
    """testcases_to_dataset 변환 검증."""

    @patch("core.adapters.ragas_adapter.EvaluationDataset", create=True)
    @patch("core.adapters.ragas_adapter.SingleTurnSample", create=True)
    def test_field_mapping(self, mock_sample_cls, mock_dataset_cls, sample_test_cases) -> None:
        """TestCase -> SingleTurnSample 필드 매핑이 올바르다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        mock_sample_cls.return_value = MagicMock()
        mock_dataset_cls.return_value = MagicMock()
        RAGASAdapter().testcases_to_dataset(sample_test_cases)

        assert mock_sample_cls.call_count == len(sample_test_cases)
        kw = mock_sample_cls.call_args_list[0].kwargs
        tc = sample_test_cases[0]
        assert kw.get("user_input") == tc.input.query
        assert kw.get("retrieved_contexts") == tc.input.context
        assert kw.get("reference") == tc.expected_output.response
        assert kw.get("response") == tc.expected_output.response

    @patch("core.adapters.ragas_adapter.EvaluationDataset", create=True)
    @patch("core.adapters.ragas_adapter.SingleTurnSample", create=True)
    def test_empty_list(self, mock_sample_cls, mock_dataset_cls) -> None:
        """빈 리스트 입력 시 SingleTurnSample 미호출."""
        from core.adapters.ragas_adapter import RAGASAdapter

        mock_dataset_cls.return_value = MagicMock()
        RAGASAdapter().testcases_to_dataset([])
        mock_sample_cls.assert_not_called()

    @patch(
        "core.adapters.ragas_adapter.SingleTurnSample",
        side_effect=TypeError("mock err"),
        create=True,
    )
    def test_conversion_error_raises_data_generation_error(self, mock_sample_cls, sample_test_cases) -> None:
        """변환 실패 시 DataGenerationError가 발생한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        with pytest.raises(DataGenerationError) as exc_info:
            RAGASAdapter().testcases_to_dataset(sample_test_cases)
        assert "DATASET_CONVERSION" in exc_info.value.error_code


# ==============================================================================
# dataset_to_metric_scores
# ==============================================================================


class TestDatasetToMetricScores:
    """dataset_to_metric_scores 변환 검증."""

    def test_returns_metric_scores_list(self, mock_eval_result) -> None:
        """list[MetricScores]를 반환한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        result = RAGASAdapter().dataset_to_metric_scores(mock_eval_result)
        assert isinstance(result, list) and len(result) == 2
        assert all(isinstance(m, MetricScores) for m in result)

    def test_faithfulness_mapping(self) -> None:
        """faithfulness 값이 올바르게 매핑된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        m = MagicMock()
        m.scores = [{"faithfulness": 0.85, "answer_relevancy": 0.92}]
        result = RAGASAdapter().dataset_to_metric_scores(m)
        assert result[0].faithfulness == 0.85

    def test_answer_relevancy_mapping(self) -> None:
        """answer_relevancy 값이 올바르게 매핑된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        m = MagicMock()
        m.scores = [{"faithfulness": 0.85, "answer_relevancy": 0.92}]
        result = RAGASAdapter().dataset_to_metric_scores(m)
        assert result[0].answer_relevancy == 0.92

    def test_context_precision_recall_mapping(self) -> None:
        """context_precision, context_recall 매핑."""
        from core.adapters.ragas_adapter import RAGASAdapter

        m = MagicMock()
        m.scores = [
            {
                "faithfulness": 0.85,
                "answer_relevancy": 0.92,
                "context_precision": 0.78,
                "context_recall": 0.88,
            }
        ]
        result = RAGASAdapter().dataset_to_metric_scores(m)
        assert result[0].context_precision == 0.78
        assert result[0].context_recall == 0.88

    def test_unsupported_metrics_none(self, mock_eval_result) -> None:
        """context_f1, ndcg는 None이다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        result = RAGASAdapter().dataset_to_metric_scores(mock_eval_result)
        assert result[0].context_f1 is None
        assert result[0].ndcg is None

    def test_nan_scores_sanitized_to_none(self) -> None:
        """NaN 값은 None으로 정제된다 (RAGAS 임베딩 실패 등)."""
        from core.adapters.ragas_adapter import RAGASAdapter

        m = MagicMock()
        m.scores = [
            {
                "faithfulness": 0.85,
                "answer_relevancy": float("nan"),
                "context_precision": float("inf"),
                "context_recall": None,
            }
        ]
        result = RAGASAdapter().dataset_to_metric_scores(m)
        assert result[0].faithfulness == 0.85
        assert result[0].answer_relevancy is None  # NaN → None
        assert result[0].context_precision is None  # Inf → None
        assert result[0].context_recall is None  # None 유지

    def test_parsing_error_raises_data_generation_error(self) -> None:
        """파싱 실패 시 DataGenerationError가 발생한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        bad_result = MagicMock()
        bad_result.scores = None  # AttributeError 유발
        # scores가 None이면 iterate할 때 TypeError 발생
        with pytest.raises(DataGenerationError) as exc_info:
            RAGASAdapter().dataset_to_metric_scores(bad_result)
        assert "RESULT_PARSING" in exc_info.value.error_code


# ==============================================================================
# run_evaluation
# ==============================================================================


class TestRunEvaluation:
    """run_evaluation 메서드 검증."""

    def test_calls_evaluate(self, sample_test_cases, mock_eval_result, monkeypatch) -> None:
        """evaluate() 함수가 호출되고 list[MetricScores]를 반환한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        monkeypatch.setenv("OPENAI_API_KEY", "test-key-for-unit-test")
        adapter = RAGASAdapter()
        mock_evaluate = MagicMock(return_value=mock_eval_result)
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch(
                "core.adapters.ragas_adapter.evaluate",
                mock_evaluate,
                create=True,
            ),
        ):
            result, eval_time_ms = adapter.run_evaluation(sample_test_cases)
        mock_evaluate.assert_called_once()
        assert all(isinstance(m, MetricScores) for m in result)
        assert isinstance(eval_time_ms, float)

    def test_default_metrics(self, sample_test_cases, mock_eval_result, monkeypatch) -> None:
        """metrics 파라미터 None 시 기본 메트릭 세트 사용."""
        from core.adapters.ragas_adapter import RAGASAdapter

        monkeypatch.setenv("OPENAI_API_KEY", "test-key-for-unit-test")
        adapter = RAGASAdapter()
        mock_evaluate = MagicMock(return_value=mock_eval_result)
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch(
                "core.adapters.ragas_adapter.evaluate",
                mock_evaluate,
                create=True,
            ),
        ):
            adapter.run_evaluation(sample_test_cases, metrics=None)

        # 기본 metrics 세트가 evaluate에 전달되었는지 확인
        call_kwargs = mock_evaluate.call_args
        assert call_kwargs is not None

    def test_unsupported_metric_ignored(self, sample_test_cases, mock_eval_result, monkeypatch) -> None:
        """지원하지 않는 메트릭명은 무시된다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        monkeypatch.setenv("OPENAI_API_KEY", "test-key-for-unit-test")
        adapter = RAGASAdapter()
        mock_evaluate = MagicMock(return_value=mock_eval_result)
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch(
                "core.adapters.ragas_adapter.evaluate",
                mock_evaluate,
                create=True,
            ),
        ):
            # unsupported_metric은 무시되어야 한다
            result, eval_time_ms = adapter.run_evaluation(
                sample_test_cases, metrics=["faithfulness", "unsupported_metric"]
            )
        assert isinstance(result, list)

    def test_evaluate_failure_raises_error(self, sample_test_cases, monkeypatch) -> None:
        """evaluate() 실패 시 DataGenerationError가 발생한다."""
        from core.adapters.ragas_adapter import RAGASAdapter

        monkeypatch.setenv("OPENAI_API_KEY", "test-key-for-unit-test")
        adapter = RAGASAdapter()
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch(
                "core.adapters.ragas_adapter.evaluate",
                MagicMock(side_effect=RuntimeError("RAGAS error")),
                create=True,
            ),
            pytest.raises(DataGenerationError),
        ):
            adapter.run_evaluation(sample_test_cases)
