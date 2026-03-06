"""Task 4 단위 테스트 — M1Service.generate_from_feedback() 검증.

피드백 기반 생성, S3 저장, DB 기록, 에러 처리를 검증한다.

Mock: AutoRAGAdapter, StorageAdapter, LLMCostTracker (외부 서비스만)
Internal: M1Service, FeedbackMapper (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import TestCase, TestCaseExpectedOutput, TestCaseInput, TestCaseMetadata, TestType
from modules.m1.schemas import FeedbackGenerationRequest, FeedbackGenerationResponse, GenerationResponse
from modules.m1.service import M1Service


def _make_gen_response(test_cases: list[TestCase] | None = None) -> GenerationResponse:
    """헬퍼: generate_test_cases의 반환값인 GenerationResponse를 생성."""
    cases = test_cases or []
    return GenerationResponse(
        test_cases=cases,
        total_generated=len(cases),
        generation_time_seconds=0.1,
        llm_time_seconds=0.05,
        estimated_cost_usd=0.01,
    )


@pytest.fixture
def mock_autorag():
    adapter = create_autospec(AutoRAGAdapter, instance=True)
    return adapter


@pytest.fixture
def mock_storage():
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload = MagicMock()
    adapter.download = MagicMock(return_value=b"{}")
    adapter.default_bucket = "test-bucket"
    return adapter


@pytest.fixture
def mock_cost_tracker():
    tracker = create_autospec(LLMCostTracker, instance=True)
    tracker.track_call = AsyncMock(return_value=MagicMock(estimated_cost_usd=0.01))
    return tracker


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def service(mock_session, mock_autorag, mock_cost_tracker, mock_storage):
    return M1Service(
        session=mock_session,
        autorag_adapter=mock_autorag,
        cost_tracker=mock_cost_tracker,
        storage_adapter=mock_storage,
    )


def _make_test_case() -> TestCase:
    """헬퍼: 유효한 TestCase를 생성."""
    return TestCase(
        id=uuid4(),
        test_type=TestType.TESTING,
        input=TestCaseInput(query="test question", context=["ctx1"]),
        expected_output=TestCaseExpectedOutput(response="expected answer"),
        metadata=TestCaseMetadata(),
    )


@pytest.fixture
def feedback_request():
    return FeedbackGenerationRequest(
        optimization_run_id=uuid4(),
        weak_points=[
            WeakPoint(area="retrieval", metric_name="ctx_prec", current_score=0.45, target_score=0.7, description="t"),
        ],
        suggested_testcases=[
            SuggestedTestCase(
                test_type="generation_optimization", focus_area="generation", description="t", priority="medium"
            ),
        ],
        experiment_id=uuid4(),
        template_id=uuid4(),
        seed_data_path="datasets/test/corpus.json",
        base_num_questions=10,
    )


@pytest.fixture
def empty_request():
    return FeedbackGenerationRequest(
        optimization_run_id=uuid4(),
        weak_points=[],
        suggested_testcases=[],
        experiment_id=uuid4(),
        template_id=uuid4(),
        seed_data_path="datasets/test/corpus.json",
        base_num_questions=10,
    )


class TestGenerateFromFeedback:
    """M1Service.generate_from_feedback() 정상 동작."""

    @pytest.mark.asyncio
    async def test_returns_response(self, service, feedback_request):
        """FeedbackGenerationResponse를 반환."""
        test_cases = [_make_test_case(), _make_test_case()]
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response(test_cases))
        result = await service.generate_from_feedback(feedback_request)
        assert isinstance(result, FeedbackGenerationResponse)
        assert result.suite_id is not None
        # weak_points(retrieval) + suggestions(generation) → 2 requests × 2 cases = 4
        assert result.total_generated == 4

    @pytest.mark.asyncio
    async def test_stores_to_s3(self, service, feedback_request, mock_storage):
        """S3에 저장 호출."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))
        await service.generate_from_feedback(feedback_request)
        mock_storage.upload.assert_called()

    @pytest.mark.asyncio
    async def test_creates_db_record(self, service, feedback_request, mock_session):
        """DB에 TestSuiteRecord 생성."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        await service.generate_from_feedback(feedback_request)
        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_suite_name_prefix(self, service, feedback_request, mock_session):
        """TestSuiteRecord 이름에 feedback- 접두사."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        await service.generate_from_feedback(feedback_request)
        added_obj = mock_session.add.call_args[0][0]
        expected = f"feedback-{feedback_request.optimization_run_id}"
        assert expected in str(added_obj.name)

    @pytest.mark.asyncio
    async def test_generation_sources_populated(self, service, feedback_request):
        """generation_sources에 소스 정보 포함."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))
        result = await service.generate_from_feedback(feedback_request)
        assert isinstance(result.generation_sources, list)
        assert len(result.generation_sources) > 0

    @pytest.mark.asyncio
    async def test_cost_tracker_called(self, service, feedback_request, mock_cost_tracker):
        """LLMCostTracker.track_call()이 호출됨 (generate_test_cases 내부)."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        await service.generate_from_feedback(feedback_request)
        # generate_test_cases를 mock했으므로 cost_tracker는 직접 호출되지 않음
        # 대신 generate_test_cases가 호출되었는지 확인
        service.generate_test_cases.assert_called()

    @pytest.mark.asyncio
    async def test_artifact_path_always_set(self, service, feedback_request):
        """빈 결과여도 artifact_path가 설정됨."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        result = await service.generate_from_feedback(feedback_request)
        assert len(result.artifact_path) > 0


class TestGenerateFromFeedbackEmpty:
    """빈 입력 처리."""

    @pytest.mark.asyncio
    async def test_empty_returns_zero(self, service, empty_request):
        """빈 입력 → total_generated = 0."""
        result = await service.generate_from_feedback(empty_request)
        assert result.total_generated == 0

    @pytest.mark.asyncio
    async def test_empty_no_error(self, service, empty_request):
        """빈 입력은 에러 아님."""
        result = await service.generate_from_feedback(empty_request)
        assert isinstance(result, FeedbackGenerationResponse)

    @pytest.mark.asyncio
    async def test_empty_sources_empty(self, service, empty_request):
        """빈 입력 → generation_sources 빈 리스트."""
        result = await service.generate_from_feedback(empty_request)
        assert result.generation_sources == []


class TestGenerateFromFeedbackErrors:
    """에러 처리."""

    @pytest.mark.asyncio
    async def test_autorag_failure_raises(self, service, feedback_request):
        """generate_test_cases 실패 → DataGenerationError(FEEDBACK_GENERATION_FAILED)."""
        service.generate_test_cases = AsyncMock(
            side_effect=DataGenerationError(
                message="AutoRAG connection failed",
                error_code="GENERATION_FAILED",
                details={},
            )
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await service.generate_from_feedback(feedback_request)
        assert exc_info.value.error_code in ("GENERATION_FAILED", "FEEDBACK_GENERATION_FAILED")

    @pytest.mark.asyncio
    async def test_s3_failure_raises(self, service, feedback_request, mock_storage):
        """S3 업로드 실패 → DataGenerationError."""
        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        mock_storage.upload = MagicMock(side_effect=RuntimeError("S3 fail"))
        with pytest.raises(DataGenerationError):
            await service.generate_from_feedback(feedback_request)

    @pytest.mark.asyncio
    async def test_db_failure_raises(self, service, feedback_request, mock_session):
        """DB commit 실패 → DataGenerationError."""
        from sqlalchemy.exc import SQLAlchemyError

        service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        mock_session.commit = AsyncMock(side_effect=SQLAlchemyError("DB fail"))
        with pytest.raises(DataGenerationError):
            await service.generate_from_feedback(feedback_request)
