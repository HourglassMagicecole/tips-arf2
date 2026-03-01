"""Story 3.2 인수 테스트 — AC-3: Generation 메트릭 평가.

Tests verify:
  - M2Evaluator.run_evaluation()으로 Answer Relevancy 계산
  - M2Evaluator.run_evaluation()으로 Faithfulness 계산
  - 반환값 MetricScores의 answer_relevancy, faithfulness가 0~1 사이
  - Generation + Retrieval 메트릭 혼합 평가
  - evaluated_metrics 필드에 평가된 메트릭 목록 반환

Mock: RAGASAdapter (외부 라이브러리), StorageAdapter (S3), AsyncSession (DB).
Internal: MetricScores, TestCase, EvaluationResponse 실제 객체.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestSuite,
    TestType,
)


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
            input=TestCaseInput(query="LLM 평가 방법?", context=["LLM은 대규모 언어 모델"]),
            expected_output=TestCaseExpectedOutput(response="Faithfulness 등", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
    ]
    return TestSuite(name="generation-test-suite", test_cases=cases)


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord DB mock."""
    record = MagicMock()
    record.id = uuid4()
    record.artifact_path = "test-suites/gen-test.json"
    return record


@pytest.fixture
def cost_record_mock():
    """LLMCostRecord mock."""
    record = MagicMock()
    record.estimated_cost_usd = 0.015
    return record


# ==============================================================================
# AC-3: Generation 메트릭 — Answer Relevancy
# ==============================================================================


@pytest.mark.acceptance
class TestAC3AnswerRelevancy:
    """AC-3: Answer Relevancy 평가."""

    @pytest.mark.asyncio
    async def test_answer_relevancy_returned(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] Given Generation 메트릭 평가 실행 시
        When answer_relevancy를 선택하면
        Then MetricScores에 answer_relevancy 값이 포함된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(answer_relevancy=0.91),
        ]
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["answer_relevancy"],
        )

        assert result.metric_scores.answer_relevancy is not None
        assert 0.0 <= result.metric_scores.answer_relevancy <= 1.0
        assert "answer_relevancy" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_answer_relevancy_score_range(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] answer_relevancy 값이 0~1 사이."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(answer_relevancy=0.75),
        ]
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["answer_relevancy"],
        )

        assert 0.0 <= result.metric_scores.answer_relevancy <= 1.0


# ==============================================================================
# AC-3: Generation 메트릭 — Faithfulness
# ==============================================================================


@pytest.mark.acceptance
class TestAC3Faithfulness:
    """AC-3: Faithfulness 평가."""

    @pytest.mark.asyncio
    async def test_faithfulness_returned(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] Given Generation 메트릭 평가 실행 시
        When faithfulness를 선택하면
        Then MetricScores에 faithfulness 값이 포함된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(faithfulness=0.88),
        ]
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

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

        assert result.metric_scores.faithfulness is not None
        assert 0.0 <= result.metric_scores.faithfulness <= 1.0
        assert "faithfulness" in result.evaluated_metrics


# ==============================================================================
# AC-3: Generation 메트릭 — 복합 평가
# ==============================================================================


@pytest.mark.acceptance
class TestAC3GenerationCombined:
    """AC-3: Generation 메트릭 복합 평가."""

    @pytest.mark.asyncio
    async def test_both_generation_metrics(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] answer_relevancy + faithfulness 동시 선택 → 양쪽 값 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(answer_relevancy=0.90, faithfulness=0.85),
        ]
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

        assert result.metric_scores.answer_relevancy is not None
        assert result.metric_scores.faithfulness is not None

    @pytest.mark.asyncio
    async def test_mixed_retrieval_and_generation(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] Retrieval + Generation 혼합 → 모든 메트릭 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(
                context_precision=0.82,
                context_recall=0.88,
                answer_relevancy=0.90,
                faithfulness=0.85,
            ),
        ]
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
        assert result.metric_scores.answer_relevancy is not None
        assert len(result.evaluated_metrics) == 4

    @pytest.mark.asyncio
    async def test_evaluated_metrics_field(
        self, mock_deps, sample_test_suite, mock_suite_record, cost_record_mock
    ) -> None:
        """[P0] evaluated_metrics 필드에 요청한 메트릭 이름 목록이 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(answer_relevancy=0.91, faithfulness=0.87),
        ]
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

        assert set(result.evaluated_metrics) == {"answer_relevancy", "faithfulness"}
