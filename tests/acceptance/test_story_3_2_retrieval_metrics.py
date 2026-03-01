"""Story 3.2 인수 테스트 — AC-2: Retrieval 메트릭 평가.

Tests verify:
  - M2Evaluator.run_evaluation()으로 Context Precision 계산
  - M2Evaluator.run_evaluation()으로 Context Recall 계산
  - 반환값 MetricScores의 context_precision, context_recall이 0~1 사이
  - RAGAS 평가 실패 시 DataGenerationError → EvaluationError 변환
  - 여러 TestCase의 점수 aggregate (평균)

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
from core.exceptions import DataGenerationError, EvaluationError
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
            input=TestCaseInput(query="RAG 정확도?", context=["RAG는 검색+생성"]),
            expected_output=TestCaseExpectedOutput(response="Precision 등", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(query="벡터 검색?", context=["벡터DB로 유사 문서 검색"]),
            expected_output=TestCaseExpectedOutput(response="임베딩 유사도", retrieval_gt=["d2"]),
            test_type=TestType.TESTING,
        ),
    ]
    return TestSuite(name="retrieval-test-suite", test_cases=cases)


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord DB mock."""
    record = MagicMock()
    record.id = uuid4()
    record.artifact_path = "test-suites/test.json"
    return record


# ==============================================================================
# AC-2: Retrieval 메트릭 평가 — Context Precision
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ContextPrecision:
    """AC-2: Context Precision 평가."""

    @pytest.mark.asyncio
    async def test_context_precision_returned(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] Given Retrieval 메트릭 평가 실행 시
        When context_precision을 선택하면
        Then MetricScores에 context_precision 값이 포함된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps

        # DB에서 suite record 반환
        session.get = AsyncMock(return_value=mock_suite_record)
        # S3에서 TestSuite JSON 반환
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        # RAGAS 평가 결과
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.85),
            MetricScores(context_precision=0.90),
        ]
        # 비용 추적 mock
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.01
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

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

        assert result.metric_scores.context_precision is not None
        assert 0.0 <= result.metric_scores.context_precision <= 1.0

    @pytest.mark.asyncio
    async def test_context_precision_score_range(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] context_precision 값이 0~1 사이."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.78),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.0
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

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

        assert 0.0 <= result.metric_scores.context_precision <= 1.0


# ==============================================================================
# AC-2: Retrieval 메트릭 평가 — Context Recall
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ContextRecall:
    """AC-2: Context Recall 평가."""

    @pytest.mark.asyncio
    async def test_context_recall_returned(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] Given Retrieval 메트릭 평가 실행 시
        When context_recall을 선택하면
        Then MetricScores에 context_recall 값이 포함된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_recall=0.92),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.0
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_recall"],
        )

        assert result.metric_scores.context_recall is not None
        assert 0.0 <= result.metric_scores.context_recall <= 1.0


# ==============================================================================
# AC-2: Retrieval 메트릭 — 복합 평가 + Aggregate
# ==============================================================================


@pytest.mark.acceptance
class TestAC2RetrievalCombined:
    """AC-2: Retrieval 메트릭 복합 평가 + aggregate."""

    @pytest.mark.asyncio
    async def test_both_retrieval_metrics(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] context_precision + context_recall 동시 선택 → 양쪽 값 모두 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.80, context_recall=0.85),
            MetricScores(context_precision=0.90, context_recall=0.95),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.02
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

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

        assert result.metric_scores.context_precision is not None
        assert result.metric_scores.context_recall is not None
        assert "context_precision" in result.evaluated_metrics
        assert "context_recall" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_aggregate_scores(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] 여러 TestCase 점수를 aggregate(평균)하여 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.80),
            MetricScores(context_precision=0.90),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.0
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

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

        # aggregate = (0.80 + 0.90) / 2 = 0.85
        assert result.metric_scores.context_precision == pytest.approx(0.85, abs=0.01)
        assert result.total_cases == 2


# ==============================================================================
# AC-2: RAGAS 실패 → EvaluationError 변환
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ErrorHandling:
    """AC-2: RAGAS 실패 시 예외 변환."""

    @pytest.mark.asyncio
    async def test_ragas_failure_converted(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] RAGAS DataGenerationError → EvaluationError(EVALUATION_FAILED)."""
        from modules.m2.evaluator import M2Evaluator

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
    async def test_suite_not_found(self, mock_deps) -> None:
        """[P0] 존재하지 않는 suite_id → EvaluationError(SUITE_NOT_FOUND)."""
        from modules.m2.evaluator import M2Evaluator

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
