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
import os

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

# ==============================================================================
# perf_20260813_eval_latency: 평가 지연 단축
#
# 동시 실행 상한. RAGAS 기본 RunConfig는 max_workers=16이라 (케이스 x 메트릭)
# 잡이 16개를 넘으면 파도로 나뉘어 실행된다. 10케이스 x 3메트릭 = 30잡을
# 한 파도로 처리하기 위해 상향한다.
# ==============================================================================
DEFAULT_MAX_WORKERS = 32

# faithfulness는 RAGAS 원본 그대로 쓴다 (perf_20260813_eval_latency).
# 두 가지를 시도했다가 모두 되돌렸다 — 속도는 벌지만 판정이 망가진다:
#   - 프롬프트 슬림화(few-shot/reason 제거): 3.6s->2.0s, 그러나 명백한 오답 3건의
#     점수가 [0,0,0]x3회(원본) -> [0.92,0.57,0] [0.53,1.0,0] [0.23,1.0,1.0]로 무너짐.
#     reason 필드가 chain-of-thought 역할을 하고 있었다.
#   - statement 분해 + NLI 판정을 LLM 1회로 합치기: 9.9s->7.4s, 그러나 같은 오답의
#     faithfulness가 5회 중 2회 1.0으로 뒤집힘(원본은 5회 모두 0.0).
# 2단 호출은 RAGAS의 설계 의도이며 그럴 이유가 있었다. 건드리지 말 것.


def _resolve_max_workers() -> int:
    """RAGAS 동시 실행 상한을 환경변수에서 읽는다."""
    try:
        return int(os.getenv("RAGAS_MAX_WORKERS", str(DEFAULT_MAX_WORKERS)))
    except ValueError:
        return DEFAULT_MAX_WORKERS


def _nonblocking_embeddings_enabled() -> bool:
    """answer_relevancy 임베딩 비블로킹화 여부 (RAGAS_ASYNC_EMBEDDINGS=0으로 비활성)."""
    return os.getenv("RAGAS_ASYNC_EMBEDDINGS", "1").lower() not in ("0", "false", "no")


# 임베딩 오프로딩 전용 스레드풀.
#
# asyncio.to_thread()는 이벤트 루프의 기본 executor를 쓰는데, 그 크기가
# min(32, os.cpu_count() + 4)로 CPU 수에 묶인다. 로컬(10 vCPU)에서는 14개지만
# 배포 대상인 Azure D4s v3(4 vCPU)에서는 8개로 줄어, 케이스가 8개를 넘으면
# 임베딩이 다시 파도로 나뉜다. 이 작업은 HTTP 대기라 CPU와 무관하므로
# 전용 풀을 명시 크기로 두어 환경 간 동작을 일치시킨다.
DEFAULT_EMBED_THREADS = 32
_embed_executor = None


def _get_embed_executor():
    """임베딩 호출용 스레드풀을 반환한다 (프로세스당 1개, RAGAS_EMBED_THREADS로 조정)."""
    global _embed_executor  # noqa: PLW0603
    if _embed_executor is None:
        from concurrent.futures import ThreadPoolExecutor

        try:
            size = int(os.getenv("RAGAS_EMBED_THREADS", str(DEFAULT_EMBED_THREADS)))
        except ValueError:
            size = DEFAULT_EMBED_THREADS
        _embed_executor = ThreadPoolExecutor(max_workers=max(1, size), thread_name_prefix="ragas-embed")
    return _embed_executor


def _build_nonblocking_answer_relevancy_cls():
    """임베딩 호출로 이벤트 루프를 막지 않는 AnswerRelevancy 서브클래스를 만든다.

    문제 (perf_20260813_eval_latency):
        ResponseRelevancy.calculate_similarity()는 embed_query()/embed_documents()를
        동기(블로킹) 호출한다. 이 코드는 async인 _ascore 안에서 실행되므로 asyncio
        이벤트 루프 전체가 그 HTTP 왕복 동안 멈추고, 같은 루프에 올라있는 다른
        메트릭 잡까지 전부 정지한다. 그 결과 max_workers를 아무리 올려도
        임베딩 호출이 케이스 수만큼 순차 실행된다.

        실측(10케이스, max_workers=32): answer_relevancy 단독 10.4~15.2s
        (같은 조건에서 context_recall 단독은 2.5s).

    대응:
        점수 계산부(임베딩 호출 포함)만 전용 스레드풀로 넘겨 이벤트 루프를
        해제한다. LLM 질문 생성은 원래대로 async 경로를 탄다. 점수 계산식
        (_calculate_score)은 RAGAS 원본을 그대로 호출한다.
        기본 executor 대신 _get_embed_executor()를 쓰는 이유는 그 주석 참조
        (CPU 수에 따라 풀이 좁아지는 것을 막는다).

    Returns:
        AnswerRelevancy 서브클래스.
    """
    import asyncio

    from ragas.metrics._answer_relevance import AnswerRelevancy, ResponseRelevanceInput

    class NonBlockingAnswerRelevancy(AnswerRelevancy):
        """_calculate_score(동기 임베딩 호출)를 워커 스레드로 넘긴다."""

        async def _ascore(self, row: dict, callbacks) -> float:  # noqa: ANN001
            prompt_input = ResponseRelevanceInput(response=row["response"])
            responses = await self.question_generation.generate_multiple(
                data=prompt_input,
                llm=self.llm,
                callbacks=callbacks,
                n=self.strictness,
            )
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(
                _get_embed_executor(),
                self._calculate_score,
                responses,
                row,
            )

    return NonBlockingAnswerRelevancy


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
        # LLM 호출 없이 임베딩만 쓴다 (정답 임베딩 vs 답변 임베딩의 코사인 유사도).
        # embeddings는 _set_embeddings()가 주입한다.
        "semantic_similarity": ("ragas.metrics", "SemanticSimilarity"),
    }

    # 기본 메트릭 세트 (M1 품질 검증용)
    _DEFAULT_METRICS: list[str] = ["faithfulness", "answer_relevancy"]

    def __init__(self) -> None:
        """RAGASAdapter를 초기화한다."""
        self._logger = structlog.get_logger(__name__)
        self._ragas_llm: object | None = None
        self._ragas_embeddings: object | None = None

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
            # 부동소수점 정밀도 오차로 0.0~1.0 범위를 미세하게 벗어날 수 있음
            f = max(0.0, min(1.0, f))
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
                    semantic_similarity=self._sanitize_score(score_dict.get("semantic_similarity")),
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
        """embeddings 속성이 있는 메트릭에 LangchainEmbeddingsWrapper를 설정한다.

        embeddings wrapper를 한 번만 생성하여 재사용한다.
        매번 생성하면 httpx AsyncClient가 누적되어 이벤트 루프 종료 시
        'Event loop is closed' 에러가 발생한다.
        """
        try:
            if self._ragas_embeddings is None:
                from langchain_openai import OpenAIEmbeddings as LCOpenAIEmbeddings
                from ragas.embeddings.base import LangchainEmbeddingsWrapper

                self._ragas_embeddings = LangchainEmbeddingsWrapper(LCOpenAIEmbeddings())
            for metric in metric_instances:
                if hasattr(metric, "embeddings") and metric.embeddings is None:
                    metric.embeddings = self._ragas_embeddings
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
                if name == "answer_relevancy" and _nonblocking_embeddings_enabled():
                    metric_cls = _build_nonblocking_answer_relevancy_cls()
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
    ) -> tuple[list[MetricScores], float]:
        """TestCase 리스트에 대해 RAGAS 평가를 실행한다.

        Args:
            cases: 평가할 TestCase 리스트
            metrics: 사용할 메트릭 이름 목록. None이면 기본 세트.
            actual_responses: Agent의 실제 응답 리스트. None이면 expected_output 사용 (폴백).

        Returns:
            tuple: (MetricScores 리스트, ragas evaluate() 소요 시간 ms).
                호출부는 두 번째 값을 llm_time_ms로 쓴다 (M2Evaluator 참조).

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

                _s = get_settings()
                _eval_model = _s.m2_m3_eval_llm_model or _s.default_llm_model
                _is_reasoning_model = any(k in _eval_model for k in ("gpt-5", "o1", "o3"))
                _llm_kwargs: dict = {"model": _eval_model}
                if _is_reasoning_model:
                    _llm_kwargs["max_completion_tokens"] = 8192
                    _llm_kwargs["temperature"] = 1
                else:
                    _llm_kwargs["max_tokens"] = 8192

                if _is_reasoning_model:
                    # reasoning 모델(gpt-5, o1, o3)은 temperature=1만 허용.
                    # RAGAS가 bind(temperature=0.01), invoke(temperature=0.3) 등
                    # 여러 경로로 temperature를 전달하므로,
                    # API 호출 파라미터 생성 시점에서 강제 제거한다.
                    class _ReasoningChatOpenAI(LCChatOpenAI):  # type: ignore[misc]
                        def bind(self, **kwargs):
                            kwargs.pop("temperature", None)
                            return super().bind(**kwargs)

                        @property
                        def _default_params(self):
                            params = super()._default_params
                            params.pop("temperature", None)
                            return params

                        @property
                        def _invocation_params(self):
                            params = super()._invocation_params
                            params.pop("temperature", None)
                            return params

                if _is_reasoning_model:
                    _base_llm = _ReasoningChatOpenAI(**_llm_kwargs)
                else:
                    _base_llm = LCChatOpenAI(**_llm_kwargs)

                self._ragas_llm = LangchainLLMWrapper(_base_llm)

            self._logger.info("ragas_evaluate_call")

            # perf_20260813_eval_latency: 동시 실행 상한 상향.
            # 미지정 시 RAGAS 기본값 16이라 (케이스 x 메트릭) 잡이 파도로 나뉜다.
            _run_config = None
            try:
                from ragas.run_config import RunConfig

                _run_config = RunConfig(max_workers=_resolve_max_workers())
            except Exception as e:
                self._logger.warning("run_config_init_failed", error=str(e))

            import time as _time

            _eval_start = _time.monotonic()
            ragas_result = evaluate(
                dataset=dataset,
                metrics=metric_instances,
                llm=self._ragas_llm,
                run_config=_run_config,
            )
            _eval_end = _time.monotonic()
            _eval_time_ms = (_eval_end - _eval_start) * 1000

            self._logger.info("ragas_evaluate_done", evaluate_time_ms=_eval_time_ms)

            result = self.dataset_to_metric_scores(ragas_result)
            self._logger.info(
                "run_evaluation_complete",
                result_count=len(result),
            )
            return result, _eval_time_ms
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("EVALUATION", e)
            return [], 0.0  # unreachable, for type checker
