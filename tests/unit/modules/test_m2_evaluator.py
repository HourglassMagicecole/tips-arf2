"""M2Evaluator 단위 테스트.

Story 3.2 Task 6: get_available_metrics, validate_metric_selection,
run_evaluation 메서드 검증.

Mock: RAGASAdapter, StorageAdapter, AsyncSession, LLMCostTracker.
Internal: MetricScores, TestCase, EvaluationResponse 실제 객체.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError, EvaluationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestSuite,
)
from modules.m2.evaluator import M2Evaluator
from modules.m2.schemas import MetricCategory

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_deps():
    """M2Evaluator 의존성 Mock 셋."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.default_bucket = "tips-arf2"
    mock_ragas = create_autospec(RAGASAdapter, instance=True)
    mock_cost_tracker = create_autospec(LLMCostTracker, instance=True)
    return mock_session, mock_storage, mock_ragas, mock_cost_tracker


@pytest.fixture
def sample_test_suite():
    """테스트용 TestSuite."""
    cases = [
        TestCase(
            input=TestCaseInput(query="RAG 품질?", context=["RAG는 검색+생성"]),
            expected_output=TestCaseExpectedOutput(response="Precision 등", retrieval_gt=["d1"]),
        ),
        TestCase(
            input=TestCaseInput(query="벡터 검색?", context=["벡터DB로 유사 문서"]),
            expected_output=TestCaseExpectedOutput(response="임베딩 유사도", retrieval_gt=["d2"]),
        ),
        TestCase(
            input=TestCaseInput(query="LLM 평가?", context=["LLM 대규모 언어 모델"]),
            expected_output=TestCaseExpectedOutput(response="Faithfulness", retrieval_gt=["d3"]),
        ),
    ]
    return TestSuite(name="evaluator-test-suite", test_cases=cases)


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord DB mock."""
    record = MagicMock()
    record.id = uuid4()
    record.artifact_path = "test-suites/test.json"
    return record


@pytest.fixture
def cost_record_mock():
    """LLMCostRecord mock."""
    record = MagicMock()
    record.estimated_cost_usd = 0.0
    return record


# ==============================================================================
# get_available_metrics
# ==============================================================================


class TestGetAvailableMetrics:
    """get_available_metrics() 테스트."""

    def test_get_available_metrics_all(self) -> None:
        """전체 -> 8개."""
        result = M2Evaluator.get_available_metrics()
        assert len(result) == 8

    def test_get_available_metrics_retrieval(self) -> None:
        """category=RETRIEVAL -> 4개."""
        result = M2Evaluator.get_available_metrics(category=MetricCategory.RETRIEVAL)
        assert len(result) == 4
        assert all(m.category == MetricCategory.RETRIEVAL for m in result)

    def test_get_available_metrics_generation(self) -> None:
        """category=GENERATION -> 3개."""
        result = M2Evaluator.get_available_metrics(category=MetricCategory.GENERATION)
        assert len(result) == 3
        assert all(m.category == MetricCategory.GENERATION for m in result)

    def test_get_available_metrics_security(self) -> None:
        """category=SECURITY -> 1개."""
        result = M2Evaluator.get_available_metrics(category=MetricCategory.SECURITY)
        assert len(result) == 1
        assert result[0].category == MetricCategory.SECURITY


# ==============================================================================
# validate_metric_selection
# ==============================================================================


class TestValidateMetricSelection:
    """validate_metric_selection() 테스트."""

    def test_validate_valid_ragas_metrics(self) -> None:
        """유효한 RAGAS 메트릭 -> 성공."""
        result = M2Evaluator.validate_metric_selection(["context_precision", "faithfulness"])
        assert "context_precision" in result
        assert "faithfulness" in result

    def test_validate_unsupported_metric(self) -> None:
        """미정의 메트릭 -> EvaluationError(UNSUPPORTED_METRIC)."""
        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["nonexistent"])
        assert "UNSUPPORTED_METRIC" in exc_info.value.error_code

    def test_validate_custom_metric_context_f1_accepted(self) -> None:
        """source=custom 메트릭 context_f1 -> 이제 허용 (Story 3.3)."""
        result = M2Evaluator.validate_metric_selection(["context_f1"])
        assert "context_f1" in result

    def test_validate_custom_metric_ndcg_accepted(self) -> None:
        """source=custom 메트릭 ndcg -> 이제 허용 (Story 3.3)."""
        result = M2Evaluator.validate_metric_selection(["ndcg"])
        assert "ndcg" in result

    def test_validate_promptfoo_metric_wrong_endpoint(self) -> None:
        """source=promptfoo 메트릭(security_redteam) → EvaluationError(METRIC_WRONG_ENDPOINT)."""
        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["security_redteam"])
        assert exc_info.value.error_code == "METRIC_WRONG_ENDPOINT"
        assert "/m2/redteam" in exc_info.value.details["use_endpoint"]

    def test_validate_all_ragas_metrics(self) -> None:
        """4개 RAGAS 메트릭 모두 유효."""
        result = M2Evaluator.validate_metric_selection(
            [
                "context_precision",
                "context_recall",
                "answer_relevancy",
                "faithfulness",
            ]
        )
        assert len(result) == 4

    def test_validate_duplicate_metrics_deduplicated(self) -> None:
        """중복 메트릭 -> 중복 제거 후 반환."""
        result = M2Evaluator.validate_metric_selection(
            [
                "context_precision",
                "context_precision",
                "faithfulness",
            ]
        )
        assert len(result) == 2
        assert result == ["context_precision", "faithfulness"]


# ==============================================================================
# run_evaluation
# ==============================================================================


class TestRunEvaluation:
    """run_evaluation() 테스트."""

    @pytest.mark.asyncio
    async def test_run_evaluation_empty_metrics_rejected(self, mock_deps) -> None:
        """빈 메트릭 목록 -> EvaluationError(EMPTY_METRIC_SELECTION)."""
        session, storage, ragas, cost_tracker = mock_deps
        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.run_evaluation(
                suite_id=uuid4(),
                metric_names=[],
            )
        assert "EMPTY_METRIC_SELECTION" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_run_evaluation_retrieval_success(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """Retrieval 메트릭 평가 성공."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85, context_recall=0.9),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision", "context_recall"],
        )

        assert result.metric_scores.context_precision == pytest.approx(0.85)
        assert result.metric_scores.context_recall == pytest.approx(0.9)
        assert "context_precision" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_run_evaluation_generation_success(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """Generation 메트릭 평가 성공."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(answer_relevancy=0.92, faithfulness=0.88),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["answer_relevancy", "faithfulness"],
        )

        assert result.metric_scores.answer_relevancy == pytest.approx(0.92)
        assert result.metric_scores.faithfulness == pytest.approx(0.88)

    @pytest.mark.asyncio
    async def test_run_evaluation_all_ragas_metrics(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """4개 RAGAS 메트릭 동시 평가."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(
                    context_precision=0.82,
                    context_recall=0.88,
                    answer_relevancy=0.90,
                    faithfulness=0.85,
                ),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
        )

        assert result.metric_scores.context_precision is not None
        assert result.metric_scores.context_recall is not None
        assert result.metric_scores.answer_relevancy is not None
        assert result.metric_scores.faithfulness is not None
        assert len(result.evaluated_metrics) == 4

    @pytest.mark.asyncio
    async def test_run_evaluation_aggregate_multi_case(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """여러 TestCase 점수를 aggregate(평균)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.8),
                MetricScores(context_precision=0.9),
                MetricScores(context_precision=0.7),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision"],
        )

        # aggregate = (0.8 + 0.9 + 0.7) / 3 = 0.8
        assert result.metric_scores.context_precision == pytest.approx(0.8, abs=0.01)
        assert result.total_cases == 3

    @pytest.mark.asyncio
    async def test_run_evaluation_suite_not_found(self, mock_deps) -> None:
        """존재하지 않는 suite_id -> EvaluationError(SUITE_NOT_FOUND)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=None)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.run_evaluation(
                suite_id=uuid4(),
                metric_names=["context_precision"],
            )
        assert "SUITE_NOT_FOUND" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_run_evaluation_ragas_failure(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """RAGAS DataGenerationError -> EvaluationError(EVALUATION_FAILED)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.side_effect = DataGenerationError(
            message="RAGAS error",
            error_code="RAGAS_EVALUATION_FAILED",
        )

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.run_evaluation(
                suite_id=mock_suite_record.id,
                metric_names=["context_precision"],
            )
        assert "EVALUATION_FAILED" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_run_evaluation_time_tracking(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """system_time_ms >= 0, llm_time_ms >= 0."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision"],
        )

        assert result.system_time_ms >= 0
        assert result.agent_time_ms == 0.0
        assert result.llm_time_ms >= 0
        total_approx = result.system_time_ms + result.llm_time_ms
        assert total_approx >= 0

    @pytest.mark.asyncio
    async def test_run_evaluation_cost_tracking(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """track_call 전체 인자 + llm_cost_usd 매핑."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(faithfulness=0.88),
            ],
            0.0,
        )
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.042
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["faithfulness"],
        )

        # track_call 호출 검증
        cost_tracker.track_call.assert_awaited_once()
        call_kwargs = cost_tracker.track_call.call_args
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs.get("module") == "m2"
            assert call_kwargs.kwargs.get("operation") == "ragas_evaluation"
            assert "provider" in call_kwargs.kwargs
            assert "model" in call_kwargs.kwargs

        # llm_cost_usd 매핑
        assert result.llm_cost_usd == 0.042

    @pytest.mark.asyncio
    async def test_run_evaluation_cost_tracking_failure(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """track_call 실패 -> llm_cost_usd=None (500이 아닌 정상 응답)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(side_effect=RuntimeError("DB down"))

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision"],
        )

        # track_call 실패해도 결과는 정상 반환, llm_cost_usd만 None
        assert result.metric_scores.context_precision == pytest.approx(0.85)
        assert result.llm_cost_usd is None


class TestRunEvaluationWithAgent:
    """run_evaluation_with_agent() 테스트."""

    @pytest.mark.asyncio
    async def test_run_evaluation_with_agent_batches_agent_outputs_and_progress(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """Agent 응답을 모아 1회 배치 평가하고 진행률을 단계별로 보고한다."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.81),
                MetricScores(context_precision=0.74),
                MetricScores(context_precision=0.92),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        evaluator._agent_call_concurrency = 1

        progress_events: list[tuple[str, int, int]] = []

        async def _progress(step: str, completed: int, total: int) -> None:
            progress_events.append((step, completed, total))

        agent_outputs = [
            ("응답 1", ["ctx-1"]),
            ("응답 2", ["ctx-2"]),
            ("응답 3", ["ctx-3"]),
        ]

        with patch.object(M2Evaluator, "_call_agent", new=AsyncMock(side_effect=agent_outputs)) as mock_call_agent:
            result = await evaluator.run_evaluation_with_agent(
                suite_id=mock_suite_record.id,
                metric_names=["context_precision"],
                agent_url="http://agent:8080/chat",
                progress_callback=_progress,
            )

        assert mock_call_agent.await_count == 3
        ragas.run_evaluation.assert_called_once()
        ragas_call_args = ragas.run_evaluation.call_args.args
        assert ragas_call_args[1] == ["context_precision"]
        assert ragas_call_args[2] == ["응답 1", "응답 2", "응답 3"]
        assert ragas_call_args[0][0].input.context == ["ctx-1"]
        assert ragas_call_args[0][1].input.context == ["ctx-2"]
        assert result.results[0]["query"] == "RAG 품질?"
        assert result.results[0]["actual_output"] == "응답 1"
        assert result.metric_scores.context_precision == pytest.approx(0.823, abs=0.001)
        assert result.agent_time_ms >= 0

        assert progress_events[0] == ("loading_suite", 0, 5)
        assert [event[0] for event in progress_events].count("calling_agent") == 3
        assert ("evaluating", 4, 5) in progress_events

        cost_tracker.track_call.assert_awaited_once()
        assert cost_tracker.track_call.call_args.kwargs["operation"] == "ragas_evaluation_batch"

    @pytest.mark.asyncio
    async def test_run_evaluation_with_agent_reports_agent_time_and_total_elapsed(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """배치 경로에서 Agent 대기 시간은 agent_time_ms로 따로 보고되고, 전체 소요 시간에도 포함된다."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        async def delayed_collect(*args, **kwargs) -> tuple[list[str], list[list[str]]]:
            await asyncio.sleep(0.05)
            return (
                ["응답 1", "응답 2", "응답 3"],
                [["ctx-1"], ["ctx-2"], ["ctx-3"]],
            )

        with patch.object(
            M2Evaluator,
            "_collect_agent_outputs",
            new=AsyncMock(side_effect=delayed_collect),
        ):
            result = await evaluator.run_evaluation_with_agent(
                suite_id=mock_suite_record.id,
                metric_names=["ndcg"],
                agent_url="http://agent:8080/chat",
            )

        assert result.llm_time_ms == 0.0
        assert result.agent_time_ms >= 40.0
        # 전체 소요 시간은 Agent 대기 시간을 포함하므로 그보다 크거나 같다
        assert result.system_time_ms >= result.agent_time_ms


class TestRunEvaluationWithOutputs:
    """run_evaluation_with_outputs() 테스트."""

    @pytest.mark.asyncio
    async def test_run_evaluation_with_outputs_uses_provided_outputs_and_contexts(
        self, mock_deps, sample_test_suite, cost_record_mock
    ) -> None:
        """Agent 호출 없이 전달된 응답/컨텍스트로 배치 평가한다."""
        session, storage, ragas, cost_tracker = mock_deps
        ragas.run_evaluation.return_value = (
            [
                MetricScores(answer_relevancy=0.91, faithfulness=0.87),
                MetricScores(answer_relevancy=0.82, faithfulness=0.8),
                MetricScores(answer_relevancy=0.95, faithfulness=0.92),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation_with_outputs(
            test_cases=sample_test_suite.test_cases,
            metric_names=["answer_relevancy", "faithfulness"],
            actual_outputs=["응답 1", "응답 2", "응답 3"],
            retrieved_contexts=[["ctx-1"], ["ctx-2"], ["ctx-3"]],
        )

        ragas.run_evaluation.assert_called_once()
        ragas_call_args = ragas.run_evaluation.call_args.args
        assert ragas_call_args[1] == ["answer_relevancy", "faithfulness"]
        assert ragas_call_args[2] == ["응답 1", "응답 2", "응답 3"]
        assert ragas_call_args[0][0].input.context == ["ctx-1"]
        assert result.metric_scores.answer_relevancy == pytest.approx(0.893, abs=0.001)
        assert result.metric_scores.faithfulness == pytest.approx(0.863, abs=0.001)
        assert result.results[0]["actual_output"] == "응답 1"
        assert result.agent_time_ms == 0.0
        cost_tracker.track_call.assert_awaited_once()
        assert cost_tracker.track_call.call_args.kwargs["operation"] == "ragas_evaluation_m3_trial"

    @pytest.mark.asyncio
    async def test_run_evaluation_with_outputs_rejects_length_mismatch(self, mock_deps, sample_test_suite) -> None:
        """실제 응답/컨텍스트 개수가 안 맞으면 EvaluationError가 발생한다."""
        session, storage, ragas, cost_tracker = mock_deps
        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.run_evaluation_with_outputs(
                test_cases=sample_test_suite.test_cases,
                metric_names=["answer_relevancy"],
                actual_outputs=["응답 1"],
                retrieved_contexts=[["ctx-1"]],
            )

        assert exc_info.value.error_code == "OUTPUT_COUNT_MISMATCH"


# ==============================================================================
# Story 3.3: validate_metric_selection 커스텀 메트릭 테스트
# ==============================================================================


class TestValidateCustomMetrics:
    """validate_metric_selection() 커스텀 메트릭 테스트 (Story 3.3)."""

    def test_context_f1_allowed(self) -> None:
        """context_f1 -> 성공."""
        result = M2Evaluator.validate_metric_selection(["context_f1"])
        assert "context_f1" in result

    def test_ndcg_allowed(self) -> None:
        """ndcg -> 성공."""
        result = M2Evaluator.validate_metric_selection(["ndcg"])
        assert "ndcg" in result

    def test_mixed_ragas_and_custom(self) -> None:
        """RAGAS + 커스텀 혼합 -> 성공."""
        result = M2Evaluator.validate_metric_selection(["context_precision", "context_f1"])
        assert set(result) == {"context_precision", "context_f1"}

    def test_promptfoo_metric_wrong_endpoint_after_story_3_4(self) -> None:
        """source=promptfoo → METRIC_WRONG_ENDPOINT (M2RedTeamRunner 경유 필요)."""
        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["security_redteam"])
        assert exc_info.value.error_code == "METRIC_WRONG_ENDPOINT"
        assert exc_info.value.details["use_endpoint"] == "/m2/redteam"


# ==============================================================================
# Story 3.3: run_evaluation 커스텀 메트릭 테스트
# ==============================================================================


@pytest.fixture
def sample_test_suite_with_retrieval_gt():
    """NDCG 계산에 필요한 retrieval_gt가 포함된 TestSuite."""
    cases = [
        TestCase(
            input=TestCaseInput(
                query="RAG 품질?",
                context=["doc1 관련 내용입니다", "무관한 문서"],
            ),
            expected_output=TestCaseExpectedOutput(response="Precision 등", retrieval_gt=["doc1"]),
        ),
        TestCase(
            input=TestCaseInput(
                query="벡터 검색?",
                context=["doc2 관련 벡터 검색", "doc3 관련 문서", "무관한 내용"],
            ),
            expected_output=TestCaseExpectedOutput(response="임베딩 유사도", retrieval_gt=["doc2", "doc3"]),
        ),
    ]
    return TestSuite(name="custom-metric-test-suite", test_cases=cases)


class TestRunEvaluationCustomMetrics:
    """run_evaluation() 커스텀 메트릭 테스트 (Story 3.3)."""

    @pytest.mark.asyncio
    async def test_custom_only_ndcg(
        self, mock_deps, sample_test_suite_with_retrieval_gt, mock_suite_record, cost_record_mock
    ) -> None:
        """ndcg만 요청 -> RAGAS 미호출, cost_tracker 미호출, llm_cost_usd=None."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["ndcg"],
        )

        ragas.run_evaluation.assert_not_called()
        # 이슈 1 수정 검증: 커스텀 메트릭만 요청 시 비용 추적 미실행
        cost_tracker.track_call.assert_not_awaited()
        assert result.llm_cost_usd is None
        assert result.metric_scores.ndcg is not None
        assert 0.0 <= result.metric_scores.ndcg <= 1.0
        assert "ndcg" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_ragas_metrics_trigger_cost_tracking(
        self, mock_deps, sample_test_suite_with_retrieval_gt, mock_suite_record, cost_record_mock
    ) -> None:
        """RAGAS 메트릭 포함 시 -> cost_tracker.track_call 호출됨."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85),
                MetricScores(context_precision=0.90),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision"],
        )

        # RAGAS 메트릭 포함 시 비용 추적이 실행되어야 함
        cost_tracker.track_call.assert_awaited_once()
        assert result.llm_cost_usd == cost_record_mock.estimated_cost_usd

    @pytest.mark.asyncio
    async def test_custom_only_context_f1(
        self, mock_deps, sample_test_suite_with_retrieval_gt, mock_suite_record, cost_record_mock
    ) -> None:
        """context_f1만 요청 -> RAGAS에 precision/recall 자동 요청."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.8, context_recall=0.6),
                MetricScores(context_precision=0.9, context_recall=0.7),
            ],
            0.0,
        )

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_f1"],
        )

        ragas.run_evaluation.assert_called_once()
        assert result.metric_scores.context_f1 is not None
        assert 0.0 <= result.metric_scores.context_f1 <= 1.0

    @pytest.mark.asyncio
    async def test_mixed_ragas_custom(
        self, mock_deps, sample_test_suite_with_retrieval_gt, mock_suite_record, cost_record_mock
    ) -> None:
        """RAGAS + 커스텀 혼합 -> 4개 메트릭 모두 반환."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.80, context_recall=0.70),
                MetricScores(context_precision=0.90, context_recall=0.85),
            ],
            0.0,
        )

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision", "context_recall", "context_f1", "ndcg"],
        )

        assert result.metric_scores.context_precision is not None
        assert result.metric_scores.context_recall is not None
        assert result.metric_scores.context_f1 is not None
        assert result.metric_scores.ndcg is not None
        assert len(result.evaluated_metrics) == 4

    @pytest.mark.asyncio
    async def test_context_f1_uses_ragas_scores(self, mock_deps, mock_suite_record, cost_record_mock) -> None:
        """RAGAS precision=0.8, recall=0.6 -> context_f1 ~= 0.6857."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)

        single_suite = TestSuite(
            name="single",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["doc1 관련"]),
                    expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=["doc1"]),
                ),
            ],
        )
        storage.download.return_value = single_suite.model_dump_json().encode()
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.8, context_recall=0.6),
            ],
            0.0,
        )

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision", "context_recall", "context_f1"],
        )

        expected_f1 = 2 * 0.8 * 0.6 / (0.8 + 0.6)
        assert result.metric_scores.context_f1 == pytest.approx(expected_f1, abs=0.01)


# ==============================================================================
# evaluate_single_case
# ==============================================================================


class TestEvaluateSingleCase:
    """evaluate_single_case() 테스트."""

    @pytest.mark.asyncio
    async def test_single_case_success(self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock) -> None:
        """단건 평가 성공 — 첫 번째 TestCase."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85, context_recall=0.9),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked agent response", ["mocked context"]),
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision", "context_recall"],
                agent_url="http://test-agent:8100/chat",
            )

        assert result.case_index == 0
        assert result.testcase_id == str(sample_test_suite.test_cases[0].id)
        assert result.query == sample_test_suite.test_cases[0].input.query
        assert result.actual_response == "mocked agent response"
        assert result.expected_response == sample_test_suite.test_cases[0].expected_output.response
        assert result.metrics["context_precision"] == pytest.approx(0.85)
        assert result.metrics["context_recall"] == pytest.approx(0.9)
        assert result.pass_status is True
        assert result.system_time_ms >= 0
        assert result.llm_time_ms >= 0

    @pytest.mark.asyncio
    async def test_single_case_agent_latency_reported_and_included_in_elapsed(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """Agent 대기 시간은 agent_time_ms로 따로 보고되고, 전체 소요 시간에도 포함된다.

        change_20260814_elapsed: system_time_ms의 정의가 "전체 - LLM - Agent"에서
        "구간 전체 소요"로 바뀌었다. agent_time_ms는 여전히 별도 필드로 보고된다.
        """
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        async def delayed_agent_response(*args, **kwargs) -> tuple[str, list[str]]:
            await asyncio.sleep(0.05)
            return ("mocked agent response", ["mocked context"])

        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            side_effect=delayed_agent_response,
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["ndcg"],
                agent_url="http://test-agent:8100/chat",
            )

        assert result.llm_time_ms == 0.0
        assert result.agent_time_ms >= 40.0
        # 전체 소요 시간은 Agent 대기 시간을 포함하므로 그보다 크거나 같다
        assert result.system_time_ms >= result.agent_time_ms

    @pytest.mark.asyncio
    async def test_single_case_uses_provided_actual_response_without_agent_call(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """actual_response가 주어지면 /chat 재호출 없이 그대로 사용한다."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        provided_response = "전문가 평가에서 수집한 응답"
        with patch.object(M2Evaluator, "_call_agent", new_callable=AsyncMock) as mock_call_agent:
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
                actual_response=provided_response,
            )

        mock_call_agent.assert_not_awaited()
        assert result.actual_response == provided_response
        assert result.agent_time_ms == 0.0
        call_args = ragas.run_evaluation.call_args
        assert call_args[0][2] == [provided_response]

    @pytest.mark.asyncio
    async def test_single_case_index_out_of_range(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """case_index 범위 초과 -> EvaluationError(CASE_INDEX_OUT_OF_RANGE)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=999,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )
        assert exc_info.value.error_code == "CASE_INDEX_OUT_OF_RANGE"

    @pytest.mark.asyncio
    async def test_single_case_suite_cached(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """같은 suite_id로 두 번 호출 시 S3 다운로드는 1회만."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.85),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked agent response", ["mocked context"]),
        ):
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=1,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )

        # S3 download는 1회만 (캐시 활용)
        assert storage.download.call_count == 1

    @pytest.mark.asyncio
    async def test_single_case_fail_status(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """메트릭 점수 < 0.5 -> pass_status=False."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.3),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked agent response", ["mocked context"]),
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )

        assert result.pass_status is False

    @pytest.mark.asyncio
    async def test_single_case_ragas_failure(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """RAGAS DataGenerationError -> EvaluationError(EVALUATION_FAILED)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.side_effect = DataGenerationError(
            message="RAGAS error",
            error_code="RAGAS_EVALUATION_FAILED",
        )

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with (
            patch.object(
                M2Evaluator,
                "_call_agent",
                new_callable=AsyncMock,
                return_value=("mocked agent response", ["mocked context"]),
            ),
            pytest.raises(EvaluationError) as exc_info,
        ):
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )
        assert exc_info.value.error_code == "EVALUATION_FAILED"

    @pytest.mark.asyncio
    async def test_single_case_agent_call_failure(self, mock_deps, sample_test_suite, mock_suite_record) -> None:
        """Agent 호출 실패 -> EvaluationError(AGENT_CALL_FAILED)."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        with (
            patch.object(
                M2Evaluator,
                "_call_agent",
                new_callable=AsyncMock,
                side_effect=EvaluationError(
                    message="Agent 호출 실패: Connection refused",
                    error_code="AGENT_CALL_FAILED",
                    details={"agent_url": "http://test-agent:8100/chat"},
                ),
            ),
            pytest.raises(EvaluationError) as exc_info,
        ):
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )
        assert exc_info.value.error_code == "AGENT_CALL_FAILED"

    @pytest.mark.asyncio
    async def test_single_case_agent_response_passed_to_ragas(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """Agent 응답이 RAGAS에 actual_responses로 전달되는지 검증."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(context_precision=0.75),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        agent_response = "실제 에이전트 응답입니다"
        with patch.object(
            M2Evaluator, "_call_agent", new_callable=AsyncMock, return_value=(agent_response, ["context"])
        ):
            await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision"],
                agent_url="http://test-agent:8100/chat",
            )

        # RAGAS run_evaluation에 actual_responses가 전달되었는지 확인
        ragas.run_evaluation.assert_called_once()
        call_args = ragas.run_evaluation.call_args
        # positional args: (cases, metrics, actual_responses)
        assert call_args[0][2] == [agent_response]


# ==============================================================================
# Hotfix: pass_status 판정 로직 변경 테스트 (4개 메트릭 평균 >= 0.7)
# ==============================================================================


class TestPassStatusAverage:
    """pass_status가 4개 메트릭(context_precision, context_recall,
    answer_relevancy, faithfulness) 평균 >= 0.7으로 판정되는지 검증한다."""

    def test_build_case_results_avg_above_threshold_pass(self, sample_test_suite):
        """4개 메트릭 평균 >= 0.7이면 Pass."""
        scores = [
            MetricScores(
                context_precision=0.8,
                context_recall=0.7,
                answer_relevancy=0.6,
                faithfulness=0.8,
            )
        ]
        # 평균 = (0.8 + 0.7 + 0.6 + 0.8) / 4 = 0.725 >= 0.7 → Pass
        results = M2Evaluator._build_case_results(
            sample_test_suite,
            scores,
            selected_metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
        )
        assert results[0]["pass_status"] is True

    def test_build_case_results_avg_below_threshold_fail(self, sample_test_suite):
        """4개 메트릭 평균 < 0.7이면 Fail."""
        scores = [
            MetricScores(
                context_precision=0.5,
                context_recall=0.5,
                answer_relevancy=0.5,
                faithfulness=0.5,
            )
        ]
        # 평균 = 0.5 < 0.7 → Fail
        results = M2Evaluator._build_case_results(
            sample_test_suite,
            scores,
            selected_metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
        )
        assert results[0]["pass_status"] is False

    def test_build_case_results_one_zero_but_avg_pass(self, sample_test_suite):
        """개별 메트릭이 0이어도 평균 >= 0.7이면 Pass (AC-2)."""
        scores = [
            MetricScores(
                context_precision=0.0,
                context_recall=0.95,
                answer_relevancy=0.95,
                faithfulness=0.9,
            )
        ]
        # 평균 = (0.0 + 0.95 + 0.95 + 0.9) / 4 = 0.7 → Pass
        results = M2Evaluator._build_case_results(
            sample_test_suite,
            scores,
            selected_metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
        )
        assert results[0]["pass_status"] is True

    def test_build_case_results_empty_metrics_default_pass(self, sample_test_suite):
        """메트릭 값이 없을 때(빈 배열) 기본 Pass."""
        scores = [MetricScores()]
        results = M2Evaluator._build_case_results(
            sample_test_suite,
            scores,
            selected_metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
        )
        assert results[0]["pass_status"] is True

    @pytest.mark.asyncio
    async def test_single_case_avg_above_threshold_pass(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ):
        """evaluate_single_case: 4개 메트릭 평균 >= 0.7이면 Pass."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(
                    context_precision=0.8,
                    context_recall=0.7,
                    answer_relevancy=0.6,
                    faithfulness=0.8,
                ),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked response", ["ctx"]),
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
                agent_url="http://test-agent:8100/chat",
            )

        # 평균 = 0.725 >= 0.7
        assert result.pass_status is True

    @pytest.mark.asyncio
    async def test_single_case_avg_below_threshold_fail(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ):
        """evaluate_single_case: 4개 메트릭 평균 < 0.7이면 Fail."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(
                    context_precision=0.5,
                    context_recall=0.5,
                    answer_relevancy=0.5,
                    faithfulness=0.5,
                ),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked response", ["ctx"]),
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
                agent_url="http://test-agent:8100/chat",
            )

        # 평균 = 0.5 < 0.7
        assert result.pass_status is False

    @pytest.mark.asyncio
    async def test_single_case_one_zero_avg_pass(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ):
        """evaluate_single_case: 개별 메트릭 0이어도 평균 >= 0.7이면 Pass."""
        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = (
            [
                MetricScores(
                    context_precision=0.0,
                    context_recall=0.95,
                    answer_relevancy=0.95,
                    faithfulness=0.9,
                ),
            ],
            0.0,
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        with patch.object(
            M2Evaluator,
            "_call_agent",
            new_callable=AsyncMock,
            return_value=("mocked response", ["ctx"]),
        ):
            result = await evaluator.evaluate_single_case(
                suite_id=mock_suite_record.id,
                case_index=0,
                metric_names=["context_precision", "context_recall", "answer_relevancy", "faithfulness"],
                agent_url="http://test-agent:8100/chat",
            )

        # 평균 = (0 + 0.95 + 0.95 + 0.9) / 4 = 0.7 → Pass
        assert result.pass_status is True
