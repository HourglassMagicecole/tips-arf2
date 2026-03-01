"""Story 3.3 인수 테스트 -- AC-4: M2Evaluator 커스텀 메트릭 통합.

Tests verify:
  - validate_metric_selection에서 source="custom" 메트릭(context_f1, ndcg) 허용
  - run_evaluation에서 커스텀 메트릭 단독 실행 (RAGAS 호출 없이)
  - run_evaluation에서 context_f1 요청 시 RAGAS precision/recall 자동 추가
  - RAGAS + 커스텀 혼합 실행
  - EvaluationResponse.metric_scores에 커스텀 메트릭 점수 포함
  - Promptfoo source는 여전히 거부 (METRIC_NOT_IMPLEMENTED)

Mock: RAGASAdapter (외부 라이브러리), StorageAdapter (S3), AsyncSession (DB).
      create_autospec 사용 (AI-P2).
Internal: CustomMetrics 실제 로직 사용 (Mock 금지 -- 내부 모듈).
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
    """M2Evaluator 의존성 Mock 셋 (create_autospec 사용 -- AI-P2)."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_storage = create_autospec(StorageAdapter, instance=True)
    mock_storage.default_bucket = "tips-arf2"
    mock_ragas = create_autospec(RAGASAdapter, instance=True)
    mock_cost_tracker = create_autospec(LLMCostTracker, instance=True)
    return mock_session, mock_storage, mock_ragas, mock_cost_tracker


@pytest.fixture
def sample_test_suite_with_retrieval_gt():
    """NDCG 계산에 필요한 retrieval_gt가 포함된 TestSuite."""
    cases = [
        TestCase(
            input=TestCaseInput(
                query="RAG 검색 품질?",
                context=["doc1 관련 내용입니다", "무관한 문서"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="Precision과 Recall로 평가", retrieval_gt=["doc1"]
            ),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(
                query="벡터 검색 방식?",
                context=["doc2 관련 벡터 검색", "doc3 관련 문서", "무관한 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="임베딩 유사도 기반", retrieval_gt=["doc2", "doc3"]
            ),
            test_type=TestType.TESTING,
        ),
    ]
    return TestSuite(name="custom-metric-test-suite", test_cases=cases)


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord DB mock."""
    record = MagicMock()
    record.id = uuid4()
    record.artifact_path = "test-suites/custom-test.json"
    return record


@pytest.fixture
def cost_record_mock():
    """LLMCostRecord mock."""
    record = MagicMock()
    record.estimated_cost_usd = 0.01
    return record


# ==============================================================================
# AC-4: validate_metric_selection -- 커스텀 메트릭 허용
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ValidateCustomMetrics:
    """AC-4: validate_metric_selection에서 커스텀 메트릭 허용."""

    def test_context_f1_now_accepted(self) -> None:
        """[P0] Given source="custom"인 context_f1
        When validate_metric_selection(["context_f1"])을 호출하면
        Then 더 이상 METRIC_NOT_IMPLEMENTED가 아닌, 성공적으로 검증된다.
        """
        from modules.m2.evaluator import M2Evaluator

        result = M2Evaluator.validate_metric_selection(["context_f1"])

        assert "context_f1" in result

    def test_ndcg_now_accepted(self) -> None:
        """[P0] Given source="custom"인 ndcg
        When validate_metric_selection(["ndcg"])을 호출하면
        Then 성공적으로 검증된다.
        """
        from modules.m2.evaluator import M2Evaluator

        result = M2Evaluator.validate_metric_selection(["ndcg"])

        assert "ndcg" in result

    def test_mixed_ragas_and_custom_accepted(self) -> None:
        """[P0] RAGAS + 커스텀 메트릭 혼합 선택이 성공한다."""
        from modules.m2.evaluator import M2Evaluator

        result = M2Evaluator.validate_metric_selection(
            ["context_precision", "context_recall", "context_f1", "ndcg"]
        )

        assert set(result) == {
            "context_precision",
            "context_recall",
            "context_f1",
            "ndcg",
        }

    def test_promptfoo_metric_wrong_endpoint_after_story_3_4(self) -> None:
        """[P0] source="promptfoo"인 메트릭은 METRIC_WRONG_ENDPOINT 에러 발생."""
        from core.exceptions import EvaluationError
        from modules.m2.evaluator import M2Evaluator

        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["security_redteam"])
        assert exc_info.value.error_code == "METRIC_WRONG_ENDPOINT"
        assert exc_info.value.details["use_endpoint"] == "/m2/redteam"


# ==============================================================================
# AC-4: run_evaluation -- 커스텀 메트릭 단독 실행 (ndcg만)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4RunEvaluationCustomOnly:
    """AC-4: 커스텀 메트릭만 요청 시 실행."""

    @pytest.mark.asyncio
    async def test_ndcg_only_no_ragas_call(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] Given metric_names=["ndcg"] (커스텀만)
        When run_evaluation을 호출하면
        Then RAGAS adapter가 호출되지 않고 ndcg 값이 반환된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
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
            metric_names=["ndcg"],
        )

        # RAGAS 호출이 없어야 함 (ndcg는 커스텀 메트릭)
        ragas.run_evaluation.assert_not_called()
        # ndcg 값이 반환되어야 함
        assert result.metric_scores.ndcg is not None
        assert 0.0 <= result.metric_scores.ndcg <= 1.0
        assert "ndcg" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_context_f1_only_triggers_ragas_deps(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] Given metric_names=["context_f1"] (커스텀이지만 RAGAS 의존)
        When run_evaluation을 호출하면
        Then RAGAS에 precision/recall이 자동 요청되고 context_f1이 계산된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        # RAGAS가 precision/recall을 반환하도록 설정
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.8, context_recall=0.6),
            MetricScores(context_precision=0.9, context_recall=0.7),
        ]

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

        # RAGAS가 호출되어야 함 (context_f1은 precision/recall에 의존)
        ragas.run_evaluation.assert_called_once()
        # context_f1 값이 계산되어야 함
        assert result.metric_scores.context_f1 is not None
        assert 0.0 <= result.metric_scores.context_f1 <= 1.0
        assert "context_f1" in result.evaluated_metrics


# ==============================================================================
# AC-4: run_evaluation -- RAGAS + 커스텀 혼합 실행
# ==============================================================================


@pytest.mark.acceptance
class TestAC4RunEvaluationMixed:
    """AC-4: RAGAS + 커스텀 메트릭 혼합 실행."""

    @pytest.mark.asyncio
    async def test_mixed_all_four_metrics(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] Given metric_names=["context_precision", "context_recall", "context_f1", "ndcg"]
        When run_evaluation을 호출하면
        Then RAGAS가 precision/recall을 계산하고, 커스텀이 f1/ndcg를 계산하여
        4개 메트릭 모두 반환된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.80, context_recall=0.70),
            MetricScores(context_precision=0.90, context_recall=0.85),
        ]

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=[
                "context_precision",
                "context_recall",
                "context_f1",
                "ndcg",
            ],
        )

        # 모든 메트릭이 반환되어야 함
        assert result.metric_scores.context_precision is not None
        assert result.metric_scores.context_recall is not None
        assert result.metric_scores.context_f1 is not None
        assert result.metric_scores.ndcg is not None
        assert len(result.evaluated_metrics) == 4

    @pytest.mark.asyncio
    async def test_context_f1_uses_ragas_scores(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] Given RAGAS가 precision=0.8, recall=0.6을 반환
        When context_f1이 포함된 run_evaluation을 호출하면
        Then context_f1 = 2*0.8*0.6/(0.8+0.6) ~= 0.6857로 계산된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)

        # 1개 TestCase만 있는 TestSuite 사용
        single_suite = TestSuite(
            name="single-test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(
                        query="질문", context=["doc1 관련 내용"]
                    ),
                    expected_output=TestCaseExpectedOutput(
                        response="응답", retrieval_gt=["doc1"]
                    ),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        storage.download.return_value = single_suite.model_dump_json().encode()
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.8, context_recall=0.6),
        ]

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
        assert result.metric_scores.context_f1 == pytest.approx(
            expected_f1, abs=0.01
        )


# ==============================================================================
# AC-4: EvaluationResponse -- 커스텀 메트릭 점수 포함
# ==============================================================================


@pytest.mark.acceptance
class TestAC4EvaluationResponse:
    """AC-4: EvaluationResponse에 커스텀 메트릭 점수가 포함."""

    @pytest.mark.asyncio
    async def test_response_contains_custom_metric_scores(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] EvaluationResponse.metric_scores에 context_f1, ndcg가 포함된다."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.8, context_recall=0.6),
            MetricScores(context_precision=0.9, context_recall=0.7),
        ]

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_f1", "ndcg"],
        )

        # MetricScores 필드 검증
        scores = result.metric_scores
        assert scores.context_f1 is not None
        assert scores.ndcg is not None
        # 값 범위 검증 (Pydantic Field: ge=0.0, le=1.0)
        assert 0.0 <= scores.context_f1 <= 1.0
        assert 0.0 <= scores.ndcg <= 1.0

    @pytest.mark.asyncio
    async def test_response_evaluated_metrics_includes_custom(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] EvaluationResponse.evaluated_metrics에 커스텀 메트릭 이름이 포함된다."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.8, context_recall=0.6),
            MetricScores(context_precision=0.9, context_recall=0.7),
        ]

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision", "context_f1", "ndcg"],
        )

        assert "context_f1" in result.evaluated_metrics
        assert "ndcg" in result.evaluated_metrics
        assert "context_precision" in result.evaluated_metrics

    @pytest.mark.asyncio
    async def test_response_total_cases_correct(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] 커스텀 메트릭 실행 시에도 total_cases가 올바르게 반환."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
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
            metric_names=["ndcg"],
        )

        assert result.total_cases == 2  # sample_test_suite에 2개 TestCase


# ==============================================================================
# AC-4: DI 배선 검증 -- M2Evaluator가 CustomMetrics를 내부적으로 사용
# ==============================================================================


@pytest.mark.acceptance
class TestAC4DIWiring:
    """AC-4: M2Evaluator와 CustomMetrics의 배선 검증."""

    def test_evaluator_has_get_metric_source_or_equivalent(self) -> None:
        """[P0] M2Evaluator에 메트릭 source 조회 로직이 존재한다."""
        from modules.m2.evaluator import M2Evaluator

        # _get_metric_source 헬퍼 또는 동등한 분류 메커니즘 존재
        # validate_metric_selection에서 custom source를 구분할 수 있어야 함
        result = M2Evaluator.validate_metric_selection(["context_f1"])
        assert "context_f1" in result

        result = M2Evaluator.validate_metric_selection(["ndcg"])
        assert "ndcg" in result

    @pytest.mark.asyncio
    async def test_evaluator_imports_custom_metrics(
        self,
        mock_deps,
        sample_test_suite_with_retrieval_gt,
        mock_suite_record,
        cost_record_mock,
    ) -> None:
        """[P0] M2Evaluator가 CustomMetrics를 import하여 사용한다.
        커스텀 메트릭 요청 시 CustomMetrics.compute_all이 호출되는 경로가 존재.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = (
            sample_test_suite_with_retrieval_gt.model_dump_json().encode()
        )
        cost_tracker.track_call = AsyncMock(return_value=cost_record_mock)

        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.8, context_recall=0.6),
            MetricScores(context_precision=0.9, context_recall=0.7),
        ]

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )

        # context_f1 + ndcg 실행 시 에러 없이 완료되어야 함
        result = await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_f1", "ndcg"],
        )

        assert result.metric_scores.context_f1 is not None
        assert result.metric_scores.ndcg is not None
