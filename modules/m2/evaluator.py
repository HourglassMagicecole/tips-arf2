"""M2 RAG 품질 평가 서비스.

RAGASAdapter를 통해 Retrieval/Generation 메트릭을 평가하고,
LLMCostTracker로 비용을 추적한다.

M2Service(TestSuite 관리)와 분리된 별도 클래스로,
평가 전용 의존성(RAGASAdapter, LLMCostTracker)을 DI로 주입받는다.

사용 규칙:
    - RAGAS 직접 import 금지 — RAGASAdapter를 통해 접근 (ADR-005)
    - 모든 예외는 EvaluationError(ARFBaseError 하위)로 변환 (#5)
    - LLM 비용은 LLMCostTracker.track_call()로 기록 (ADR-008)
    - 성능 분리 측정: LLM 시간과 시스템 시간을 분리 (NFR-P03)
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError, EvaluationError, StorageError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.test_suite import TestSuiteRecord
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import TestCase, TestSuite
from modules.m2.custom_metrics import CustomMetrics
from modules.m2.schemas import (
    AVAILABLE_METRICS,
    AvailableMetric,
    EvaluationResponse,
    MetricCategory,
    SingleCaseEvaluationResponse,
)

logger = structlog.get_logger(__name__)
ProgressCallback = Callable[[str, int, int], Awaitable[None] | None]


class M2Evaluator:
    """M2 RAG 품질 평가 서비스.

    RAGASAdapter를 통해 Retrieval/Generation 메트릭을 평가하고,
    LLMCostTracker로 비용을 추적한다.

    Args:
        session: DB 세션 (요청별 DI).
        storage_adapter: S3 스토리지 어댑터.
        ragas_adapter: RAGAS 어댑터 (평가 실행).
        cost_tracker: LLM 비용 추적기.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage_adapter: StorageAdapter,
        ragas_adapter: RAGASAdapter,
        cost_tracker: LLMCostTracker,
    ) -> None:
        self._session = session
        self._storage_adapter = storage_adapter
        self._ragas_adapter = ragas_adapter
        self._cost_tracker = cost_tracker
        self._logger = logger.bind(service="M2Evaluator")
        self._suite_cache: dict[UUID, TestSuite] = {}
        self._agent_call_concurrency = 5

    @staticmethod
    def get_available_metrics(
        category: MetricCategory | None = None,
    ) -> list[AvailableMetric]:
        """사용 가능한 메트릭 목록을 반환한다.

        Args:
            category: 필터링할 카테고리. None이면 전체 반환.

        Returns:
            AvailableMetric 리스트.
        """
        if category is None:
            return list(AVAILABLE_METRICS)
        return [m for m in AVAILABLE_METRICS if m.category == category]

    @staticmethod
    def validate_metric_selection(metric_names: list[str]) -> list[str]:
        """요청된 메트릭 이름을 검증한다.

        AVAILABLE_METRICS에 정의된 이름이어야 하고,
        source가 "ragas"이거나 구현 완료된 커스텀 메트릭만 실행 가능하다.

        Args:
            metric_names: 검증할 메트릭 이름 목록.

        Returns:
            검증된 메트릭 이름 리스트.

        Raises:
            EvaluationError: UNSUPPORTED_METRIC (정의되지 않은 이름) 또는
                METRIC_NOT_IMPLEMENTED (정의되었으나 비활성 source).
        """
        known_metrics = {m.name: m for m in AVAILABLE_METRICS}

        for name in metric_names:
            if name not in known_metrics:
                raise EvaluationError(
                    message=f"지원하지 않는 메트릭입니다: {name}",
                    error_code="UNSUPPORTED_METRIC",
                    details={"metric_name": name, "available": list(known_metrics.keys())},
                )
            metric = known_metrics[name]
            if metric.source == "ragas":
                pass  # RAGAS 메트릭은 기존 로직 유지
            elif metric.source == "custom" and metric.name in CustomMetrics.IMPLEMENTED_CUSTOM_METRICS:
                pass  # 구현 완료된 커스텀 메트릭만 허용
            elif metric.source == "promptfoo":
                raise EvaluationError(
                    message=f"보안/RED팀 메트릭은 /m2/redteam 엔드포인트를 사용하세요: {name}",
                    error_code="METRIC_WRONG_ENDPOINT",
                    details={"metric_name": name, "source": metric.source, "use_endpoint": "/m2/redteam"},
                )
            else:
                raise EvaluationError(
                    message=f"아직 구현되지 않은 메트릭입니다: {name} (source={metric.source})",
                    error_code="METRIC_NOT_IMPLEMENTED",
                    details={"metric_name": name, "source": metric.source},
                )

        # 중복 제거 (순서 유지)
        seen: set[str] = set()
        unique: list[str] = []
        for name in metric_names:
            if name not in seen:
                seen.add(name)
                unique.append(name)
        return unique

    @staticmethod
    def _semsim_gate_threshold() -> float | None:
        """semantic_similarity 게이트 임계값. 0 이하이거나 파싱 실패면 게이트 비활성.

        experiment_20260814_semsim: semantic_similarity를 평균에 넣기만 하면
        오답을 놓친다. 실측(케이스 12): context_recall 1.0 + answer_relevancy 0.727
        + semantic_similarity 0.754 → 평균 0.870 PASS. 높은 점수들이 낮은 점수를
        희석시키기 때문이다. 반면 오답 3건(0.754~0.761)과 정상 17건(0.868~0.978)은
        겹치지 않으므로, 평균과 별개로 하한선을 거는 편이 확실하다.
        """
        import os

        try:
            th = float(os.getenv("M2_SEMSIM_GATE", "0.80"))
        except ValueError:
            return None
        return th if th > 0 else None

    @classmethod
    def _apply_semsim_gate(cls, pass_status: bool, metrics_dict: dict, selected: list[str] | None) -> bool:
        """semantic_similarity가 선택된 경우 평균 판정 위에 하한선을 추가한다."""
        if not pass_status or not selected or "semantic_similarity" not in selected:
            return pass_status
        threshold = cls._semsim_gate_threshold()
        if threshold is None:
            return pass_status
        score = metrics_dict.get("semantic_similarity")
        if isinstance(score, (int, float)) and score < threshold:
            return False
        return pass_status

    @staticmethod
    def _get_metric_source(metric_name: str) -> str:
        """메트릭 이름으로 source를 조회한다.

        Args:
            metric_name: 조회할 메트릭 이름.

        Returns:
            메트릭의 source ("ragas", "custom", "promptfoo", "unknown").
        """
        known = {m.name: m.source for m in AVAILABLE_METRICS}
        return known.get(metric_name, "unknown")

    async def run_evaluation(
        self,
        suite_id: UUID,
        metric_names: list[str],
    ) -> EvaluationResponse:
        """TestSuite에 대해 평가를 실행한다.

        RAGAS 메트릭과 커스텀 메트릭을 분리하여 각각 실행한 후 결과를 병합한다.

        Args:
            suite_id: 평가 대상 TestSuite UUID.
            metric_names: 평가할 메트릭 이름 목록.

        Returns:
            EvaluationResponse (집계된 메트릭 점수, 비용, 성능 정보).

        Raises:
            EvaluationError: SUITE_NOT_FOUND, EVALUATION_FAILED, UNSUPPORTED_METRIC 등.
        """
        # 0. 빈 목록 방어 (API는 min_length=1로 막지만, 서비스 직접 호출 방어)
        if not metric_names:
            raise EvaluationError(
                message="평가할 메트릭을 하나 이상 지정해야 합니다.",
                error_code="EMPTY_METRIC_SELECTION",
                details={"metric_names": metric_names},
            )

        # 1. 메트릭 검증
        validated_metrics = self.validate_metric_selection(metric_names)

        # 2. TestSuite 로딩 (DB → S3 → 파싱)
        test_suite = await self._load_test_suite(suite_id)

        # 3. 메트릭 분류 (RAGAS vs Custom)
        ragas_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "ragas"]
        custom_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "custom"]

        # context_f1 의존성 해결: context_f1이 커스텀 메트릭에 포함되면
        # RAGAS에 context_precision, context_recall을 자동으로 추가 요청한다
        if "context_f1" in custom_metrics:
            for dep in ["context_precision", "context_recall"]:
                if dep not in ragas_metrics:
                    ragas_metrics.append(dep)

        # 4. 성능 측정 시작
        total_start = time.monotonic()

        # 5. RAGAS 평가 (RAGAS 메트릭이 있을 때만)
        if ragas_metrics:
            try:
                per_case_scores, evaluate_time_ms = await asyncio.to_thread(
                    self._ragas_adapter.run_evaluation, test_suite.test_cases, ragas_metrics
                )
            except DataGenerationError as e:
                raise EvaluationError(
                    message=f"RAGAS 평가 실패: {e.message}",
                    error_code="EVALUATION_FAILED",
                    details=e.details,
                ) from e
            llm_time_ms = evaluate_time_ms
        else:
            # 커스텀 메트릭만 요청된 경우: LLM 미호출 → llm_time_ms 0으로 고정
            per_case_scores = [MetricScores() for _ in test_suite.test_cases]
            llm_time_ms = 0.0

        # 6. 커스텀 메트릭 계산 (커스텀 메트릭이 있을 때만)
        if custom_metrics:
            per_case_scores = CustomMetrics.compute_all(test_suite.test_cases, per_case_scores)

        # 7. 성능 측정 종료 — 전체 소요 시간 (change_20260814_elapsed).
        total_end = time.monotonic()
        system_time_ms = (total_end - total_start) * 1000

        # 8. LLM 비용 추적 (RAGAS 메트릭이 있을 때만 — 커스텀 메트릭 전용 경로는 LLM 미사용)
        if ragas_metrics:
            try:
                from core.config import get_settings

                cost_record = await self._cost_tracker.track_call(
                    module="m2",
                    operation="ragas_evaluation",
                    provider="openai",
                    model=get_settings().m2_m3_eval_llm_model or get_settings().default_llm_model,
                    input_tokens=0,
                    output_tokens=0,
                )
                llm_cost_usd = cost_record.estimated_cost_usd
            except Exception as e:
                self._logger.warning("cost_tracking_failed", error=str(e))
                llm_cost_usd = None
        else:
            llm_cost_usd = None

        # 9. MetricScores aggregate (여러 TestCase 평균)
        aggregate_scores = self._aggregate_scores(per_case_scores, validated_metrics)

        # 10. 개별 TestCase 결과 구성 (UI 테이블 표시용)
        case_results = self._build_case_results(test_suite, per_case_scores, selected_metric_names=metric_names)

        # 11. EvaluationResponse 반환
        return EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=suite_id,
            metric_scores=aggregate_scores,
            evaluated_metrics=validated_metrics,
            total_cases=len(per_case_scores),
            results=case_results,
            llm_cost_usd=llm_cost_usd,
            system_time_ms=system_time_ms,
            llm_time_ms=llm_time_ms,
            evaluated_at=datetime.now(timezone.utc),
        )

    async def _evaluate_with_prepared_outputs(
        self,
        *,
        suite_id: UUID,
        test_suite: TestSuite,
        validated_metrics: list[str],
        actual_outputs: list[str],
        retrieved_contexts: list[list[str]],
        agent_time_ms: float = 0.0,
        progress_callback: ProgressCallback | None = None,
        total_progress_units: int | None = None,
        cost_operation: str = "ragas_evaluation_batch",
    ) -> EvaluationResponse:
        """이미 수집된 응답/컨텍스트로 배치 평가를 실행한다."""
        if len(actual_outputs) != len(test_suite.test_cases):
            raise EvaluationError(
                message="실제 응답 개수와 TestCase 개수가 일치하지 않습니다.",
                error_code="OUTPUT_COUNT_MISMATCH",
                details={
                    "test_cases": len(test_suite.test_cases),
                    "actual_outputs": len(actual_outputs),
                },
            )
        if len(retrieved_contexts) != len(test_suite.test_cases):
            raise EvaluationError(
                message="검색 컨텍스트 개수와 TestCase 개수가 일치하지 않습니다.",
                error_code="CONTEXT_COUNT_MISMATCH",
                details={
                    "test_cases": len(test_suite.test_cases),
                    "retrieved_contexts": len(retrieved_contexts),
                },
            )

        total_start = time.monotonic()
        test_suite_for_eval = test_suite.model_copy(deep=True)
        for index, contexts in enumerate(retrieved_contexts):
            if contexts:
                test_suite_for_eval.test_cases[index].input.context = list(contexts)

        ragas_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "ragas"]
        custom_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "custom"]

        if "context_f1" in custom_metrics:
            for dep in ["context_precision", "context_recall"]:
                if dep not in ragas_metrics:
                    ragas_metrics.append(dep)

        if ragas_metrics:
            if progress_callback is not None and total_progress_units is not None:
                await self._emit_progress(
                    progress_callback,
                    "evaluating",
                    len(test_suite_for_eval.test_cases) + 1,
                    total_progress_units,
                )
            try:
                per_case_scores, evaluate_time_ms = await asyncio.to_thread(
                    self._ragas_adapter.run_evaluation,
                    test_suite_for_eval.test_cases,
                    ragas_metrics,
                    actual_outputs,
                )
            except DataGenerationError as e:
                raise EvaluationError(
                    message=f"RAGAS 평가 실패: {e.message}",
                    error_code="EVALUATION_FAILED",
                    details=e.details,
                ) from e
            llm_time_ms = evaluate_time_ms
        else:
            per_case_scores = [MetricScores() for _ in test_suite_for_eval.test_cases]
            llm_time_ms = 0.0

        if custom_metrics:
            per_case_scores = CustomMetrics.compute_all(
                test_suite_for_eval.test_cases,
                per_case_scores,
            )

        total_end = time.monotonic()
        # 전체 소요 시간 (change_20260814_elapsed). Agent 응답 수집은 이 함수
        # 진입 전에 끝나므로 agent_time_ms를 더해야 "시작~완료" 전체가 된다.
        # task 경로에서는 postrun이 Celery runtime 전체로 덮어쓰므로 이 값은 fallback이다.
        system_time_ms = (total_end - total_start) * 1000 + agent_time_ms

        if ragas_metrics:
            try:
                from core.config import get_settings

                cost_record = await self._cost_tracker.track_call(
                    module="m2",
                    operation=cost_operation,
                    provider="openai",
                    model=get_settings().m2_m3_eval_llm_model or get_settings().default_llm_model,
                    input_tokens=0,
                    output_tokens=0,
                )
                llm_cost_usd = cost_record.estimated_cost_usd
            except Exception as e:
                self._logger.warning("cost_tracking_failed", error=str(e))
                llm_cost_usd = None
        else:
            llm_cost_usd = None

        aggregate_scores = self._aggregate_scores(per_case_scores, validated_metrics)
        case_results = self._build_case_results(
            test_suite_for_eval,
            per_case_scores,
            actual_outputs=actual_outputs,
            selected_metric_names=validated_metrics,
        )

        return EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=suite_id,
            metric_scores=aggregate_scores,
            evaluated_metrics=validated_metrics,
            total_cases=len(per_case_scores),
            results=case_results,
            llm_cost_usd=llm_cost_usd,
            system_time_ms=system_time_ms,
            agent_time_ms=agent_time_ms,
            llm_time_ms=llm_time_ms,
            evaluated_at=datetime.now(timezone.utc),
        )

    async def run_evaluation_with_outputs(
        self,
        test_cases: list[TestCase],
        metric_names: list[str],
        actual_outputs: list[str],
        retrieved_contexts: list[list[str]],
        suite_id: UUID | None = None,
    ) -> EvaluationResponse:
        """이미 생성된 응답/컨텍스트를 이용해 배치 평가를 실행한다."""
        if not metric_names:
            raise EvaluationError(
                message="평가할 메트릭을 하나 이상 지정해야 합니다.",
                error_code="EMPTY_METRIC_SELECTION",
                details={"metric_names": metric_names},
            )
        if not test_cases:
            raise EvaluationError(
                message="평가할 TestCase가 없습니다.",
                error_code="EMPTY_TEST_CASES",
                details={},
            )

        validated_metrics = self.validate_metric_selection(metric_names)
        test_suite = TestSuite(
            name="m3-trial-evaluation",
            test_cases=[test_case.model_copy(deep=True) for test_case in test_cases],
        )
        return await self._evaluate_with_prepared_outputs(
            suite_id=suite_id or uuid4(),
            test_suite=test_suite,
            validated_metrics=validated_metrics,
            actual_outputs=list(actual_outputs),
            retrieved_contexts=[list(contexts) for contexts in retrieved_contexts],
            cost_operation="ragas_evaluation_m3_trial",
        )

    async def run_evaluation_with_agent(
        self,
        suite_id: UUID,
        metric_names: list[str],
        agent_url: str,
        progress_callback: ProgressCallback | None = None,
        actual_responses: list[str] | None = None,
        actual_retrieved_contexts: list[list[str]] | None = None,
    ) -> EvaluationResponse:
        """TestSuite 전체를 실제 Agent 응답 기준으로 배치 평가한다.

        actual_responses가 주어지면 Agent 재호출 없이 RAGAS 평가만 수행한다.
        """
        if not metric_names:
            raise EvaluationError(
                message="평가할 메트릭을 하나 이상 지정해야 합니다.",
                error_code="EMPTY_METRIC_SELECTION",
                details={"metric_names": metric_names},
            )

        validated_metrics = self.validate_metric_selection(metric_names)
        test_suite = await self._load_test_suite(suite_id)
        total_progress_units = len(test_suite.test_cases) + 2
        await self._emit_progress(progress_callback, "loading_suite", 0, total_progress_units)

        if actual_responses is not None and len(actual_responses) == len(test_suite.test_cases):
            # 전문가 평가에서 수집한 응답 재사용 — Agent 재호출 건너뜀
            agent_time_ms = 0.0
            if actual_retrieved_contexts is not None and len(actual_retrieved_contexts) == len(test_suite.test_cases):
                retrieved_contexts: list[list[str]] = actual_retrieved_contexts
            else:
                retrieved_contexts: list[list[str]] = [tc.input.context for tc in test_suite.test_cases]
        else:
            # Agent 호출로 응답 수집
            agent_start = time.monotonic()
            actual_responses, retrieved_contexts = await self._collect_agent_outputs(
                test_suite=test_suite,
                agent_url=agent_url,
                total_progress_units=total_progress_units,
                progress_callback=progress_callback,
            )
            agent_end = time.monotonic()
            agent_time_ms = (agent_end - agent_start) * 1000

        return await self._evaluate_with_prepared_outputs(
            suite_id=suite_id,
            test_suite=test_suite,
            validated_metrics=validated_metrics,
            actual_outputs=actual_responses,
            retrieved_contexts=retrieved_contexts,
            agent_time_ms=agent_time_ms,
            progress_callback=progress_callback,
            total_progress_units=total_progress_units,
            cost_operation="ragas_evaluation_batch",
        )

    @staticmethod
    async def _call_agent(agent_url: str, query: str) -> tuple[str, list[str]]:
        """test-agent /chat 엔드포인트를 호출하여 응답과 검색 컨텍스트를 받는다.

        Args:
            agent_url: test-agent /chat URL (예: "http://test-agent:8100/chat").
            query: 질문 문자열.

        Returns:
            (answer, retrieved_contexts) 튜플.

        Raises:
            EvaluationError: Agent 호출 실패 시.
        """
        import httpx

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(agent_url, json={"query": query})
                resp.raise_for_status()
                data = resp.json()
                answer = data["answer"]
                retrieved_contexts = data.get("retrieved_contexts", [])
                return answer, retrieved_contexts
        except Exception as e:
            raise EvaluationError(
                message=f"Agent 호출 실패: {e}",
                error_code="AGENT_CALL_FAILED",
                details={"agent_url": agent_url, "query": query[:100], "error": str(e)},
            ) from e

    async def _collect_agent_outputs(
        self,
        test_suite: TestSuite,
        agent_url: str,
        total_progress_units: int,
        progress_callback: ProgressCallback | None = None,
    ) -> tuple[list[str], list[list[str]]]:
        """모든 TestCase에 대해 Agent 응답/컨텍스트를 제한된 동시성으로 수집한다."""
        actual_responses = [""] * len(test_suite.test_cases)
        retrieved_contexts: list[list[str]] = [[] for _ in test_suite.test_cases]
        semaphore = asyncio.Semaphore(self._agent_call_concurrency)

        async def _fetch_case(index: int, test_case) -> tuple[int, str, list[str]]:
            async with semaphore:
                response, contexts = await self._call_agent(agent_url, test_case.input.query)
                return index, response, contexts

        tasks = [
            asyncio.create_task(_fetch_case(index, test_case)) for index, test_case in enumerate(test_suite.test_cases)
        ]

        completed = 0
        try:
            for task in asyncio.as_completed(tasks):
                index, response, contexts = await task
                actual_responses[index] = response
                retrieved_contexts[index] = contexts
                completed += 1
                await self._emit_progress(
                    progress_callback,
                    "calling_agent",
                    completed,
                    total_progress_units,
                )
        except Exception:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        return actual_responses, retrieved_contexts

    @staticmethod
    async def _emit_progress(
        progress_callback: ProgressCallback | None,
        step: str,
        completed: int,
        total: int,
    ) -> None:
        """진행률 콜백이 있으면 sync/async 형태 모두 안전하게 호출한다."""
        if progress_callback is None:
            return
        callback_result = progress_callback(step, completed, total)
        if inspect.isawaitable(callback_result):
            await callback_result

    async def evaluate_single_case(
        self,
        suite_id: UUID,
        case_index: int,
        metric_names: list[str],
        agent_url: str,
        actual_response: str | None = None,
    ) -> SingleCaseEvaluationResponse:
        """단건 TestCase를 평가한다.

        1) Agent에 query를 보내 실제 응답을 받고,
        2) 그 응답을 RAGAS에 전달하여 메트릭을 계산한다.

        Args:
            suite_id: 평가 대상 TestSuite UUID.
            case_index: TestCase 인덱스 (0-based).
            metric_names: 평가할 메트릭 이름 목록.
            agent_url: test-agent /chat 엔드포인트 URL.
            actual_response: 이미 수집한 실제 응답. None이면 agent_url을 호출해 수집한다.

        Returns:
            SingleCaseEvaluationResponse.

        Raises:
            EvaluationError: SUITE_NOT_FOUND, CASE_INDEX_OUT_OF_RANGE, AGENT_CALL_FAILED, EVALUATION_FAILED.
        """
        # 1. 메트릭 검증
        validated_metrics = self.validate_metric_selection(metric_names)

        # 2. TestSuite 로딩 (캐시 우선)
        if suite_id in self._suite_cache:
            test_suite = self._suite_cache[suite_id]
        else:
            test_suite = await self._load_test_suite(suite_id)
            self._suite_cache[suite_id] = test_suite

        # 3. case_index 범위 검증
        if case_index >= len(test_suite.test_cases):
            raise EvaluationError(
                message=f"case_index {case_index}가 범위를 초과합니다 (총 {len(test_suite.test_cases)}건)",
                error_code="CASE_INDEX_OUT_OF_RANGE",
                details={
                    "case_index": case_index,
                    "total_cases": len(test_suite.test_cases),
                },
            )

        single_case = test_suite.test_cases[case_index]

        # 4. 성능 측정 시작
        total_start = time.monotonic()

        # 5. Agent 호출 — 실제 응답 + 검색 컨텍스트 획득
        agent_contexts: list[str] | None = None
        if actual_response is not None:
            resolved_actual_response = actual_response
            agent_time_ms = 0.0
        else:
            agent_start = time.monotonic()
            resolved_actual_response, agent_contexts = await self._call_agent(agent_url, single_case.input.query)
            agent_end = time.monotonic()
            agent_time_ms = (agent_end - agent_start) * 1000

        # Agent가 반환한 retrieved_contexts가 있으면 test case의 context를 대체
        if agent_contexts:
            single_case.input.context = agent_contexts

        # 6. 메트릭 분류 (RAGAS vs Custom)
        ragas_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "ragas"]
        custom_metrics = [m for m in validated_metrics if self._get_metric_source(m) == "custom"]

        # context_f1 의존성 해결
        if "context_f1" in custom_metrics:
            for dep in ["context_precision", "context_recall"]:
                if dep not in ragas_metrics:
                    ragas_metrics.append(dep)

        # 7. RAGAS 평가 (실제 응답 전달)
        if ragas_metrics:
            try:
                per_case_scores, evaluate_time_ms = await asyncio.to_thread(
                    self._ragas_adapter.run_evaluation,
                    [single_case],
                    ragas_metrics,
                    [resolved_actual_response],
                )
            except DataGenerationError as e:
                raise EvaluationError(
                    message=f"RAGAS 평가 실패: {e.message}",
                    error_code="EVALUATION_FAILED",
                    details=e.details,
                ) from e
            llm_time_ms = evaluate_time_ms
        else:
            per_case_scores = [MetricScores()]
            llm_time_ms = 0.0

        # 8. 커스텀 메트릭 계산
        if custom_metrics:
            per_case_scores = CustomMetrics.compute_all([single_case], per_case_scores)

        # 9. 성능 측정 종료 — 이 구간 전체 소요 시간 (change_20260814_elapsed).
        #    Agent 호출 시간도 포함한다 (체감 소요 시간).
        total_end = time.monotonic()
        system_time_ms = (total_end - total_start) * 1000

        # 10. LLM 비용 추적
        if ragas_metrics:
            try:
                from core.config import get_settings

                await self._cost_tracker.track_call(
                    module="m2",
                    operation="ragas_evaluation_single",
                    provider="openai",
                    model=get_settings().m2_m3_eval_llm_model or get_settings().default_llm_model,
                    input_tokens=0,
                    output_tokens=0,
                )
            except Exception as e:
                self._logger.warning("cost_tracking_failed", error=str(e))

        # 11. 응답 구성
        scores = per_case_scores[0]
        metrics_dict = scores.model_dump(exclude_none=True)
        if metric_names:
            metric_values = [
                v for k, v in metrics_dict.items()
                if k in metric_names and isinstance(v, (int, float))
            ]
        else:
            metric_values = [v for v in metrics_dict.values() if isinstance(v, (int, float))]
        # 4개 메트릭 평균 >= 0.7이면 Pass (hotfix_20260327)
        pass_status = (sum(metric_values) / len(metric_values)) >= 0.7 - 1e-9 if metric_values else True
        pass_status = self._apply_semsim_gate(pass_status, metrics_dict, metric_names)

        return SingleCaseEvaluationResponse(
            case_index=case_index,
            testcase_id=str(single_case.id),
            query=single_case.input.query,
            actual_response=resolved_actual_response,
            expected_response=single_case.expected_output.response if single_case.expected_output else None,
            metrics=metrics_dict,
            pass_status=pass_status,
            system_time_ms=system_time_ms,
            agent_time_ms=agent_time_ms,
            llm_time_ms=llm_time_ms,
        )

    async def _load_test_suite(self, suite_id: UUID) -> TestSuite:
        """DB → S3에서 TestSuite를 로딩한다.

        M2Service.load_test_suite()와 동일한 패턴이지만,
        순환 의존을 피하기 위해 직접 구현한다.

        Args:
            suite_id: 로딩할 TestSuite UUID.

        Returns:
            파싱된 TestSuite 객체.

        Raises:
            EvaluationError: SUITE_NOT_FOUND, SUITE_LOAD_FAILED.
        """
        # 1. DB 레코드 조회
        record = await self._session.get(TestSuiteRecord, suite_id)
        if record is None:
            raise EvaluationError(
                message=f"TestSuite를 찾을 수 없습니다: {suite_id}",
                error_code="SUITE_NOT_FOUND",
                details={"suite_id": str(suite_id)},
            )

        # 2. S3에서 JSON 다운로드
        try:
            data = self._storage_adapter.download(
                self._storage_adapter.default_bucket,
                record.artifact_path,
            )
        except StorageError as e:
            raise EvaluationError(
                message=f"TestSuite 로딩 실패: {e}",
                error_code="SUITE_LOAD_FAILED",
                details={"suite_id": str(suite_id), "artifact_path": record.artifact_path},
            ) from e

        # 3. JSON 파싱
        try:
            return TestSuite.model_validate_json(data)
        except Exception as e:
            raise EvaluationError(
                message=f"TestSuite JSON이 유효하지 않습니다: {e}",
                error_code="INVALID_TESTSUITE",
                details={"suite_id": str(suite_id), "parse_error": str(e)},
            ) from e

    @staticmethod
    def _build_case_results(
        test_suite: TestSuite,
        per_case_scores: list[MetricScores],
        actual_outputs: list[str] | None = None,
        selected_metric_names: list[str] | None = None,
    ) -> list[dict]:
        """개별 TestCase 결과를 UI 테이블 표시용 딕셔너리 리스트로 변환한다.

        Args:
            test_suite: 평가 대상 TestSuite.
            per_case_scores: 개별 TestCase 메트릭 점수 리스트.
            actual_outputs: 실제 Agent 응답 목록.
            selected_metric_names: 사용자가 선택한 메트릭 이름 목록. 주어지면 이 메트릭만으로 pass_status 판정.

        Returns:
            각 TestCase의 평가 결과 딕셔너리 리스트.
        """
        results: list[dict] = []
        for i, case in enumerate(test_suite.test_cases):
            scores = per_case_scores[i] if i < len(per_case_scores) else MetricScores()
            metrics_dict = scores.model_dump(exclude_none=True)
            # pass_status: 선택된 메트릭 평균 >= 0.7이면 PASS (hotfix_20260327)
            if selected_metric_names:
                metric_values = [
                    v for k, v in metrics_dict.items()
                    if k in selected_metric_names and isinstance(v, (int, float))
                ]
            else:
                metric_values = [v for v in metrics_dict.values() if isinstance(v, (int, float))]
            pass_status = (sum(metric_values) / len(metric_values)) >= 0.7 - 1e-9 if metric_values else True
            pass_status = M2Evaluator._apply_semsim_gate(pass_status, metrics_dict, selected_metric_names)

            results.append(
                {
                    "testcase_id": str(case.id),
                    "query": case.input.query,
                    "actual_output": actual_outputs[i] if actual_outputs and i < len(actual_outputs) else "",
                    "expected_output": case.expected_output.response if case.expected_output else "-",
                    "metrics": metrics_dict,
                    "pass_status": pass_status,
                }
            )
        return results

    @staticmethod
    def _aggregate_scores(
        per_case_scores: list[MetricScores],
        metric_names: list[str],
    ) -> MetricScores:
        """여러 TestCase의 점수를 평균하여 aggregate MetricScores를 생성한다.

        Args:
            per_case_scores: 개별 TestCase 메트릭 점수 리스트.
            metric_names: 집계할 메트릭 이름 목록.

        Returns:
            집계된 MetricScores 객체.
        """
        if not per_case_scores:
            return MetricScores()

        aggregated: dict[str, float | None] = {}
        for metric_name in metric_names:
            values = []
            for score in per_case_scores:
                val = getattr(score, metric_name, None)
                if val is not None:
                    values.append(val)
            if values:
                aggregated[metric_name] = sum(values) / len(values)
            else:
                aggregated[metric_name] = None

        return MetricScores(**aggregated)
