"""Story 3.6 인수 테스트 — M3로 EvaluationResult 전달 API (ITestToOptimize).

AC-1: EvaluationResult 스키마 준수 전달 → S3 저장 + DB artifact_path 갱신.
AC-2: 전달 결과 APIResponse 반환 (evaluation_run_id, total_results, artifact_path).
AC-3: 전달 실패 시 보상 로직 (S3 best-effort 삭제, 경고 로그).
AC-4: 빈 결과 / 유효하지 않은 evaluation_run_id 방어.
DI 배선: transfer_to_m3 메서드 존재 + POST /results 라우터 등록 + ADR-003 준수.

Mock: StorageAdapter, DB Session (외부만).
Internal: EvaluationResult, MetricScores, TransferResultsRequest/Response 등 실제 객체 사용.
"""

import inspect
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import EvaluationError, StorageError
from core.models.evaluation_run import EvaluationRunRecord
from core.schemas.evaluation_result import EvaluationResult, MetricScores

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_metric_scores():
    """샘플 MetricScores (실제 객체)."""
    return MetricScores(
        context_precision=0.85,
        context_recall=0.78,
        context_f1=0.81,
        answer_relevancy=0.90,
        faithfulness=0.88,
    )


@pytest.fixture
def passed_evaluation_result():
    """pass_status=True인 EvaluationResult (실제 객체)."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="RAG 시스템은 검색과 생성을 결합합니다.",
        metrics=MetricScores(context_precision=0.85, context_recall=0.78),
        pass_status=True,
        latency_ms=150.0,
    )


@pytest.fixture
def failed_evaluation_result():
    """pass_status=False인 EvaluationResult (실제 객체)."""
    return EvaluationResult(
        testcase_id=uuid4(),
        actual_output="잘못된 응답입니다.",
        metrics=MetricScores(context_precision=0.30, context_recall=0.20),
        pass_status=False,
        failure_reason="메트릭 임계값 미달",
        latency_ms=200.0,
    )


@pytest.fixture
def mixed_evaluation_results(passed_evaluation_result, failed_evaluation_result):
    """passed/failed 혼합 EvaluationResult 목록 (3 passed, 2 failed)."""
    return [
        passed_evaluation_result,
        failed_evaluation_result,
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="두 번째 정답",
            metrics=MetricScores(context_precision=0.80, context_recall=0.75),
            pass_status=True,
            latency_ms=130.0,
        ),
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="세 번째 정답",
            metrics=MetricScores(context_precision=0.90, context_recall=0.85),
            pass_status=True,
            latency_ms=110.0,
        ),
        EvaluationResult(
            testcase_id=uuid4(),
            actual_output="두 번째 실패",
            metrics=MetricScores(context_precision=0.25, context_recall=0.15),
            pass_status=False,
            failure_reason="심각한 품질 미달",
            latency_ms=250.0,
        ),
    ]


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (spec=AsyncSession)."""
    from sqlalchemy.ext.asyncio import AsyncSession

    s = AsyncMock(spec=AsyncSession)
    s.commit = AsyncMock()
    s.rollback = AsyncMock()
    s.refresh = AsyncMock()
    return s


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=StorageAdapter)."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.upload.return_value = None
    a.delete.return_value = None
    a.default_bucket = "tips-arf2"
    return a


@pytest.fixture
def completed_evaluation_run():
    """status=completed인 EvaluationRunRecord mock."""
    record = MagicMock(spec=EvaluationRunRecord)
    record.id = uuid4()
    record.status = "completed"
    record.artifact_path = None
    return record


@pytest.fixture
def pending_evaluation_run():
    """status=pending인 EvaluationRunRecord mock."""
    record = MagicMock(spec=EvaluationRunRecord)
    record.id = uuid4()
    record.status = "pending"
    record.artifact_path = None
    return record


def _svc(db, storage):
    """M2Service 생성 헬퍼."""
    from modules.m2.service import M2Service

    return M2Service(session=db, storage_adapter=storage)


# ==============================================================================
# AC-1: EvaluationResult 스키마 준수 전달
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SchemaCompliantTransfer:
    """AC-1: EvaluationResult 스키마 준수, S3 저장, DB artifact_path 갱신."""

    @pytest.mark.asyncio
    async def test_all_results_transferred(
        self,
        mock_db_session,
        mock_storage_adapter,
        mixed_evaluation_results,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 5건 EvaluationResult (3 passed, 2 failed)
        When transfer_to_m3 호출하면
        Then 전체 5건이 모두 전달된다 (필터링 없음).
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=mixed_evaluation_results,
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)
        assert result.total_results == 5

    @pytest.mark.asyncio
    async def test_passed_failed_count(
        self,
        mock_db_session,
        mock_storage_adapter,
        mixed_evaluation_results,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 혼합 결과(3 passed, 2 failed)
        When transfer_to_m3 호출하면
        Then total_passed==3, total_failed==2.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=mixed_evaluation_results,
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)
        assert result.total_passed == 3
        assert result.total_failed == 2

    @pytest.mark.asyncio
    async def test_s3_upload_path_format(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 평가 결과 존재
        When transfer_to_m3 호출하면
        Then S3 경로가 evaluations/{evaluation_run_id}/results.json 형식.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)

        # S3 upload 호출 검증
        mock_storage_adapter.upload.assert_called_once()
        args = mock_storage_adapter.upload.call_args[0]
        bucket = args[0]
        key = args[1]
        assert bucket == "tips-arf2"
        expected_path = f"evaluations/{completed_evaluation_run.id}/results.json"
        assert key == expected_path
        assert result.artifact_path == expected_path

    @pytest.mark.asyncio
    async def test_s3_upload_json_content(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 평가 결과 존재
        When transfer_to_m3 호출하면
        Then S3에 JSON 형식 데이터(results + aggregate_metrics)가 업로드된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        await svc.transfer_to_m3(request)

        upload_args = mock_storage_adapter.upload.call_args[0]
        json_data = upload_args[2]
        # bytes인 경우 decode
        if isinstance(json_data, bytes):
            json_data = json_data.decode("utf-8")
        parsed = json.loads(json_data)
        assert "results" in parsed
        assert "aggregate_metrics" in parsed
        assert len(parsed["results"]) == 1

    @pytest.mark.asyncio
    async def test_db_artifact_path_updated(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 전달 성공 시
        When DB 갱신을 확인하면
        Then evaluation_run의 artifact_path가 S3 경로로 갱신된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        await svc.transfer_to_m3(request)

        expected_path = f"evaluations/{completed_evaluation_run.id}/results.json"
        assert completed_evaluation_run.artifact_path == expected_path
        mock_db_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_evaluation_result_schema_preserved(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given EvaluationResult 1건
        When S3에 저장된 JSON을 확인하면
        Then testcase_id, actual_output, metrics, pass_status 등 필드가 보존된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        await svc.transfer_to_m3(request)

        upload_args = mock_storage_adapter.upload.call_args[0]
        json_data = upload_args[2]
        if isinstance(json_data, bytes):
            json_data = json_data.decode("utf-8")
        parsed = json.loads(json_data)
        result_item = parsed["results"][0]
        assert "testcase_id" in result_item
        assert "actual_output" in result_item
        assert "metrics" in result_item
        assert "pass_status" in result_item


# ==============================================================================
# AC-2: 전달 결과 APIResponse 반환
# ==============================================================================


@pytest.mark.acceptance
class TestAC2APIResponse:
    """AC-2: TransferResultsResponse에 evaluation_run_id, total_results, artifact_path 포함."""

    @pytest.mark.asyncio
    async def test_response_contains_required_fields(
        self,
        mock_db_session,
        mock_storage_adapter,
        mixed_evaluation_results,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 혼합 결과 5건
        When transfer_to_m3 호출하면
        Then TransferResultsResponse에 필수 필드 포함.
        """
        from modules.m2.schemas import TransferResultsRequest, TransferResultsResponse

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=mixed_evaluation_results,
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)

        assert isinstance(result, TransferResultsResponse)
        assert result.evaluation_run_id == completed_evaluation_run.id
        assert result.total_results == 5
        assert result.artifact_path is not None
        assert "evaluations/" in result.artifact_path

    @pytest.mark.asyncio
    async def test_response_m3_trigger_info(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 전달 완료 시
        When 응답 확인하면
        Then M3 트리거 정보(evaluation_run_id, artifact_path)가 포함된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)

        # M3 트리거에 필요한 정보
        assert result.evaluation_run_id is not None
        assert result.artifact_path is not None
        assert str(completed_evaluation_run.id) in result.artifact_path

    @pytest.mark.asyncio
    async def test_response_passed_failed_totals(
        self,
        mock_db_session,
        mock_storage_adapter,
        mixed_evaluation_results,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 혼합 결과
        When transfer_to_m3 호출하면
        Then total_passed + total_failed == total_results.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=mixed_evaluation_results,
            aggregate_metrics=sample_metric_scores,
        )
        result = await svc.transfer_to_m3(request)
        assert result.total_passed + result.total_failed == result.total_results


# ==============================================================================
# AC-3: 전달 실패 시 보상 로직 (AI-C3)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3CompensationLogic:
    """AC-3: S3 저장 후 DB 커밋 실패 시 보상 삭제, 에러 전파."""

    @pytest.mark.asyncio
    async def test_s3_failure_raises_evaluation_error(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given S3 업로드 실패 시
        When transfer_to_m3 호출하면
        Then EvaluationError(TRANSFER_FAILED)가 발생한다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 연결 실패",
            error_code="STORAGE_ERROR",
        )
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        assert exc_info.value.error_code == "TRANSFER_FAILED"

    @pytest.mark.asyncio
    async def test_db_commit_failure_triggers_s3_compensation_delete(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given S3 업로드 성공 후 DB 커밋 실패 시
        When 에러가 발생하면
        Then S3 보상 삭제가 호출된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        mock_db_session.commit.side_effect = Exception("DB 커밋 실패")
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError):
            await svc.transfer_to_m3(request)

        # S3 보상 삭제 호출 확인
        mock_storage_adapter.delete.assert_called_once()
        delete_args = mock_storage_adapter.delete.call_args[0]
        assert delete_args[0] == "tips-arf2"  # bucket
        assert "evaluations/" in delete_args[1]  # key

    @pytest.mark.asyncio
    async def test_db_commit_failure_rollback_called(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given DB 커밋 실패 시
        When 에러가 발생하면
        Then DB 롤백이 호출된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        mock_db_session.commit.side_effect = Exception("DB 커밋 실패")
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError):
            await svc.transfer_to_m3(request)

        mock_db_session.rollback.assert_called()

    @pytest.mark.asyncio
    async def test_compensation_delete_failure_logs_warning_and_propagates(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given S3 보상 삭제도 실패 시
        When 에러가 발생하면
        Then 경고 로그 + 원래 EvaluationError가 전파된다.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        mock_db_session.commit.side_effect = Exception("DB 커밋 실패")
        mock_storage_adapter.delete.side_effect = Exception("S3 삭제도 실패")
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        # 원래 에러가 전파됨
        assert exc_info.value.error_code == "TRANSFER_FAILED"

    @pytest.mark.asyncio
    async def test_error_is_arfbaseerror_subclass(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        completed_evaluation_run,
    ):
        """[P0] Given 전달 실패 시
        When EvaluationError 발생하면
        Then ARFBaseError 계층을 따른다.
        """
        from core.exceptions import ARFBaseError
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=completed_evaluation_run)
        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 실패",
            error_code="STORAGE_ERROR",
        )
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=completed_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(ARFBaseError):
            await svc.transfer_to_m3(request)


# ==============================================================================
# AC-4: 빈 결과 / 유효하지 않은 evaluation_run_id 방어
# ==============================================================================


@pytest.mark.acceptance
class TestAC4InputValidation:
    """AC-4: 빈 results → 422, 미존재 evaluation_run_id → EvaluationError."""

    @pytest.mark.asyncio
    async def test_empty_results_raises_validation_error(self):
        """[P0] Given 빈 results 리스트
        When TransferResultsRequest 생성하면
        Then ValueError 발생 (Pydantic validator).
        """
        from modules.m2.schemas import TransferResultsRequest

        with pytest.raises(ValueError):
            TransferResultsRequest(
                evaluation_run_id=uuid4(),
                results=[],
                aggregate_metrics=MetricScores(),
            )

    @pytest.mark.asyncio
    async def test_nonexistent_evaluation_run_id(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
    ):
        """[P0] Given 존재하지 않는 evaluation_run_id
        When transfer_to_m3 호출하면
        Then EvaluationError(EVALUATION_RUN_NOT_FOUND) 발생.
        """
        from modules.m2.schemas import TransferResultsRequest

        # evaluation_run_id 조회 시 None 반환 → 미존재
        mock_db_session.get = AsyncMock(return_value=None)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=uuid4(),
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_RUN_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_incomplete_evaluation_run_rejected(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
        pending_evaluation_run,
    ):
        """[P0] Given evaluation_run status가 "pending" (completed 아님)
        When transfer_to_m3 호출하면
        Then EvaluationError(EVALUATION_NOT_COMPLETED) 발생.
        """
        from modules.m2.schemas import TransferResultsRequest

        mock_db_session.get = AsyncMock(return_value=pending_evaluation_run)
        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=pending_evaluation_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_NOT_COMPLETED"

    @pytest.mark.asyncio
    async def test_running_evaluation_run_rejected(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
    ):
        """[P0] Given evaluation_run status가 "running"
        When transfer_to_m3 호출하면
        Then EvaluationError(EVALUATION_NOT_COMPLETED) 발생.
        """
        from modules.m2.schemas import TransferResultsRequest

        running_run = MagicMock(spec=EvaluationRunRecord)
        running_run.id = uuid4()
        running_run.status = "running"
        running_run.artifact_path = None
        mock_db_session.get = AsyncMock(return_value=running_run)

        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=running_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_NOT_COMPLETED"

    @pytest.mark.asyncio
    async def test_failed_evaluation_run_rejected(
        self,
        mock_db_session,
        mock_storage_adapter,
        passed_evaluation_result,
        sample_metric_scores,
    ):
        """[P0] Given evaluation_run status가 "failed"
        When transfer_to_m3 호출하면
        Then EvaluationError(EVALUATION_NOT_COMPLETED) 발생.
        """
        from modules.m2.schemas import TransferResultsRequest

        failed_run = MagicMock(spec=EvaluationRunRecord)
        failed_run.id = uuid4()
        failed_run.status = "failed"
        failed_run.artifact_path = None
        mock_db_session.get = AsyncMock(return_value=failed_run)

        svc = _svc(mock_db_session, mock_storage_adapter)
        request = TransferResultsRequest(
            evaluation_run_id=failed_run.id,
            results=[passed_evaluation_result],
            aggregate_metrics=sample_metric_scores,
        )
        with pytest.raises(EvaluationError) as exc_info:
            await svc.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_NOT_COMPLETED"


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDITransferResultsWiring:
    """DI: transfer_to_m3 메서드 존재, async 여부, 라우터 등록, ADR-003 준수."""

    def test_transfer_to_m3_method_exists(self):
        """[P0] M2Service에 transfer_to_m3 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "transfer_to_m3")

    def test_transfer_to_m3_is_async(self):
        """[P0] transfer_to_m3는 async 함수이다."""
        from modules.m2.service import M2Service

        assert inspect.iscoroutinefunction(M2Service.transfer_to_m3)

    def test_transfer_to_m3_signature_has_request(self):
        """[P0] transfer_to_m3 시그니처에 request 파라미터가 있다."""
        from modules.m2.service import M2Service

        sig = inspect.signature(M2Service.transfer_to_m3)
        params = list(sig.parameters.keys())
        assert "request" in params

    def test_m2_service_constructor_accepts_2_deps(self):
        """[P0] M2Service 생성자에 2개 의존성(session, storage_adapter)."""
        from modules.m2.service import M2Service

        sig = inspect.signature(M2Service.__init__)
        params = [p for p in sig.parameters if p != "self"]
        assert len(params) == 2

    def test_transfer_results_schemas_importable(self):
        """[P0] TransferResultsRequest/Response가 import 가능하다."""
        from modules.m2.schemas import TransferResultsRequest, TransferResultsResponse

        assert inspect.isclass(TransferResultsRequest)
        assert inspect.isclass(TransferResultsResponse)

    def test_transfer_router_file_exists(self):
        """[P0] app/api/v1/transfer.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py").exists()

    def test_transfer_results_endpoint_defined(self):
        """[P0] transfer.py에 POST /results 엔드포인트가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert "results" in content
        assert "post" in content.lower()

    def test_transfer_router_registered_in_v1(self):
        """[P0] transfer_router가 v1_router에 include되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        active_lines = [
            line for line in content.splitlines() if "transfer" in line.lower() and not line.strip().startswith("#")
        ]
        assert len(active_lines) > 0, "app/api/router.py must include transfer_router"

    def test_no_m3_import_in_m2_service(self):
        """[P0] modules/m2/service.py에서 modules/m3/를 import하지 않는다 (ADR-003)."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "service.py"
        content = source_file.read_text()
        assert (
            "modules.m3" not in content and "from modules.m3" not in content
        ), "modules/m2/service.py must NOT import modules/m3 (ADR-003)"

    def test_no_m3_import_in_m2_schemas(self):
        """[P0] modules/m2/schemas.py에서 modules/m3/를 import하지 않는다 (ADR-003)."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "schemas.py"
        content = source_file.read_text()
        assert (
            "modules.m3" not in content and "from modules.m3" not in content
        ), "modules/m2/schemas.py must NOT import modules/m3 (ADR-003)"

    def test_di_functions_importable(self):
        """[P0] Transfer API에 필요한 DI 함수들이 import 가능하다."""
        from app.dependencies import get_db_session, get_storage_adapter

        assert callable(get_db_session)
        assert callable(get_storage_adapter)
