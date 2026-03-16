"""RAGAS 어댑터.

RAGAS v0.4.3의 평가 기능을 래핑하여
내부 스키마(TestCase, MetricScores)와 RAGAS 형식 간 변환을 제공한다.

사용 규칙:
    - ragas import는 이 파일에서만 수행 (fatal_implications #1)
    - RAGAS 형식은 어댑터 내부에서만 다루고 외부로는 TestCase/MetricScores만 노출 (#3)
    - 모든 예외는 DataGenerationError(ARFBaseError 하위)로 변환 (#5)
    - modules/에서 직접 import 금지 — DI를 통해 주입받아 사용
"""

from __future__ import annotations

import math

import structlog

from core.exceptions import DataGenerationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import TestCase

# RAGAS 라이브러리 lazy import — 메서드 내부에서 수행
# 모듈 레벨에서는 import하지 않음 (테스트 환경에서 ragas 미설치 대응)

# 아래는 mock patching을 위한 모듈 레벨 이름 바인딩
# 실제 import는 _ensure_imports()에서 수행
SingleTurnSample = None  # type: ignore[assignment]
EvaluationDataset = None  # type: ignore[assignment]
evaluate = None  # type: ignore[assignment]


class RAGASAdapter:
    """RAGAS v0.4.3 어댑터.

    TestCase ↔ RAGAS SingleTurnSample/EvaluationDataset 변환 및
    evaluate() 함수 래핑을 제공한다.

    무의존 생성: RAGASAdapter()로 인자 없이 생성 가능.
    RAGAS 라이브러리는 lazy import하여 테스트 환경에서도 동작한다.
    """

    # 지원 메트릭 맵: 메트릭 이름 → (import 경로, 클래스명)
    _SUPPORTED_METRICS: dict[str, tuple[str, str]] = {
        "faithfulness": ("ragas.metrics", "Faithfulness"),
        "answer_relevancy": ("ragas.metrics", "AnswerRelevancy"),
        "context_precision": ("ragas.metrics", "ContextPrecision"),
        "context_recall": ("ragas.metrics", "ContextRecall"),
    }

    # 기본 메트릭 세트 (M1 품질 검증용)
    _DEFAULT_METRICS: list[str] = ["faithfulness", "answer_relevancy"]

    def __init__(self) -> None:
        """RAGASAdapter를 초기화한다."""
        self._logger = structlog.get_logger(__name__)
        self._ragas_llm: object | None = None

    def _handle_error(
        self,
        operation: str,
        error: Exception,
        details: dict | None = None,
    ) -> None:
        """RAGAS 관련 예외를 DataGenerationError로 변환하여 raise한다.

        Args:
            operation: 실패한 작업명 (EVALUATION, DATASET_CONVERSION 등)
            error: 원본 예외
            details: 추가 컨텍스트 정보

        Raises:
            DataGenerationError: 변환된 도메인 예외
        """
        error_details: dict = {"original_error": str(error)}
        if details:
            error_details.update(details)

        self._logger.error(
            "ragas_operation_failed",
            operation=operation,
            error=str(error),
        )
        raise DataGenerationError(
            message=f"RAGAS {operation} 실패: {error}",
            error_code=f"RAGAS_{operation}_FAILED",
            details=error_details,
        ) from error

    def _ensure_imports(self) -> None:
        """RAGAS 라이브러리를 lazy import한다.

        모듈 레벨 변수에 바인딩하여 mock patching을 지원한다.
        """
        global SingleTurnSample, EvaluationDataset, evaluate  # noqa: PLW0603
        if SingleTurnSample is None:
            try:
                from ragas import (
                    EvaluationDataset,  # noqa: N813
                    evaluate,
                )
                from ragas.dataset_schema import (  # noqa: N813
                    SingleTurnSample,
                )
            except ImportError:
                self._logger.warning("ragas library not installed")

    def testcases_to_dataset(
        self,
        cases: list[TestCase],
        actual_responses: list[str] | None = None,
    ) -> object:
        """TestCase 리스트를 RAGAS EvaluationDataset으로 변환한다.

        Args:
            cases: 변환할 TestCase 리스트
            actual_responses: Agent의 실제 응답 리스트. None이면 expected_output.response를 사용 (폴백).

        Returns:
            EvaluationDataset 객체

        Raises:
            DataGenerationError: 변환 실패 시
        """
        self._ensure_imports()
        try:
            samples = []
            for i, tc in enumerate(cases):
                response = (
                    actual_responses[i]
                    if actual_responses and i < len(actual_responses)
                    else tc.expected_output.response
                )
                sample = SingleTurnSample(
                    user_input=tc.input.query,
                    retrieved_contexts=tc.input.context,
                    reference=tc.expected_output.response,
                    response=response,
                )
                samples.append(sample)

            dataset = EvaluationDataset(samples=samples)
            self._logger.info(
                "testcases_to_dataset_success",
                count=len(cases),
            )
            return dataset
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("DATASET_CONVERSION", e)

    @staticmethod
    def _sanitize_score(value: object) -> float | None:
        """RAGAS 메트릭 점수를 정제한다.

        NaN, Inf 등 비정상 값을 None으로 변환한다.
        RAGAS가 메트릭 계산 실패 시 NaN을 반환할 수 있으며,
        이는 MetricScores의 0.0~1.0 범위 검증을 통과하지 못한다.

        Args:
            value: RAGAS가 반환한 점수 값

        Returns:
            유효한 float 또는 None
        """
        if value is None:
            return None
        try:
            f = float(value)
            if math.isnan(f) or math.isinf(f):
                return None
            return f
        except (TypeError, ValueError):
            return None

    def dataset_to_metric_scores(self, ragas_result: object) -> list[MetricScores]:
        """RAGAS EvaluationResult에서 MetricScores 리스트를 추출한다.

        Args:
            ragas_result: RAGAS evaluate() 반환값 (EvaluationResult)

        Returns:
            MetricScores 리스트

        Raises:
            DataGenerationError: 파싱 실패 시
        """
        try:
            metric_scores_list: list[MetricScores] = []
            for score_dict in ragas_result.scores:  # type: ignore[union-attr]
                metric_scores = MetricScores(
                    faithfulness=self._sanitize_score(score_dict.get("faithfulness")),
                    answer_relevancy=self._sanitize_score(score_dict.get("answer_relevancy")),
                    context_precision=self._sanitize_score(score_dict.get("context_precision")),
                    context_recall=self._sanitize_score(score_dict.get("context_recall")),
                    context_f1=None,  # RAGAS에서 미지원
                    ndcg=None,  # RAGAS에서 미지원
                )
                metric_scores_list.append(metric_scores)

            self._logger.info(
                "dataset_to_metric_scores_success",
                count=len(metric_scores_list),
            )
            return metric_scores_list
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("RESULT_PARSING", e)
            return []  # unreachable, for type checker

    def _set_embeddings(self, metric_instances: list) -> None:
        """embeddings 속성이 있는 메트릭에 LangchainEmbeddingsWrapper를 설정한다."""
        try:
            from langchain_openai import OpenAIEmbeddings as LCOpenAIEmbeddings
            from ragas.embeddings.base import LangchainEmbeddingsWrapper

            wrapper = LangchainEmbeddingsWrapper(LCOpenAIEmbeddings())
            for metric in metric_instances:
                if hasattr(metric, "embeddings") and metric.embeddings is None:
                    metric.embeddings = wrapper
        except Exception as e:
            self._logger.warning("embeddings_init_skipped", error=str(e))

    def _get_metrics(self, metric_names: list[str] | None = None) -> list:
        """메트릭 인스턴스 리스트를 생성한다.

        Args:
            metric_names: 사용할 메트릭 이름 목록. None이면 기본 세트 사용.

        Returns:
            메트릭 인스턴스 리스트
        """
        import importlib

        names = metric_names or self._DEFAULT_METRICS
        metrics = []
        for name in names:
            if name not in self._SUPPORTED_METRICS:
                self._logger.warning(
                    "unsupported_metric_ignored",
                    metric_name=name,
                )
                continue
            module_path, class_name = self._SUPPORTED_METRICS[name]
            try:
                module = importlib.import_module(module_path)
                metric_cls = getattr(module, class_name)
                metrics.append(metric_cls())
            except (ImportError, AttributeError) as e:
                self._logger.warning(
                    "metric_import_failed",
                    metric_name=name,
                    error=str(e),
                )
        return metrics

    def run_evaluation(
        self,
        cases: list[TestCase],
        metrics: list[str] | None = None,
        actual_responses: list[str] | None = None,
    ) -> list[MetricScores]:
        """TestCase 리스트에 대해 RAGAS 평가를 실행한다.

        Args:
            cases: 평가할 TestCase 리스트
            metrics: 사용할 메트릭 이름 목록. None이면 기본 세트.
            actual_responses: Agent의 실제 응답 리스트. None이면 expected_output 사용 (폴백).

        Returns:
            MetricScores 리스트

        Raises:
            DataGenerationError: 평가 실패 시
        """
        self._ensure_imports()
        try:
            dataset = self.testcases_to_dataset(cases, actual_responses=actual_responses)
            metric_instances = self._get_metrics(metrics)

            # RAGAS v0.4.3 호환: embeddings가 필요한 메트릭에
            # LangchainEmbeddingsWrapper를 명시 설정.
            # RAGAS 자체 OpenAIEmbeddings에는 embed_query()가 없어서
            # 자동 초기화 시 AttributeError가 발생한다.
            self._set_embeddings(metric_instances)

            self._logger.info(
                "run_evaluation_start",
                case_count=len(cases),
                metric_count=len(metric_instances),
            )

            # RAGAS 내부 LLM을 lazy 초기화하여 재사용한다.
            # 매 호출마다 생성하면 httpx AsyncClient가 이벤트 루프 종료 후
            # GC될 때 'Event loop is closed' 에러가 발생한다.
            if self._ragas_llm is None:
                from langchain_openai import ChatOpenAI as LCChatOpenAI
                from ragas.llms.base import LangchainLLMWrapper

                from core.config import get_settings

                self._ragas_llm = LangchainLLMWrapper(
                    LCChatOpenAI(model=get_settings().default_llm_model, max_tokens=8192)
                )

            ragas_result = evaluate(
                dataset=dataset,
                metrics=metric_instances,
                llm=self._ragas_llm,
            )

            result = self.dataset_to_metric_scores(ragas_result)
            self._logger.info(
                "run_evaluation_complete",
                result_count=len(result),
            )
            return result
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("EVALUATION", e)
            return []  # unreachable, for type checker
