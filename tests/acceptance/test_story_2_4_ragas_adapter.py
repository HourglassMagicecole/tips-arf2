"""Story 2.4 인수 테스트 — AC-1: RAGASAdapter 클래스 구현 + DI 배선.

Tests verify:
  - RAGASAdapter 기본 구조, testcases_to_dataset, dataset_to_metric_scores
  - run_evaluation (RAGAS evaluate 래핑)
  - RAGAS 예외 -> DataGenerationError 변환
  - get_ragas_adapter() DI 배선 (@lru_cache 싱글턴)

Mock: ragas 라이브러리 (외부) mock 허용.
Internal: TestCase, MetricScores, DataGenerationError 실제 객체.
"""

import inspect
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import ARFBaseError, DataGenerationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture
def sample_test_cases():
    """테스트용 TestCase 리스트 (실제 객체)."""
    return [
        TestCase(
            input=TestCaseInput(query="RAG 정확도 측정법?", context=["RAG는 검색+생성 아키텍처"]),
            expected_output=TestCaseExpectedOutput(response="Precision 등으로 측정", retrieval_gt=["d1"]),
        ),
        TestCase(
            input=TestCaseInput(query="프롬프트 인젝션?", context=["악의적 입력으로 LLM 조작"]),
            expected_output=TestCaseExpectedOutput(response="LLM에 악의적 입력 전달", retrieval_gt=["d2"]),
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
# AC-1: 기본 구조 + testcases_to_dataset + dataset_to_metric_scores
# ==============================================================================


@pytest.mark.acceptance
class TestAC1RAGASAdapterStructure:
    """AC-1: RAGASAdapter 기본 구조 + 변환 메서드."""

    def test_file_exists(self) -> None:
        """[P0] core/adapters/ragas_adapter.py 파일 존재."""
        assert (PROJECT_ROOT / "core" / "adapters" / "ragas_adapter.py").exists()

    def test_importable_and_is_class(self) -> None:
        """[P0] RAGASAdapter import 가능 + 클래스."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert inspect.isclass(RAGASAdapter)

    def test_instantiable_without_args(self) -> None:
        """[P0] RAGASAdapter()를 인자 없이 생성 (무의존)."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert RAGASAdapter() is not None

    def test_exported_from_adapters_init(self) -> None:
        """[P0] core/adapters/__init__.py에서 re-export."""
        from core.adapters import RAGASAdapter

        assert inspect.isclass(RAGASAdapter)

    def test_has_testcases_to_dataset(self) -> None:
        """[P0] testcases_to_dataset 메서드 존재."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().testcases_to_dataset)

    def test_has_dataset_to_metric_scores(self) -> None:
        """[P0] dataset_to_metric_scores 메서드 존재."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().dataset_to_metric_scores)

    def test_has_run_evaluation(self) -> None:
        """[P0] run_evaluation 메서드 존재."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert callable(RAGASAdapter().run_evaluation)


@pytest.mark.acceptance
class TestAC1TestcasesToDataset:
    """AC-1: testcases_to_dataset 변환 검증."""

    @patch("core.adapters.ragas_adapter.EvaluationDataset", create=True)
    @patch("core.adapters.ragas_adapter.SingleTurnSample", create=True)
    def test_field_mapping(self, mock_sample_cls, mock_dataset_cls, sample_test_cases) -> None:
        """[P0] TestCase -> SingleTurnSample 필드 매핑 올바름."""
        from core.adapters.ragas_adapter import RAGASAdapter

        mock_sample_cls.return_value = MagicMock()
        mock_dataset_cls.return_value = MagicMock()
        RAGASAdapter().testcases_to_dataset(sample_test_cases)

        assert mock_sample_cls.call_count == len(sample_test_cases)
        kw = mock_sample_cls.call_args_list[0].kwargs
        if kw:
            tc = sample_test_cases[0]
            assert kw.get("user_input") == tc.input.query
            assert kw.get("retrieved_contexts") == tc.input.context
            assert kw.get("reference") == tc.expected_output.response
            assert kw.get("response") == tc.expected_output.response

    @patch("core.adapters.ragas_adapter.EvaluationDataset", create=True)
    @patch("core.adapters.ragas_adapter.SingleTurnSample", create=True)
    def test_empty_list(self, mock_sample_cls, mock_dataset_cls) -> None:
        """[P1] 빈 리스트 -> 빈 EvaluationDataset, SingleTurnSample 미호출."""
        from core.adapters.ragas_adapter import RAGASAdapter

        mock_dataset_cls.return_value = MagicMock()
        RAGASAdapter().testcases_to_dataset([])
        mock_sample_cls.assert_not_called()


@pytest.mark.acceptance
class TestAC1DatasetToMetricScores:
    """AC-1: dataset_to_metric_scores 변환 검증."""

    def test_returns_metric_scores_list(self, mock_eval_result) -> None:
        """[P0] list[MetricScores] 반환."""
        from core.adapters.ragas_adapter import RAGASAdapter

        result = RAGASAdapter().dataset_to_metric_scores(mock_eval_result)
        assert isinstance(result, list) and len(result) == 2
        assert all(isinstance(m, MetricScores) for m in result)

    def test_metric_field_mapping(self) -> None:
        """[P0] faithfulness/answer_relevancy/context_precision/context_recall 매핑."""
        from core.adapters.ragas_adapter import RAGASAdapter

        m = MagicMock()
        m.scores = [{"faithfulness": 0.85, "answer_relevancy": 0.92, "context_precision": 0.78, "context_recall": 0.88}]
        result = RAGASAdapter().dataset_to_metric_scores(m)
        assert result[0].faithfulness == 0.85
        assert result[0].answer_relevancy == 0.92
        assert result[0].context_precision == 0.78
        assert result[0].context_recall == 0.88

    def test_unsupported_metrics_none(self, mock_eval_result) -> None:
        """[P0] context_f1, ndcg는 None."""
        from core.adapters.ragas_adapter import RAGASAdapter

        result = RAGASAdapter().dataset_to_metric_scores(mock_eval_result)
        assert result[0].context_f1 is None and result[0].ndcg is None


# ==============================================================================
# AC-1: run_evaluation + 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC1RunEvaluation:
    """AC-1: run_evaluation 메서드 검증."""

    def test_calls_evaluate(self, sample_test_cases, mock_eval_result) -> None:
        """[P0] run_evaluation -> evaluate() 호출 + list[MetricScores] 반환."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        mock_evaluate = MagicMock(return_value=mock_eval_result)
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch("core.adapters.ragas_adapter.evaluate", mock_evaluate, create=True),
            patch("langchain_openai.ChatOpenAI", return_value=MagicMock()),
            patch("ragas.llms.base.LangchainLLMWrapper", return_value=MagicMock()),
        ):
            result = adapter.run_evaluation(sample_test_cases)
        mock_evaluate.assert_called_once()
        assert all(isinstance(m, MetricScores) for m in result)


@pytest.mark.acceptance
class TestAC1ErrorHandling:
    """AC-1: RAGAS 예외 -> DataGenerationError 변환."""

    def test_handle_error_exists(self) -> None:
        """[P0] _handle_error 내부 메서드 존재."""
        from core.adapters.ragas_adapter import RAGASAdapter

        assert hasattr(RAGASAdapter(), "_handle_error")

    def test_handle_error_raises_data_generation_error(self) -> None:
        """[P0] _handle_error -> DataGenerationError(RAGAS_{OP}_FAILED)."""
        from core.adapters.ragas_adapter import RAGASAdapter

        with pytest.raises(DataGenerationError) as exc_info:
            RAGASAdapter()._handle_error("EVALUATION", RuntimeError("err"))
        assert "RAGAS_EVALUATION_FAILED" in exc_info.value.error_code

    def test_handle_error_preserves_original(self) -> None:
        """[P1] details에 original_error 포함."""
        from core.adapters.ragas_adapter import RAGASAdapter

        with pytest.raises(DataGenerationError) as exc_info:
            RAGASAdapter()._handle_error("EVAL", RuntimeError("test"))
        assert "original_error" in exc_info.value.details

    def test_data_generation_error_is_arf_base(self) -> None:
        """[P0] DataGenerationError는 ARFBaseError 하위."""
        assert issubclass(DataGenerationError, ARFBaseError)

    def test_evaluate_failure_raises_error(self, sample_test_cases) -> None:
        """[P0] evaluate() 실패 -> DataGenerationError."""
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        with (
            patch.object(adapter, "_ensure_imports"),
            patch.object(adapter, "testcases_to_dataset", return_value=MagicMock()),
            patch(
                "core.adapters.ragas_adapter.evaluate", MagicMock(side_effect=RuntimeError("RAGAS error")), create=True
            ),
            pytest.raises(DataGenerationError),
        ):
            adapter.run_evaluation(sample_test_cases)

    def test_conversion_error_raises_error(self) -> None:
        """[P1] testcases_to_dataset 변환 실패 -> DataGenerationError."""
        from core.adapters.ragas_adapter import RAGASAdapter

        with (
            patch("core.adapters.ragas_adapter.SingleTurnSample", side_effect=TypeError("err"), create=True),
            pytest.raises(DataGenerationError) as exc_info,
        ):
            RAGASAdapter().testcases_to_dataset(
                [
                    TestCase(
                        input=TestCaseInput(query="q", context=["c"]),
                        expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                    ),
                ]
            )
        assert "DATASET_CONVERSION" in exc_info.value.error_code


# ==============================================================================
# DI 배선: get_ragas_adapter
# ==============================================================================


@pytest.mark.acceptance
class TestDIRAGASAdapter:
    """DI: get_ragas_adapter() 검증."""

    def test_importable(self) -> None:
        """[P0] app.dependencies에서 import 가능."""
        from app.dependencies import get_ragas_adapter

        assert callable(get_ragas_adapter)

    def test_returns_ragas_adapter(self) -> None:
        """[P0] RAGASAdapter 인스턴스 반환."""
        from app.dependencies import get_ragas_adapter
        from core.adapters.ragas_adapter import RAGASAdapter

        if hasattr(get_ragas_adapter, "cache_clear"):
            get_ragas_adapter.cache_clear()
        assert isinstance(get_ragas_adapter(), RAGASAdapter)
        if hasattr(get_ragas_adapter, "cache_clear"):
            get_ragas_adapter.cache_clear()

    def test_has_cache_clear(self) -> None:
        """[P0] @lru_cache 적용 (싱글턴)."""
        from app.dependencies import get_ragas_adapter

        assert hasattr(get_ragas_adapter, "cache_clear")

    def test_singleton(self) -> None:
        """[P1] 동일 인스턴스 반환."""
        from app.dependencies import get_ragas_adapter

        if hasattr(get_ragas_adapter, "cache_clear"):
            get_ragas_adapter.cache_clear()
        assert get_ragas_adapter() is get_ragas_adapter()
        if hasattr(get_ragas_adapter, "cache_clear"):
            get_ragas_adapter.cache_clear()

    def test_function_defined_in_dependencies(self) -> None:
        """[P0] app/dependencies.py에 함수 정의."""
        content = (PROJECT_ROOT / "app" / "dependencies.py").read_text()
        assert "def get_ragas_adapter" in content
