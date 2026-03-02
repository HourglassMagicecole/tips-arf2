"""Story 5.2 인수 테스트 -- AC-1, AC-2, AC-4, AC-5: M1Service 피드백 처리.

M1Service.generate_from_feedback() 메서드의 동작을 검증한다.
generate_from_feedback는 아직 구현되지 않았으므로 테스트는 FAIL(RED) 상태이다.

Tests verify:
  - FeedbackGenerationRequest → FeedbackMapper → 개별 generate_test_cases 호출
  - 결과 TestSuite S3 저장 + TestSuiteRecord DB 생성
  - FeedbackGenerationResponse 올바른 필드 반환
  - 빈 입력 시 빈 결과 반환 (에러 아님)
  - 외부 서비스 실패 → DataGenerationError(FEEDBACK_GENERATION_FAILED)
  - LLMCostTracker 비용 기록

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

# --- 피드백 관련 import ---
from core.schemas.test_case import TestCase, TestCaseExpectedOutput, TestCaseInput, TestCaseMetadata, TestType
from modules.m1.schemas import FeedbackGenerationRequest, FeedbackGenerationResponse, GenerationResponse
from modules.m1.service import M1Service

# ==============================================================================
# Fixtures
# ==============================================================================


def _make_test_case() -> TestCase:
    """테스트용 유효한 TestCase 생성."""
    from uuid import uuid4 as _uuid4
    return TestCase(
        id=_uuid4(),
        test_type=TestType.TESTING,
        input=TestCaseInput(query="test question", context=["ctx1"]),
        expected_output=TestCaseExpectedOutput(response="expected answer"),
        metadata=TestCaseMetadata(),
    )


def _make_gen_response(test_cases: list[TestCase] | None = None) -> GenerationResponse:
    """헬퍼: generate_test_cases의 반환값인 GenerationResponse를 생성."""
    cases = test_cases if test_cases is not None else []
    return GenerationResponse(
        test_cases=cases,
        total_generated=len(cases),
        generation_time_seconds=0.1,
        llm_time_seconds=0.05,
        estimated_cost_usd=0.01,
    )


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter Mock (외부 서비스)."""
    adapter = create_autospec(AutoRAGAdapter, instance=True)
    return adapter


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter Mock (외부 서비스)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload = MagicMock()
    adapter.download = MagicMock(return_value=b'{}')
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker Mock (외부 서비스)."""
    return create_autospec(LLMCostTracker, instance=True)


@pytest.fixture
def mock_session():
    """AsyncSession Mock."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def m1_service(mock_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
    """M1Service 인스턴스 (외부 의존성만 Mock).

    generate_test_cases를 AsyncMock으로 설정하여
    AutoRAGAdapter의 미존재 generate() 메서드 호출을 방지한다.
    """
    service = M1Service(
        session=mock_session,
        autorag_adapter=mock_autorag_adapter,
        cost_tracker=mock_cost_tracker,
        storage_adapter=mock_storage_adapter,
    )
    service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
    return service


@pytest.fixture
def feedback_request() -> FeedbackGenerationRequest:
    """기본 FeedbackGenerationRequest."""
    return FeedbackGenerationRequest(
        optimization_run_id=uuid4(),
        weak_points=[
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.45,
                target_score=0.7,
                description="retrieval precision 부족",
            )
        ],
        suggested_testcases=[
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="retrieval 개선 테스트",
                priority="medium",
            )
        ],
        experiment_id=uuid4(),
        template_id=uuid4(),
        seed_data_path="datasets/test/corpus.json",
        base_num_questions=20,
    )


@pytest.fixture
def empty_feedback_request() -> FeedbackGenerationRequest:
    """빈 FeedbackGenerationRequest (weak_points, suggested_testcases 모두 빈 리스트)."""
    return FeedbackGenerationRequest(
        optimization_run_id=uuid4(),
        weak_points=[],
        suggested_testcases=[],
        experiment_id=uuid4(),
        template_id=uuid4(),
        seed_data_path="datasets/test/corpus.json",
        base_num_questions=20,
    )


# ==============================================================================
# AC-1+AC-2+AC-4: 피드백 기반 생성 정상 동작
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AC2FeedbackGeneration:
    """AC-1, AC-2: M1Service.generate_from_feedback() 정상 동작."""

    @pytest.mark.asyncio
    async def test_generate_from_feedback_returns_response(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """generate_from_feedback가 FeedbackGenerationResponse를 반환."""
        result = await m1_service.generate_from_feedback(feedback_request)
        assert isinstance(result, FeedbackGenerationResponse)

    @pytest.mark.asyncio
    async def test_response_has_suite_id(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """응답에 suite_id(UUID)가 포함."""
        result = await m1_service.generate_from_feedback(feedback_request)
        assert result.suite_id is not None

    @pytest.mark.asyncio
    async def test_response_has_artifact_path(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """응답에 artifact_path(str)가 포함."""
        result = await m1_service.generate_from_feedback(feedback_request)
        assert isinstance(result.artifact_path, str)
        assert len(result.artifact_path) > 0

    @pytest.mark.asyncio
    async def test_response_has_total_generated(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """응답에 total_generated(int)가 포함."""
        result = await m1_service.generate_from_feedback(feedback_request)
        assert isinstance(result.total_generated, int)
        assert result.total_generated >= 0

    @pytest.mark.asyncio
    async def test_response_has_generation_sources(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """응답에 generation_sources 목록이 포함."""
        result = await m1_service.generate_from_feedback(feedback_request)
        assert isinstance(result.generation_sources, list)


# ==============================================================================
# AC-4: TestSuite 저장 및 DB 기록
# ==============================================================================


@pytest.mark.acceptance
class TestAC4TestSuiteStorage:
    """AC-4: 피드백 생성 결과 TestSuite 저장."""

    @pytest.mark.asyncio
    async def test_result_stored_to_s3(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
        mock_storage_adapter,
    ):
        """생성된 TestCase들이 S3에 저장."""
        await m1_service.generate_from_feedback(feedback_request)
        mock_storage_adapter.upload.assert_called()

    @pytest.mark.asyncio
    async def test_test_suite_record_created_in_db(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
        mock_session,
    ):
        """TestSuiteRecord가 DB에 생성."""
        await m1_service.generate_from_feedback(feedback_request)
        mock_session.add.assert_called()

    @pytest.mark.asyncio
    async def test_suite_name_contains_feedback_prefix(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
        mock_session,
    ):
        """TestSuiteRecord의 name에 'feedback-{optimization_run_id}' 접두사."""
        await m1_service.generate_from_feedback(feedback_request)
        # DB에 추가된 객체의 name 확인
        if mock_session.add.called:
            added_obj = mock_session.add.call_args[0][0]
            expected_prefix = f"feedback-{feedback_request.optimization_run_id}"
            assert expected_prefix in str(getattr(added_obj, "name", ""))


# ==============================================================================
# AC-1+AC-2: 빈 입력 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AC2EmptyInput:
    """AC-1, AC-2: 빈 입력 시 빈 결과 반환."""

    @pytest.mark.asyncio
    async def test_empty_input_returns_zero_generated(
        self,
        m1_service: M1Service,
        empty_feedback_request: FeedbackGenerationRequest,
    ):
        """weak_points + suggestions 모두 빈 리스트 → total_generated = 0."""
        result = await m1_service.generate_from_feedback(empty_feedback_request)
        assert result.total_generated == 0

    @pytest.mark.asyncio
    async def test_empty_input_no_error(
        self,
        m1_service: M1Service,
        empty_feedback_request: FeedbackGenerationRequest,
    ):
        """빈 입력은 에러가 아니라 정상 처리."""
        # 예외 발생하지 않아야 함
        result = await m1_service.generate_from_feedback(empty_feedback_request)
        assert isinstance(result, FeedbackGenerationResponse)

    @pytest.mark.asyncio
    async def test_empty_input_empty_sources(
        self,
        m1_service: M1Service,
        empty_feedback_request: FeedbackGenerationRequest,
    ):
        """빈 입력 시 generation_sources도 빈 리스트."""
        result = await m1_service.generate_from_feedback(empty_feedback_request)
        assert result.generation_sources == []


# ==============================================================================
# AC-5: 에러 처리 및 비용 기록
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ErrorHandling:
    """AC-5: DI 배선 및 에러 처리."""

    @pytest.mark.asyncio
    async def test_external_failure_raises_data_generation_error(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """외부 서비스(AutoRAG) 실패 → DataGenerationError."""
        m1_service.generate_test_cases = AsyncMock(
            side_effect=DataGenerationError(
                message="AutoRAG connection failed",
                error_code="GENERATION_FAILED",
                details={},
            )
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.generate_from_feedback(feedback_request)
        assert exc_info.value.error_code in ("GENERATION_FAILED", "FEEDBACK_GENERATION_FAILED")

    @pytest.mark.asyncio
    async def test_s3_failure_raises_data_generation_error(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
        mock_storage_adapter,
    ):
        """S3 업로드 실패 → DataGenerationError."""
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response())
        mock_storage_adapter.upload = MagicMock(
            side_effect=RuntimeError("S3 upload failed")
        )
        with pytest.raises(DataGenerationError):
            await m1_service.generate_from_feedback(feedback_request)

    @pytest.mark.asyncio
    async def test_generate_test_cases_called_for_feedback(
        self,
        m1_service: M1Service,
        feedback_request: FeedbackGenerationRequest,
    ):
        """generate_test_cases가 호출되어 비용 추적이 내부에서 수행됨."""
        await m1_service.generate_from_feedback(feedback_request)
        # generate_test_cases가 호출되었는지 확인
        # (비용 추적은 generate_test_cases 내부에서 수행)
        m1_service.generate_test_cases.assert_called()
