"""M3Service.transfer_feedback() 단위 테스트.

Task 2.1: 서비스 메서드 RED 테스트.
- 정상 경로: S3에 JSON 저장 → TransferFeedbackResponse 반환
- S3 경로: feedback/{optimization_run_id}.json
- 빈 리스트 경로: 정상 저장
- 에러 경로: StorageAdapter 에러 → OptimizationError 변환

Mock: StorageAdapter, AutoRAGAdapter (autospec=True)
Internal: M3Service, M3Analyzer (실제 객체)

NOTE: transfer_feedback()는 Story 5.2에서 async로 변경됨
(Celery task 트리거를 위한 async 전환).
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, create_autospec
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import OptimizationError, StorageError
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage() -> MagicMock:
    """StorageAdapter mock (autospec=True)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload.return_value = "feedback/test.json"
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def mock_autorag() -> MagicMock:
    """AutoRAGAdapter mock (autospec=True)."""
    return create_autospec(AutoRAGAdapter, instance=True)


@pytest.fixture
def analyzer() -> M3Analyzer:
    """실제 M3Analyzer."""
    return M3Analyzer(threshold=0.7)


@pytest.fixture
def service(
    mock_autorag: MagicMock,
    mock_storage: MagicMock,
    analyzer: M3Analyzer,
) -> M3Service:
    """M3Service 인스턴스 (외부 어댑터만 Mock)."""
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


@pytest.fixture
def sample_request() -> TransferFeedbackRequest:
    """샘플 TransferFeedbackRequest."""
    return TransferFeedbackRequest(
        optimization_run_id=uuid4(),
        weak_points=[
            WeakPoint(
                area="retrieval",
                metric_name="context_precision",
                current_score=0.45,
                target_score=0.7,
                description="Below threshold",
            ),
        ],
        suggested_testcases=[
            SuggestedTestCase(
                test_type="retrieval_optimization",
                focus_area="retrieval",
                description="Improve precision",
                priority="medium",
            ),
        ],
    )


# ==============================================================================
# 정상 경로
# ==============================================================================


class TestTransferFeedbackNormalPath:
    """transfer_feedback 정상 경로 테스트."""

    @pytest.mark.asyncio
    async def test_returns_transfer_feedback_response(
        self,
        service: M3Service,
        sample_request: TransferFeedbackRequest,
    ):
        """TransferFeedbackResponse를 반환한다."""
        result = await service.transfer_feedback(sample_request)
        assert isinstance(result, TransferFeedbackResponse)

    @pytest.mark.asyncio
    async def test_response_has_correct_counts(
        self,
        service: M3Service,
        sample_request: TransferFeedbackRequest,
    ):
        """응답의 total_weak_points, total_suggestions가 정확하다."""
        result = await service.transfer_feedback(sample_request)
        assert result.total_weak_points == 1
        assert result.total_suggestions == 1

    @pytest.mark.asyncio
    async def test_response_has_feedback_id(
        self,
        service: M3Service,
        sample_request: TransferFeedbackRequest,
    ):
        """응답에 feedback_id (UUID)가 포함된다."""
        result = await service.transfer_feedback(sample_request)
        assert result.feedback_id is not None

    @pytest.mark.asyncio
    async def test_s3_path_format(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """S3 업로드 경로가 feedback/{optimization_run_id}.json 형식이다."""
        result = await service.transfer_feedback(sample_request)
        expected_key = f"feedback/{sample_request.optimization_run_id}.json"

        mock_storage.upload.assert_called_once()
        call_args = mock_storage.upload.call_args[0]
        assert call_args[0] == "tips-arf2"  # bucket
        assert call_args[1] == expected_key  # key
        assert result.artifact_path == expected_key

    @pytest.mark.asyncio
    async def test_upload_data_contains_required_fields(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """S3에 업로드되는 JSON에 필수 필드가 포함된다."""
        await service.transfer_feedback(sample_request)

        call_args = mock_storage.upload.call_args[0]
        json_data = call_args[2]  # data argument
        if isinstance(json_data, bytes):
            json_data = json_data.decode("utf-8")
        parsed = json.loads(json_data) if isinstance(json_data, str) else json_data

        assert "optimization_run_id" in parsed
        assert "weak_points" in parsed
        assert "suggested_testcases" in parsed
        assert parsed["optimization_run_id"] == str(sample_request.optimization_run_id)

    @pytest.mark.asyncio
    async def test_upload_called_once(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """storage_adapter.upload()가 정확히 1회 호출된다."""
        await service.transfer_feedback(sample_request)
        mock_storage.upload.assert_called_once()


# ==============================================================================
# 빈 리스트 경로
# ==============================================================================


class TestTransferFeedbackEmptyListPath:
    """weak_points=[], suggested_testcases=[] 경우."""

    @pytest.mark.asyncio
    async def test_empty_lists_returns_response(
        self,
        service: M3Service,
    ):
        """빈 리스트 요청도 정상 TransferFeedbackResponse 반환."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        result = await service.transfer_feedback(request)
        assert isinstance(result, TransferFeedbackResponse)
        assert result.total_weak_points == 0
        assert result.total_suggestions == 0

    @pytest.mark.asyncio
    async def test_empty_lists_still_uploads(
        self,
        service: M3Service,
        mock_storage: MagicMock,
    ):
        """빈 리스트여도 S3에 업로드된다."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )
        await service.transfer_feedback(request)
        mock_storage.upload.assert_called_once()


# ==============================================================================
# 에러 경로
# ==============================================================================


class TestTransferFeedbackErrorPath:
    """S3 에러 → OptimizationError 변환."""

    @pytest.mark.asyncio
    async def test_generic_exception_becomes_optimization_error(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """일반 Exception → OptimizationError 변환."""
        mock_storage.upload.side_effect = Exception("S3 connection failed")
        with pytest.raises(OptimizationError) as exc_info:
            await service.transfer_feedback(sample_request)
        assert exc_info.value.error_code == "M3_TRANSFER_FEEDBACK_FAILED"

    @pytest.mark.asyncio
    async def test_storage_error_becomes_optimization_error(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """StorageError → OptimizationError 변환."""
        mock_storage.upload.side_effect = StorageError(
            message="Bucket not found",
            error_code="STORAGE_UPLOAD_FAILED",
        )
        with pytest.raises(OptimizationError):
            await service.transfer_feedback(sample_request)

    @pytest.mark.asyncio
    async def test_error_preserves_details(
        self,
        service: M3Service,
        mock_storage: MagicMock,
        sample_request: TransferFeedbackRequest,
    ):
        """OptimizationError에 original_error 정보가 포함된다."""
        mock_storage.upload.side_effect = Exception("Connection timeout")
        with pytest.raises(OptimizationError) as exc_info:
            await service.transfer_feedback(sample_request)
        assert "original_error" in exc_info.value.details
