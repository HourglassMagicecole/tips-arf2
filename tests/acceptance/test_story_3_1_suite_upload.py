"""Story 3.1 인수 테스트 — AC-2: 수동 TestSuite JSON 업로드 + 스키마 유효성 검증.

Scenario 2-1: 유효한 TestSuite 업로드 성공.
Scenario 2-2: 빈 test_cases → 422.
Scenario 2-3: 필수 필드 누락 → 422.
Scenario 2-4: DB 저장 실패 시 S3 보상 삭제 (best-effort cleanup).

Mock: StorageAdapter, DB Session (외부만).
Internal: M2Service, Pydantic 스키마 — 실제 객체 사용.
"""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import EvaluationError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestSuite,
    TestType,
    ValidationStatus,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_test_suite():
    """유효한 TestSuite 객체."""
    return TestSuite(
        name="Manual Upload Suite",
        test_cases=[
            TestCase(
                input=TestCaseInput(query="테스트 질문1", context=["문서1"]),
                expected_output=TestCaseExpectedOutput(response="기대 응답1", retrieval_gt=["doc1"]),
                test_type=TestType.TESTING,
                validation_status=ValidationStatus.PASSED,
                metadata=TestCaseMetadata(domain="교육"),
            ),
            TestCase(
                input=TestCaseInput(query="테스트 질문2", context=["문서2"]),
                expected_output=TestCaseExpectedOutput(response="기대 응답2"),
                test_type=TestType.SECURITY,
                validation_status=ValidationStatus.PENDING,
            ),
        ],
    )


@pytest.fixture
def mock_db_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    # experiment_id 검증: 기본적으로 Experiment가 존재하는 것으로 설정
    s.get = AsyncMock(return_value=MagicMock())
    return s


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=True)."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.upload.return_value = None
    a.delete.return_value = None
    a.default_bucket = "tips-arf2"
    return a


def _m2_svc(db, storage):
    """M2Service 생성 헬퍼."""
    from modules.m2.service import M2Service

    return M2Service(session=db, storage_adapter=storage)


# ==============================================================================
# Scenario 2-1: 유효한 TestSuite 업로드 성공
# ==============================================================================


@pytest.mark.acceptance
class TestScenario21ValidUpload:
    """Scenario 2-1: 유효한 TestSuite 업로드 → S3 저장 + DB 기록."""

    @pytest.mark.asyncio
    async def test_upload_returns_response_with_suite_id(self, mock_db_session, mock_storage_adapter, valid_test_suite):
        """[P0] Given 유효한 TestSuiteUploadRequest일 때
        When upload_test_suite 호출하면
        Then suite_id, artifact_path, total_cases가 포함된 응답이 반환된다.
        """
        from modules.m2.schemas import TestSuiteUploadRequest, TestSuiteUploadResponse

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.upload_test_suite(request)

        assert isinstance(result, TestSuiteUploadResponse)
        assert result.suite_id is not None
        assert "test-suites/" in result.artifact_path
        assert result.total_cases == 2

    @pytest.mark.asyncio
    async def test_upload_calls_storage_upload(self, mock_db_session, mock_storage_adapter, valid_test_suite):
        """[P0] Given 유효한 요청일 때
        When upload_test_suite 호출하면
        Then storage_adapter.upload이 호출된다.
        """
        from modules.m2.schemas import TestSuiteUploadRequest

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        await svc.upload_test_suite(request)

        mock_storage_adapter.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_upload_saves_db_record(self, mock_db_session, mock_storage_adapter, valid_test_suite):
        """[P0] Given 유효한 요청일 때
        When upload_test_suite 호출하면
        Then session.add + session.commit이 호출된다.
        """
        from modules.m2.schemas import TestSuiteUploadRequest

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        await svc.upload_test_suite(request)

        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_experiment_not_found(self, mock_db_session, mock_storage_adapter, valid_test_suite):
        """[P0] Given experiment_id가 존재하지 않을 때
        When upload_test_suite 호출하면
        Then EvaluationError(EXPERIMENT_NOT_FOUND) 발생.
        """
        from modules.m2.schemas import TestSuiteUploadRequest

        mock_db_session.get = AsyncMock(return_value=None)

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)

        assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"


# ==============================================================================
# Scenario 2-2: 빈 test_cases (Pydantic 유효성 검증)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario22EmptyTestCases:
    """Scenario 2-2: test_cases가 빈 배열 → 스키마 유효성 검증 실패."""

    def test_empty_test_cases_rejected_by_schema(self):
        """[P0] Given test_cases가 빈 배열인 TestSuite일 때
        When TestSuite 생성하면
        Then Pydantic ValidationError 발생 (test_cases_must_not_be_empty).
        """
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            TestSuite(name="Empty Suite", test_cases=[])


# ==============================================================================
# Scenario 2-3: 필수 필드 누락 (Pydantic 유효성 검증)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario23MissingFields:
    """Scenario 2-3: 필수 필드 누락 → Pydantic ValidationError."""

    def test_missing_query_field_rejected(self):
        """[P0] Given input.query가 누락된 TestCase일 때
        When TestCase 생성하면
        Then Pydantic ValidationError 발생.
        """
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            TestCase(
                input=TestCaseInput(context=["문서"]),  # query 누락
                expected_output=TestCaseExpectedOutput(response="응답"),
                test_type=TestType.TESTING,
            )

    def test_upload_request_requires_suite_name(self):
        """[P0] Given suite_name이 빈 문자열일 때
        When TestSuiteUploadRequest 생성하면
        Then Pydantic ValidationError 발생.
        """
        from pydantic import ValidationError

        from modules.m2.schemas import TestSuiteUploadRequest

        valid_suite = TestSuite(
            name="test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )

        with pytest.raises(ValidationError):
            TestSuiteUploadRequest(
                experiment_id=uuid4(),
                suite_name="",  # min_length=1 위반
                test_suite=valid_suite,
            )


# ==============================================================================
# Scenario 2-4: DB 저장 실패 시 S3 보상 삭제 (best-effort cleanup)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario24BestEffortCleanup:
    """Scenario 2-4: DB commit 실패 → S3 보상 삭제 (AI-C3 회고 반영)."""

    @pytest.mark.asyncio
    async def test_db_failure_triggers_s3_cleanup(self, mock_db_session, mock_storage_adapter, valid_test_suite):
        """[P0] Given S3 업로드 성공 후 DB commit이 실패할 때
        When upload_test_suite 호출하면
        Then S3에 업로드된 파일이 best-effort로 삭제된다.
        """
        from modules.m2.schemas import TestSuiteUploadRequest

        mock_db_session.commit = AsyncMock(side_effect=Exception("DB commit failed"))

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)

        assert exc_info.value.error_code == "UPLOAD_FAILED"
        # best-effort cleanup: S3 삭제가 시도되어야 함
        mock_storage_adapter.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_s3_cleanup_failure_does_not_hide_original_error(
        self, mock_db_session, mock_storage_adapter, valid_test_suite
    ):
        """[P1] Given DB commit 실패 + S3 삭제도 실패할 때
        When upload_test_suite 호출하면
        Then 원래 에러(UPLOAD_FAILED)가 반환되고, S3 삭제 실패는 무시된다.
        """
        from modules.m2.schemas import TestSuiteUploadRequest

        mock_db_session.commit = AsyncMock(side_effect=Exception("DB commit failed"))
        mock_storage_adapter.delete.side_effect = Exception("S3 delete also failed")

        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Manual Upload",
            test_suite=valid_test_suite,
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)

        # 원래 에러가 유지됨 (S3 삭제 실패가 숨기지 않음)
        assert exc_info.value.error_code == "UPLOAD_FAILED"
