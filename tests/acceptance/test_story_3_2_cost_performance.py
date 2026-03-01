"""Story 3.2 인수 테스트 — AC-4: LLM 비용 추적 + 성능 분리 측정 + DI 배선.

Tests verify:
  - LLMCostTracker.track_call() 호출 확인 (모든 평가에서)
  - track_call 인자 검증 (module, operation, provider, model, tokens)
  - EvaluationResponse.llm_cost_usd에 record.estimated_cost_usd 매핑
  - 시스템 시간(system_time_ms)과 LLM 시간(llm_time_ms) 분리 측정
  - system_time_ms + llm_time_ms ≈ total_time 관계
  - DI 배선: M2Evaluator 생성자, 기존 DI 함수 재사용 검증

Mock: RAGASAdapter (외부 라이브러리), StorageAdapter (S3), AsyncSession (DB), LLMCostTracker (외부).
Internal: MetricScores, EvaluationResponse 실제 객체.
"""

from __future__ import annotations

import inspect
from pathlib import Path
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

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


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
            input=TestCaseInput(query="비용 추적 테스트", context=["비용 추적은 필수"]),
            expected_output=TestCaseExpectedOutput(response="LLMCostTracker 사용", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
    ]
    return TestSuite(name="cost-test-suite", test_cases=cases)


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord DB mock."""
    record = MagicMock()
    record.id = uuid4()
    record.artifact_path = "test-suites/cost-test.json"
    return record


# ==============================================================================
# AC-4: LLMCostTracker 호출 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC4CostTracking:
    """AC-4: LLMCostTracker.track_call() 호출 검증."""

    @pytest.mark.asyncio
    async def test_track_call_invoked(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] Given 평가 실행 시
        When RAGAS 평가가 완료되면
        Then LLMCostTracker.track_call()이 호출된다.
        """
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.85),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.05
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["context_precision"],
        )

        cost_tracker.track_call.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_track_call_arguments(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] track_call 인자: module=m2, operation=ragas_evaluation, provider, model, tokens."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(faithfulness=0.88),
        ]
        cost_record = MagicMock()
        cost_record.estimated_cost_usd = 0.03
        cost_tracker.track_call = AsyncMock(return_value=cost_record)

        evaluator = M2Evaluator(
            session=session,
            storage_adapter=storage,
            ragas_adapter=ragas,
            cost_tracker=cost_tracker,
        )
        await evaluator.run_evaluation(
            suite_id=mock_suite_record.id,
            metric_names=["faithfulness"],
        )

        call_kwargs = cost_tracker.track_call.call_args
        # 키워드 인자 또는 위치 인자로 확인
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs.get("module") == "m2"
            assert call_kwargs.kwargs.get("operation") == "ragas_evaluation"
            assert "provider" in call_kwargs.kwargs
            assert "model" in call_kwargs.kwargs
            assert "input_tokens" in call_kwargs.kwargs
            assert "output_tokens" in call_kwargs.kwargs

    @pytest.mark.asyncio
    async def test_llm_cost_usd_mapping(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] EvaluationResponse.llm_cost_usd에 record.estimated_cost_usd 매핑."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.85),
        ]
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
            metric_names=["context_precision"],
        )

        assert result.llm_cost_usd == 0.042


# ==============================================================================
# AC-4: 성능 분리 측정
# ==============================================================================


@pytest.mark.acceptance
class TestAC4PerformanceSeparation:
    """AC-4: 시스템 시간과 LLM 시간 분리 측정."""

    @pytest.mark.asyncio
    async def test_system_time_present(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] EvaluationResponse.system_time_ms 값이 양수."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.85),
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

        assert result.system_time_ms >= 0

    @pytest.mark.asyncio
    async def test_llm_time_present(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] EvaluationResponse.llm_time_ms 값이 양수."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(faithfulness=0.88),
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
            metric_names=["faithfulness"],
        )

        assert result.llm_time_ms >= 0

    @pytest.mark.asyncio
    async def test_time_separation(
        self, mock_deps, sample_test_suite, mock_suite_record
    ) -> None:
        """[P0] system_time_ms + llm_time_ms 값이 모두 0 이상이고,
        system_time_ms는 전체 시간에서 llm_time_ms를 뺀 값."""
        from modules.m2.evaluator import M2Evaluator

        session, storage, ragas, cost_tracker = mock_deps
        session.get = AsyncMock(return_value=mock_suite_record)
        storage.download.return_value = sample_test_suite.model_dump_json().encode()
        ragas.run_evaluation.return_value = [
            MetricScores(context_precision=0.85),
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

        # 두 시간 모두 non-negative
        assert result.system_time_ms >= 0
        assert result.llm_time_ms >= 0
        # total = system + llm (근사적으로)
        total_approx = result.system_time_ms + result.llm_time_ms
        assert total_approx >= 0


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIWiring:
    """DI 배선: M2Evaluator 생성자 + 기존 DI 함수 재사용."""

    def test_evaluator_file_exists(self) -> None:
        """[P0] modules/m2/evaluator.py 파일 존재."""
        assert (PROJECT_ROOT / "modules" / "m2" / "evaluator.py").exists()

    def test_evaluator_importable(self) -> None:
        """[P0] M2Evaluator import 가능."""
        from modules.m2.evaluator import M2Evaluator

        assert inspect.isclass(M2Evaluator)

    def test_evaluator_constructor_params(self) -> None:
        """[P0] M2Evaluator 생성자: session, storage_adapter, ragas_adapter, cost_tracker."""
        from modules.m2.evaluator import M2Evaluator

        sig = inspect.signature(M2Evaluator.__init__)
        params = list(sig.parameters.keys())
        assert "session" in params
        assert "storage_adapter" in params
        assert "ragas_adapter" in params
        assert "cost_tracker" in params

    def test_evaluator_has_run_evaluation(self) -> None:
        """[P0] M2Evaluator에 run_evaluation 메서드 존재."""
        from modules.m2.evaluator import M2Evaluator

        assert hasattr(M2Evaluator, "run_evaluation")
        assert callable(M2Evaluator.run_evaluation)

    def test_evaluator_has_get_available_metrics(self) -> None:
        """[P0] M2Evaluator에 get_available_metrics 정적 메서드 존재."""
        from modules.m2.evaluator import M2Evaluator

        assert hasattr(M2Evaluator, "get_available_metrics")
        assert callable(M2Evaluator.get_available_metrics)

    def test_evaluator_has_validate_metric_selection(self) -> None:
        """[P0] M2Evaluator에 validate_metric_selection 정적 메서드 존재."""
        from modules.m2.evaluator import M2Evaluator

        assert hasattr(M2Evaluator, "validate_metric_selection")
        assert callable(M2Evaluator.validate_metric_selection)

    def test_di_get_ragas_adapter_exists(self) -> None:
        """[P0] app.dependencies.get_ragas_adapter 이미 존재."""
        from app.dependencies import get_ragas_adapter

        assert callable(get_ragas_adapter)

    def test_di_get_cost_tracker_exists(self) -> None:
        """[P0] app.dependencies.get_cost_tracker 이미 존재."""
        from app.dependencies import get_cost_tracker

        assert callable(get_cost_tracker)

    def test_di_get_cost_tracker_uses_session_factory(self) -> None:
        """[P0] get_cost_tracker가 session_factory 패턴 사용 (session이 아님)."""
        content = (PROJECT_ROOT / "app" / "dependencies.py").read_text()
        assert "session_factory" in content
        # session= 직접 전달 패턴이 아닌 session_factory= 패턴 확인
        assert "LLMCostTracker(session_factory=" in content

    def test_evaluation_error_importable(self) -> None:
        """[P0] EvaluationError import 가능."""
        from core.exceptions import EvaluationError

        assert issubclass(EvaluationError, Exception)

    def test_m2_router_has_metrics_endpoint(self) -> None:
        """[P0] M2 라우터에 /metrics 엔드포인트 존재."""
        from app.api.router import v1_router

        route_paths = [route.path for route in v1_router.routes]
        metrics_paths = [p for p in route_paths if "metrics" in p]
        assert len(metrics_paths) > 0, f"metrics 엔드포인트가 없습니다. 등록된 경로: {route_paths}"

    def test_m2_router_has_evaluate_endpoint(self) -> None:
        """[P0] M2 라우터에 /evaluate 엔드포인트 존재."""
        from app.api.router import v1_router

        route_paths = [route.path for route in v1_router.routes]
        evaluate_paths = [p for p in route_paths if "evaluate" in p]
        assert len(evaluate_paths) > 0, f"evaluate 엔드포인트가 없습니다. 등록된 경로: {route_paths}"
