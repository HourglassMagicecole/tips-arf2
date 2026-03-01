"""Story 3.1 인수 테스트 — AC-1: ISynthToTest를 통한 TestSuite 자동 로딩 + 요약 정보 조회.

Scenario 1-1: S3에서 TestSuite 정상 로딩 (GET /suites/{suite_id}).
Scenario 1-2: TestSuite 요약 정보 조회 (GET /suites/{suite_id}/summary).
Scenario 1-3: 존재하지 않는 suite_id 로딩 시도 → SUITE_NOT_FOUND.
Scenario 1-4: S3 JSON 손상 → INVALID_TESTSUITE.
Scenario 1-5: S3 다운로드 실패 → SUITE_LOAD_FAILED.

Mock: StorageAdapter, DB Session (외부만).
Internal: TestSuite, TestCase, M2Service, M2 스키마 — 실제 객체 사용.
"""

import json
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
def sample_test_cases():
    """다양한 type/domain/status를 가진 TestCase 목록."""
    return [
        TestCase(
            input=TestCaseInput(query="교육 질문1", context=["교육 문서1"]),
            expected_output=TestCaseExpectedOutput(response="교육 응답1", retrieval_gt=["doc1"]),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
            metadata=TestCaseMetadata(domain="교육"),
        ),
        TestCase(
            input=TestCaseInput(query="교육 질문2", context=["교육 문서2"]),
            expected_output=TestCaseExpectedOutput(response="교육 응답2", retrieval_gt=["doc2"]),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
            metadata=TestCaseMetadata(domain="교육"),
        ),
        TestCase(
            input=TestCaseInput(query="금융 질문", context=["금융 문서"]),
            expected_output=TestCaseExpectedOutput(response="금융 응답"),
            test_type=TestType.SECURITY,
            validation_status=ValidationStatus.FAILED,
            metadata=TestCaseMetadata(domain="금융"),
        ),
        TestCase(
            input=TestCaseInput(query="기본 질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="기본 응답"),
            test_type=TestType.TRAINING,
            validation_status=ValidationStatus.PENDING,
        ),
    ]


@pytest.fixture
def sample_test_suite(sample_test_cases):
    """테스트용 TestSuite."""
    return TestSuite(name="Test Suite for Loading", test_cases=sample_test_cases)


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (spec=True)."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    s.get = AsyncMock(return_value=None)
    return s


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=True)."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord mock."""
    record = MagicMock()
    record.id = uuid4()
    record.name = "Test Suite for Loading"
    record.artifact_path = f"test-suites/{record.id}.json"
    record.total_cases = 4
    return record


def _m2_svc(db, storage):
    """M2Service 생성 헬퍼."""
    from modules.m2.service import M2Service

    return M2Service(session=db, storage_adapter=storage)


# ==============================================================================
# Scenario 1-1: S3에서 TestSuite 정상 로딩
# ==============================================================================


@pytest.mark.acceptance
class TestScenario11NormalLoading:
    """Scenario 1-1: S3에서 TestSuite JSON을 다운로드하여 파싱 성공."""

    @pytest.mark.asyncio
    async def test_load_test_suite_returns_valid_testsuite(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given DB에 suite 레코드가 존재하고 S3에 유효한 JSON이 있을 때
        When load_test_suite(suite_id) 호출하면
        Then TestSuite 객체가 반환된다.
        """
        suite_id = mock_suite_record.id
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.load_test_suite(suite_id)

        assert isinstance(result, TestSuite)
        assert len(result.test_cases) == 4

    @pytest.mark.asyncio
    async def test_load_test_suite_calls_storage_download(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given DB 레코드의 artifact_path가 'test-suites/{id}.json'일 때
        When load_test_suite 호출하면
        Then storage_adapter.download가 올바른 경로로 호출된다.
        """
        suite_id = mock_suite_record.id
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        await svc.load_test_suite(suite_id)

        mock_storage_adapter.download.assert_called_once()
        call_args = mock_storage_adapter.download.call_args
        assert mock_suite_record.artifact_path in str(call_args)

    @pytest.mark.asyncio
    async def test_load_test_suite_preserves_test_case_data(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P1] Given 4건의 TestCase가 포함된 TestSuite일 때
        When 로딩하면
        Then 각 TestCase의 query, test_type, validation_status가 보존된다.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        result = await svc.load_test_suite(mock_suite_record.id)

        assert result.test_cases[0].input.query == "교육 질문1"
        assert result.test_cases[2].test_type == TestType.SECURITY


# ==============================================================================
# Scenario 1-2: TestSuite 요약 정보 조회
# ==============================================================================


@pytest.mark.acceptance
class TestScenario12SuiteSummary:
    """Scenario 1-2: TestSuite 요약 정보 (type/domain/status 분포)."""

    @pytest.mark.asyncio
    async def test_summary_returns_correct_total(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given 4건의 TestCase가 포함된 TestSuite일 때
        When get_suite_summary 호출하면
        Then total_cases가 4이다.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        from modules.m2.schemas import TestSuiteSummary

        summary = await svc.get_suite_summary(mock_suite_record.id)
        assert isinstance(summary, TestSuiteSummary)
        assert summary.total_cases == 4

    @pytest.mark.asyncio
    async def test_summary_type_distribution(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given testing 2건, security 1건, training 1건
        When get_suite_summary 호출하면
        Then type_distribution이 정확하다.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        summary = await svc.get_suite_summary(mock_suite_record.id)

        assert summary.type_distribution["testing"] == 2
        assert summary.type_distribution["security"] == 1
        assert summary.type_distribution["training"] == 1

    @pytest.mark.asyncio
    async def test_summary_domain_distribution(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given 교육 2건, 금융 1건, metadata 없는 1건
        When get_suite_summary 호출하면
        Then domain_distribution에 unknown이 포함된다.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        summary = await svc.get_suite_summary(mock_suite_record.id)

        assert summary.domain_distribution["교육"] == 2
        assert summary.domain_distribution["금융"] == 1
        assert summary.domain_distribution.get("unknown", 0) >= 1

    @pytest.mark.asyncio
    async def test_summary_status_distribution(
        self, mock_db_session, mock_storage_adapter, sample_test_suite, mock_suite_record
    ):
        """[P0] Given PASSED 2건, FAILED 1건, PENDING 1건
        When get_suite_summary 호출하면
        Then status_distribution이 정확하다.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = _m2_svc(mock_db_session, mock_storage_adapter)
        summary = await svc.get_suite_summary(mock_suite_record.id)

        assert summary.status_distribution["PASSED"] == 2
        assert summary.status_distribution["FAILED"] == 1
        assert summary.status_distribution["PENDING"] == 1


# ==============================================================================
# Scenario 1-3: 존재하지 않는 suite_id
# ==============================================================================


@pytest.mark.acceptance
class TestScenario13SuiteNotFound:
    """Scenario 1-3: DB에 존재하지 않는 suite_id → EvaluationError."""

    @pytest.mark.asyncio
    async def test_load_nonexistent_suite_raises_evaluation_error(self, mock_db_session, mock_storage_adapter):
        """[P0] Given DB에 suite 레코드가 없을 때
        When load_test_suite 호출하면
        Then EvaluationError(SUITE_NOT_FOUND) 발생.
        """
        mock_db_session.get = AsyncMock(return_value=None)
        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(uuid4())

        assert exc_info.value.error_code == "SUITE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_summary_nonexistent_suite_raises_evaluation_error(self, mock_db_session, mock_storage_adapter):
        """[P0] Given DB에 suite 레코드가 없을 때
        When get_suite_summary 호출하면
        Then EvaluationError(SUITE_NOT_FOUND) 발생.
        """
        mock_db_session.get = AsyncMock(return_value=None)
        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.get_suite_summary(uuid4())

        assert exc_info.value.error_code == "SUITE_NOT_FOUND"


# ==============================================================================
# Scenario 1-4: S3 JSON 손상
# ==============================================================================


@pytest.mark.acceptance
class TestScenario14InvalidJson:
    """Scenario 1-4: S3에서 다운로드된 JSON이 유효하지 않음."""

    @pytest.mark.asyncio
    async def test_corrupted_json_raises_evaluation_error(
        self, mock_db_session, mock_storage_adapter, mock_suite_record
    ):
        """[P0] Given S3에 손상된 JSON이 저장되어 있을 때
        When load_test_suite 호출하면
        Then EvaluationError(INVALID_TESTSUITE) 발생.
        """
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = b"not-valid-json{{{{"

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(mock_suite_record.id)

        assert exc_info.value.error_code == "INVALID_TESTSUITE"

    @pytest.mark.asyncio
    async def test_valid_json_but_invalid_schema_raises_error(
        self, mock_db_session, mock_storage_adapter, mock_suite_record
    ):
        """[P1] Given JSON 형식은 유효하지만 TestSuite 스키마에 맞지 않을 때
        When load_test_suite 호출하면
        Then EvaluationError(INVALID_TESTSUITE) 발생.
        """
        invalid_data = json.dumps({"name": "Invalid", "test_cases": "not-a-list"}).encode()
        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.return_value = invalid_data

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(mock_suite_record.id)

        assert exc_info.value.error_code == "INVALID_TESTSUITE"


# ==============================================================================
# Scenario 1-5: S3 다운로드 실패 (스토리 파일 추가 시나리오)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario15StorageFailure:
    """Scenario 1-5: StorageAdapter 다운로드 실패 → SUITE_LOAD_FAILED."""

    @pytest.mark.asyncio
    async def test_storage_error_converted_to_evaluation_error(
        self, mock_db_session, mock_storage_adapter, mock_suite_record
    ):
        """[P0] Given S3 다운로드가 StorageError를 발생시킬 때
        When load_test_suite 호출하면
        Then EvaluationError(SUITE_LOAD_FAILED) 발생.
        """
        from core.exceptions import StorageError

        mock_db_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage_adapter.download.side_effect = StorageError(
            message="S3 다운로드 실패", error_code="STORAGE_DOWNLOAD_ERROR"
        )

        svc = _m2_svc(mock_db_session, mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(mock_suite_record.id)

        assert exc_info.value.error_code == "SUITE_LOAD_FAILED"
