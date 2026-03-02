"""Story 4.6 인수 테스트 -- AC-2: M3Service.transfer_feedback() 서비스 메서드.

M3Service.transfer_feedback() 메서드의 정상 경로, 빈 리스트 경로, 에러 경로를 검증한다.
이 메서드는 아직 구현되지 않았으므로 테스트는 FAIL(RED) 상태이다.

Tests verify:
  - 정상 경로: S3에 JSON 저장 + TransferFeedbackResponse 반환
  - S3 경로: feedback/{optimization_run_id}.json
  - 빈 리스트 경로: weak_points=[], suggested_testcases=[] → 정상 저장
  - 에러 경로: S3 에러 → OptimizationError 변환
  - 에러 코드: "M3_TRANSFER_FEEDBACK_FAILED"

Mock: StorageAdapter (외부 서비스 — autospec=True, AI-P2)
Internal: M3Service, M3Analyzer, TransferFeedbackRequest/Response (실제 객체)
"""

from __future__ import annotations

from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import ARFBaseError, OptimizationError
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    """StorageAdapter mock (autospec=True, AI-P2)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload.return_value = "feedback/test.json"
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def mock_autorag_adapter() -> MagicMock:
    """AutoRAGAdapter mock (autospec=True, AI-P2)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def analyzer() -> M3Analyzer:
    """실제 M3Analyzer 인스턴스."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def m3_service(
    mock_autorag_adapter: MagicMock,
    mock_storage_adapter: MagicMock,
    analyzer: M3Analyzer,
):
    """M3Service 인스턴스 (StorageAdapter만 Mock)."""
    from modules.m3.service import M3Service

    return M3Service(
        autorag_adapter=mock_autorag_adapter,
        storage_adapter=mock_storage_adapter,
        analyzer=analyzer,
    )


@pytest.fixture
def sample_weak_points() -> list[WeakPoint]:
    """샘플 WeakPoint 리스트."""
    return [
        WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.45,
            target_score=0.7,
            description="retrieval context_precision below threshold",
        ),
    ]


@pytest.fixture
def sample_suggested_testcases() -> list[SuggestedTestCase]:
    """샘플 SuggestedTestCase 리스트."""
    return [
        SuggestedTestCase(
            test_type="retrieval_optimization",
            focus_area="retrieval",
            description="Improve context_precision",
            priority="medium",
        ),
    ]


# ==============================================================================
# AC-2: 정상 경로 — S3 저장 + Response 반환
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ServiceNormalPath:
    """AC-2: M3Service.transfer_feedback() 정상 경로."""

    @pytest.mark.asyncio
    async def test_transfer_feedback_returns_response(
        self,
        m3_service,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given 유효한 TransferFeedbackRequest
        When transfer_feedback 호출하면
        Then TransferFeedbackResponse를 반환한다.
        """
        from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse

        opt_run_id = uuid4()
        request = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        result = await m3_service.transfer_feedback(request)

        assert isinstance(result, TransferFeedbackResponse)
        assert result.feedback_id is not None
        assert result.total_weak_points == 1
        assert result.total_suggestions == 1

    @pytest.mark.asyncio
    async def test_transfer_feedback_s3_path_format(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given TransferFeedbackRequest 처리 시
        When S3 업로드 경로를 확인하면
        Then feedback/{optimization_run_id}.json 형식이다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        opt_run_id = uuid4()
        request = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        result = await m3_service.transfer_feedback(request)

        # S3 upload 호출 검증
        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args[0]
        bucket = call_args[0]
        key = call_args[1]
        assert bucket == "tips-arf2"
        expected_key = f"feedback/{opt_run_id}.json"
        assert key == expected_key
        assert result.artifact_path == expected_key

    @pytest.mark.asyncio
    async def test_transfer_feedback_s3_upload_data_contains_required_fields(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given TransferFeedbackRequest 처리 시
        When S3에 업로드되는 데이터를 확인하면
        Then optimization_run_id, weak_points, suggested_testcases 필드가 포함된다.
        """
        import json

        from modules.m3.schemas import TransferFeedbackRequest

        opt_run_id = uuid4()
        request = TransferFeedbackRequest(
            optimization_run_id=opt_run_id,
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        await m3_service.transfer_feedback(request)

        call_args = mock_storage_adapter.upload.call_args[0]
        json_data = call_args[2]
        # str 또는 bytes → dict로 변환
        if isinstance(json_data, bytes):
            json_data = json_data.decode("utf-8")
        parsed = json.loads(json_data) if isinstance(json_data, str) else json_data

        assert "optimization_run_id" in parsed
        assert "weak_points" in parsed
        assert "suggested_testcases" in parsed
        assert str(opt_run_id) == parsed["optimization_run_id"]
        assert len(parsed["weak_points"]) == 1
        assert len(parsed["suggested_testcases"]) == 1

    @pytest.mark.asyncio
    async def test_transfer_feedback_upload_called_once(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given transfer_feedback 호출 시
        When S3 업로드를 확인하면
        Then upload가 정확히 1회 호출된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        await m3_service.transfer_feedback(request)
        mock_storage_adapter.upload.assert_called_once()


# ==============================================================================
# AC-2: 빈 리스트 경로
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ServiceEmptyListPath:
    """AC-2: weak_points=[], suggested_testcases=[]인 경우 정상 저장."""

    @pytest.mark.asyncio
    async def test_empty_lists_returns_response(
        self,
        m3_service,
    ):
        """Given weak_points=[], suggested_testcases=[]
        When transfer_feedback 호출하면
        Then 정상 TransferFeedbackResponse 반환 (에러 아님).
        """
        from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        result = await m3_service.transfer_feedback(request)

        assert isinstance(result, TransferFeedbackResponse)
        assert result.total_weak_points == 0
        assert result.total_suggestions == 0

    @pytest.mark.asyncio
    async def test_empty_lists_still_uploads_to_s3(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
    ):
        """Given 빈 리스트 요청
        When transfer_feedback 호출하면
        Then S3에 정상 업로드된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        await m3_service.transfer_feedback(request)
        mock_storage_adapter.upload.assert_called_once()


# ==============================================================================
# AC-2: 에러 경로 — OptimizationError 변환
# ==============================================================================


@pytest.mark.acceptance
class TestAC2ServiceErrorPath:
    """AC-2: S3 에러 → OptimizationError(M3_TRANSFER_FEEDBACK_FAILED) 변환."""

    @pytest.mark.asyncio
    async def test_s3_error_raises_optimization_error(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
        sample_weak_points: list[WeakPoint],
        sample_suggested_testcases: list[SuggestedTestCase],
    ):
        """Given S3 upload에서 예외 발생
        When transfer_feedback 호출하면
        Then OptimizationError 발생.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        mock_storage_adapter.upload.side_effect = Exception("S3 connection failed")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=sample_weak_points,
            suggested_testcases=sample_suggested_testcases,
        )
        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.transfer_feedback(request)
        assert exc_info.value.error_code == "M3_TRANSFER_FEEDBACK_FAILED"

    @pytest.mark.asyncio
    async def test_s3_error_is_arfbaseerror_subclass(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
    ):
        """Given S3 upload에서 예외 발생
        When 예외를 확인하면
        Then ARFBaseError 계층이다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        mock_storage_adapter.upload.side_effect = Exception("S3 failed")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        with pytest.raises(ARFBaseError):
            await m3_service.transfer_feedback(request)

    @pytest.mark.asyncio
    async def test_optimization_error_preserves_details(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
    ):
        """Given S3 upload에서 예외 발생
        When OptimizationError의 details를 확인하면
        Then original_error 정보가 포함된다.
        """
        from modules.m3.schemas import TransferFeedbackRequest

        mock_storage_adapter.upload.side_effect = Exception("Connection timeout")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.transfer_feedback(request)
        assert "original_error" in exc_info.value.details

    @pytest.mark.asyncio
    async def test_optimization_error_not_raised_for_storage_error(
        self,
        m3_service,
        mock_storage_adapter: MagicMock,
    ):
        """Given StorageAdapter.upload()에서 StorageError 발생 시
        When transfer_feedback 호출하면
        Then OptimizationError로 변환된다 (StorageError가 직접 전파되지 않음).
        """
        from core.exceptions import StorageError
        from modules.m3.schemas import TransferFeedbackRequest

        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 bucket not found",
            error_code="STORAGE_UPLOAD_FAILED",
        )

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        with pytest.raises(OptimizationError):
            await m3_service.transfer_feedback(request)
