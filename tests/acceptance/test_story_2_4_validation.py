"""Story 2.4 인수 테스트 — AC-2: Validator 품질 검증 로직.

Tests verify:
  - M1Validator 기본 구조 (DI: RAGASAdapter + LLMCostTracker)
  - validate_test_cases: PASSED/FAILED 상태 설정, 스키마 사전 검사
  - LLMCostTracker.track_call 호출 (await 필수)
  - ValidationResult/ValidateRequest 스키마
  - POST /api/v1/m1/validate 엔드포인트

Mock: RAGASAdapter, LLMCostTracker (외부) mock 허용.
Internal: TestCase, ValidationResult, M1Validator 실제 객체.
"""

import inspect
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from core.exceptions import DataGenerationError
from core.schemas.evaluation_result import MetricScores
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

_HIGH_SCORES = MetricScores(
    faithfulness=0.85, answer_relevancy=0.92, context_precision=None, context_recall=None, context_f1=None, ndcg=None
)
_LOW_SCORES = MetricScores(
    faithfulness=0.2, answer_relevancy=0.1, context_precision=None, context_recall=None, context_f1=None, ndcg=None
)


@pytest.fixture
def mock_ragas():
    """RAGASAdapter mock (외부 래퍼)."""
    from core.adapters.ragas_adapter import RAGASAdapter

    a = MagicMock(spec=RAGASAdapter)
    a.run_evaluation.return_value = [_HIGH_SCORES, _HIGH_SCORES]
    return a


@pytest.fixture
def mock_tracker():
    """LLMCostTracker mock (외부 DB)."""
    from core.middleware.cost_tracker import LLMCostTracker

    t = AsyncMock(spec=LLMCostTracker)
    t.track_call.return_value = MagicMock(estimated_cost_usd=0.03)
    return t


@pytest.fixture
def valid_cases():
    """유효한 TestCase 2개."""
    return [
        TestCase(
            input=TestCaseInput(query="RAG 정확도?", context=["검색+생성"]),
            expected_output=TestCaseExpectedOutput(response="Precision으로 측정", retrieval_gt=["d1"]),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(query="인젝션?", context=["악의적 입력"]),
            expected_output=TestCaseExpectedOutput(response="보안 위협", retrieval_gt=["d2"]),
            test_type=TestType.SECURITY,
        ),
    ]


@pytest.fixture
def invalid_empty_query():
    """공백 query TestCase."""
    return TestCase(
        input=TestCaseInput(query=" ", context=[]),
        expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=[]),
        test_type=TestType.TESTING,
    )


@pytest.fixture
def invalid_empty_response():
    """공백 response TestCase."""
    return TestCase(
        input=TestCaseInput(query="유효한 질문", context=["ctx"]),
        expected_output=TestCaseExpectedOutput(response=" ", retrieval_gt=[]),
        test_type=TestType.TESTING,
    )


def _validator(mock_ragas, mock_tracker):
    from modules.m1.validator import M1Validator

    return M1Validator(mock_ragas, mock_tracker)


# ==============================================================================
# AC-2: M1Validator 기본 구조
# ==============================================================================


@pytest.mark.acceptance
class TestAC2Basic:
    """AC-2: M1Validator 기본 구조."""

    def test_file_exists(self) -> None:
        """[P0] modules/m1/validator.py 존재."""
        assert (PROJECT_ROOT / "modules" / "m1" / "validator.py").exists()

    def test_importable_and_is_class(self) -> None:
        """[P0] M1Validator import + 클래스."""
        from modules.m1.validator import M1Validator

        assert inspect.isclass(M1Validator)

    def test_constructor_two_deps(self) -> None:
        """[P0] 생성자: ragas_adapter + cost_tracker."""
        from modules.m1.validator import M1Validator

        params = [p for p in inspect.signature(M1Validator.__init__).parameters if p != "self"]
        assert params == ["ragas_adapter", "cost_tracker"]

    def test_exported_from_init(self) -> None:
        """[P0] modules/m1/__init__.py에서 re-export."""
        from modules.m1 import M1Validator

        assert inspect.isclass(M1Validator)

    def test_validate_test_cases_is_async(self) -> None:
        """[P0] validate_test_cases는 async."""
        from modules.m1.validator import M1Validator

        assert inspect.iscoroutinefunction(M1Validator.validate_test_cases)


# ==============================================================================
# AC-2: validate_test_cases 정상 흐름
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ValidateFlow:
    """AC-2: validate_test_cases 정상 흐름."""

    @pytest.mark.asyncio
    async def test_returns_validation_result(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] ValidationResult 반환."""
        from modules.m1.schemas import ValidationResult

        result = await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        assert isinstance(result, ValidationResult)

    @pytest.mark.asyncio
    async def test_result_has_required_fields(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] total, passed, failed, validated_cases 필드."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        for attr in ("total", "passed", "failed", "validated_cases", "validation_time_seconds"):
            assert hasattr(r, attr)

    @pytest.mark.asyncio
    async def test_passed_above_threshold(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] 임계값 이상 -> PASSED."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        assert any(tc.validation_status == ValidationStatus.PASSED for tc in r.validated_cases)

    @pytest.mark.asyncio
    async def test_failed_below_threshold(self, mock_tracker) -> None:
        """[P0] 임계값 미만 -> FAILED."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_LOW_SCORES]
        cases = [
            TestCase(
                input=TestCaseInput(query="q", context=["c"]),
                expected_output=TestCaseExpectedOutput(response="r", retrieval_gt=[]),
                test_type=TestType.TESTING,
            )
        ]
        r = await _validator(ragas, mock_tracker).validate_test_cases(cases)
        assert any(tc.validation_status == ValidationStatus.FAILED for tc in r.validated_cases)

    @pytest.mark.asyncio
    async def test_total_equals_passed_plus_failed(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] total == passed + failed."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        assert r.total == r.passed + r.failed

    @pytest.mark.asyncio
    async def test_ragas_run_evaluation_called(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] RAGASAdapter.run_evaluation 호출 확인."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        mock_ragas.run_evaluation.assert_called_once()


# ==============================================================================
# AC-2: 스키마 사전 검사 (pre_validate)
# ==============================================================================


@pytest.mark.acceptance
class TestAC2PreValidation:
    """AC-2: 스키마 사전 검사."""

    @pytest.mark.asyncio
    async def test_empty_query_failed(self, mock_ragas, mock_tracker, invalid_empty_query) -> None:
        """[P0] 빈 query -> FAILED."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases([invalid_empty_query])
        assert r.failed >= 1

    @pytest.mark.asyncio
    async def test_empty_response_failed(self, mock_ragas, mock_tracker, invalid_empty_response) -> None:
        """[P0] 빈 response -> FAILED."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases([invalid_empty_response])
        assert r.failed >= 1

    @pytest.mark.asyncio
    async def test_invalid_not_sent_to_ragas(self, mock_ragas, mock_tracker, invalid_empty_query) -> None:
        """[P1] 무효 케이스는 RAGASAdapter에 미전달."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases([invalid_empty_query])
        if mock_ragas.run_evaluation.called:
            assert len(mock_ragas.run_evaluation.call_args[0][0]) == 0

    @pytest.mark.asyncio
    async def test_mixed_valid_invalid(self, mock_ragas, mock_tracker, invalid_empty_query) -> None:
        """[P0] 유효+무효 혼합: 유효만 RAGAS, 무효는 FAILED."""
        mock_ragas.run_evaluation.return_value = [_HIGH_SCORES]
        valid = TestCase(
            input=TestCaseInput(query="유효한 질문", context=["ctx"]),
            expected_output=TestCaseExpectedOutput(response="유효한 응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases([valid, invalid_empty_query])
        assert r.total == 2 and r.failed >= 1


# ==============================================================================
# AC-2: LLM 비용 추적
# ==============================================================================


@pytest.mark.acceptance
class TestAC2CostTracking:
    """AC-2: LLMCostTracker 비용 기록."""

    @pytest.mark.asyncio
    async def test_track_call_invoked(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] track_call 호출."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        mock_tracker.track_call.assert_called_once()

    @pytest.mark.asyncio
    async def test_correct_module_operation(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] module='m1', operation='validate'."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        kw = mock_tracker.track_call.call_args.kwargs
        assert kw.get("module") == "m1" and kw.get("operation") == "validate"

    @pytest.mark.asyncio
    async def test_token_estimates_included(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P1] input_tokens, output_tokens 포함."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        kw = mock_tracker.track_call.call_args.kwargs
        assert kw.get("input_tokens", 0) > 0 and kw.get("output_tokens", 0) > 0

    @pytest.mark.asyncio
    async def test_track_call_awaited(self, mock_ragas, mock_tracker, valid_cases) -> None:
        """[P0] track_call은 await됨."""
        await _validator(mock_ragas, mock_tracker).validate_test_cases(valid_cases)
        mock_tracker.track_call.assert_awaited_once()


# ==============================================================================
# AC-2: 스키마 + 빈 입력 + 에러 전파
# ==============================================================================


@pytest.mark.acceptance
class TestAC2SchemasAndEdgeCases:
    """AC-2: 스키마, 빈 입력, 에러 전파."""

    def test_validation_result_importable(self) -> None:
        """[P0] ValidationResult import 가능."""
        from modules.m1.schemas import ValidationResult

        assert "validated_cases" in ValidationResult.model_fields

    def test_validate_request_importable(self) -> None:
        """[P0] ValidateRequest import 가능."""
        from modules.m1.schemas import ValidateRequest

        assert "test_cases" in ValidateRequest.model_fields

    def test_validate_request_empty_raises(self) -> None:
        """[P0] 빈 test_cases -> ValidationError."""
        from pydantic import ValidationError as PydanticValidationError

        from modules.m1.schemas import ValidateRequest

        with pytest.raises(PydanticValidationError):
            ValidateRequest(test_cases=[])

    @pytest.mark.asyncio
    async def test_empty_list_zero_counts(self, mock_ragas, mock_tracker) -> None:
        """[P1] 빈 리스트 -> total=0, passed=0, failed=0."""
        r = await _validator(mock_ragas, mock_tracker).validate_test_cases([])
        assert r.total == 0 and r.passed == 0 and r.failed == 0

    @pytest.mark.asyncio
    async def test_ragas_failure_propagated(self, mock_tracker, valid_cases) -> None:
        """[P0] RAGASAdapter 실패 -> DataGenerationError 전파."""
        from core.adapters.ragas_adapter import RAGASAdapter

        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.side_effect = DataGenerationError(message="실패", error_code="RAGAS_EVALUATION_FAILED")
        with pytest.raises(DataGenerationError):
            await _validator(ragas, mock_tracker).validate_test_cases(valid_cases)


# ==============================================================================
# AC-2: POST /api/v1/m1/validate
# ==============================================================================


@pytest.mark.acceptance
class TestAC2API:
    """AC-2: POST /api/v1/m1/validate 엔드포인트."""

    def _make_app(self):
        from app.dependencies import get_cost_tracker, get_ragas_adapter, get_settings
        from app.main import create_app
        from core.config import Settings

        s = Settings(
            database_url="postgresql+asyncpg://t:t@localhost/db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="k",
            s3_secret_key="s",
            s3_bucket_name="b",
        )
        return create_app(settings=s), s, get_settings, get_ragas_adapter, get_cost_tracker

    def test_endpoint_exists(self) -> None:
        """[P0] m1.py에 validate 엔드포인트 정의."""
        assert "validate" in (PROJECT_ROOT / "app" / "api" / "v1" / "m1.py").read_text()

    def test_normal_response(self) -> None:
        """[P0] 정상 요청 -> APIResponse 형식."""
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        app, s, gs, gra, gct = self._make_app()
        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.return_value = [_HIGH_SCORES]
        tracker = AsyncMock(spec=LLMCostTracker)
        tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.03)
        app.dependency_overrides[gs] = lambda: s
        app.dependency_overrides[gra] = lambda: ragas
        app.dependency_overrides[gct] = lambda: tracker
        resp = TestClient(app).post(
            "/api/v1/m1/validate",
            json={
                "test_cases": [
                    {
                        "input": {"query": "q", "context": ["c"]},
                        "expected_output": {"response": "r", "retrieval_gt": []},
                        "test_type": "testing",
                    }
                ]
            },
        )
        assert resp.status_code == 200
        d = resp.json()
        assert d["status"] == "success" and "validated_cases" in d["data"]

    def test_empty_test_cases_422(self) -> None:
        """[P1] 빈 test_cases -> 422."""
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        app, s, gs, gra, gct = self._make_app()
        app.dependency_overrides[gs] = lambda: s
        app.dependency_overrides[gra] = lambda: MagicMock(spec=RAGASAdapter)
        app.dependency_overrides[gct] = lambda: AsyncMock(spec=LLMCostTracker)
        assert TestClient(app).post("/api/v1/m1/validate", json={"test_cases": []}).status_code == 422

    def test_ragas_failure_error_response(self) -> None:
        """[P1] RAGAS 실패 -> 에러 응답."""
        from core.adapters.ragas_adapter import RAGASAdapter
        from core.middleware.cost_tracker import LLMCostTracker

        app, s, gs, gra, gct = self._make_app()
        ragas = MagicMock(spec=RAGASAdapter)
        ragas.run_evaluation.side_effect = DataGenerationError(message="실패", error_code="RAGAS_EVALUATION_FAILED")
        app.dependency_overrides[gs] = lambda: s
        app.dependency_overrides[gra] = lambda: ragas
        app.dependency_overrides[gct] = lambda: AsyncMock(spec=LLMCostTracker)
        resp = TestClient(app).post(
            "/api/v1/m1/validate",
            json={
                "test_cases": [
                    {
                        "input": {"query": "q", "context": ["c"]},
                        "expected_output": {"response": "r", "retrieval_gt": []},
                        "test_type": "testing",
                    }
                ]
            },
        )
        assert resp.status_code == 400
        d = resp.json()
        assert d["status"] == "error" and "RAGAS" in d["error"]["code"]
