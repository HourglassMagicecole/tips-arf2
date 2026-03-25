"""Story 2.6 인수 테스트 — M2로 TestSuite 전달 API (ISynthToTest).

AC-1: 검증 통과(PASSED) TestCase만 필터링 → S3 저장 + DB 메타데이터 기록.
AC-2: 전달 결과 APIResponse 반환 (성공/실패, 전달 건수, 필터링 상세).
DI 배선: transfer_to_m2 메서드 존재 + transfer 라우터 등록 + DI 함수 정상 동작.

Mock: StorageAdapter, DB Session, AutoRAGAdapter, LLMCostTracker (외부만).
Internal: TestCase, TestSuite, TransferTestCasesRequest/Response 등 실제 객체 사용.
"""

import inspect
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from core.exceptions import DataGenerationError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    ValidationStatus,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def passed_test_case():
    """PASSED 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="RAG 시스템의 정확도를 어떻게 측정하나요?",
            context=["RAG 시스템은 검색과 생성을 결합한 아키텍처입니다."],
        ),
        expected_output=TestCaseExpectedOutput(
            response="RAG 시스템의 정확도는 여러 메트릭으로 측정합니다.",
            retrieval_gt=["doc_1"],
        ),
        validation_status=ValidationStatus.PASSED,
    )


@pytest.fixture
def failed_test_case():
    """FAILED 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="실패한 테스트케이스입니다.",
            context=["컨텍스트"],
        ),
        expected_output=TestCaseExpectedOutput(
            response="응답",
        ),
        validation_status=ValidationStatus.FAILED,
    )


@pytest.fixture
def pending_test_case():
    """PENDING 상태 TestCase."""
    return TestCase(
        input=TestCaseInput(
            query="검증 대기 중인 테스트케이스입니다.",
            context=["컨텍스트"],
        ),
        expected_output=TestCaseExpectedOutput(
            response="응답",
        ),
        validation_status=ValidationStatus.PENDING,
    )


@pytest.fixture
def mixed_test_cases(passed_test_case, failed_test_case, pending_test_case):
    """PASSED 3건 / FAILED 1건 / PENDING 1건 혼합 TestCase 목록 (총 5건)."""
    return [
        passed_test_case,
        failed_test_case,
        TestCase(
            input=TestCaseInput(query="두 번째 PASSED", context=["ctx"]),
            expected_output=TestCaseExpectedOutput(response="응답2", retrieval_gt=["d2"]),
            validation_status=ValidationStatus.PASSED,
        ),
        pending_test_case,
        TestCase(
            input=TestCaseInput(query="세 번째 PASSED", context=["ctx"]),
            expected_output=TestCaseExpectedOutput(response="응답3", retrieval_gt=["d3"]),
            validation_status=ValidationStatus.PASSED,
        ),
    ]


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
def mock_autorag_adapter():
    """AutoRAGAdapter mock (M1Service 생성자 필수)."""
    from core.adapters.autorag_adapter import AutoRAGAdapter

    return MagicMock(spec=AutoRAGAdapter)


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (M1Service 생성자 필수)."""
    from core.middleware.cost_tracker import LLMCostTracker

    return AsyncMock(spec=LLMCostTracker)


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.upload.return_value = None
    a.default_bucket = "tips-arf2"
    return a


def _svc(db, autorag, tracker, storage):
    """M1Service 생성 헬퍼."""
    from modules.m1.service import M1Service

    return M1Service(db, autorag, tracker, storage)


# ==============================================================================
# AC-1: 검증 통과 TestCase만 필터링하여 전달
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PassedFiltering:
    """AC-1: PASSED TestCase 필터링, S3 저장, DB 메타데이터 기록."""

    @pytest.mark.asyncio
    async def test_only_passed_cases_included(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        mixed_test_cases,
    ):
        """[P0] Given 혼합 TestCase 5건(PASSED 3, FAILED 1, PENDING 1)
        When transfer_to_m2 호출하면
        Then PASSED 3건만 포함되어야 한다.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트 전달",
            test_cases=mixed_test_cases,
            gold_labels=[ValidationStatus.PASSED] * 5,
        )
        result = await svc.transfer_to_m2(request)
        assert result.total_passed == 3
        assert result.total_excluded == 2
        assert result.total_received == 5

    @pytest.mark.asyncio
    async def test_failed_cases_excluded(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        failed_test_case,
        passed_test_case,
    ):
        """[P0] Given PASSED 1건 + FAILED 1건
        When transfer_to_m2 호출하면
        Then FAILED는 제외되고 PASSED만 포함.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="필터링 검증",
            test_cases=[passed_test_case, failed_test_case],
            gold_labels=[ValidationStatus.PASSED, ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)
        assert result.total_passed == 1
        assert result.total_excluded == 1

    @pytest.mark.asyncio
    async def test_pending_cases_excluded(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
        pending_test_case,
    ):
        """[P0] Given PASSED 1건 + PENDING 1건
        When transfer_to_m2 호출하면
        Then PENDING은 제외되고 PASSED만 포함.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="PENDING 제외 검증",
            test_cases=[passed_test_case, pending_test_case],
            gold_labels=[ValidationStatus.PASSED, ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)
        assert result.total_passed == 1
        assert result.total_excluded == 1

    @pytest.mark.asyncio
    async def test_all_passed(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given 전부 PASSED 2건
        When transfer_to_m2 호출하면
        Then total_excluded == 0.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        cases = [passed_test_case, passed_test_case]
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="전부 PASSED",
            test_cases=cases,
            gold_labels=[ValidationStatus.PASSED, ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)
        assert result.total_passed == 2
        assert result.total_excluded == 0

    @pytest.mark.asyncio
    async def test_zero_passed_raises_error(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        failed_test_case,
        pending_test_case,
    ):
        """[P0] Given 전부 FAILED/PENDING (PASSED 0건)
        When transfer_to_m2 호출하면
        Then DataGenerationError(NO_PASSED_TESTCASES) 발생.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="전부 실패",
            test_cases=[failed_test_case, pending_test_case],
            gold_labels=[ValidationStatus.PASSED, ValidationStatus.PASSED],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await svc.transfer_to_m2(request)
        assert exc_info.value.error_code == "NO_PASSED_TESTCASES"

    @pytest.mark.asyncio
    async def test_s3_upload_path_format(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given PASSED TestCase 존재
        When transfer_to_m2 호출하면
        Then S3 경로 test-suites/{suite_id}.json 형식으로 업로드.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="S3 저장 검증",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)

        # S3 upload 호출 검증
        mock_storage_adapter.upload.assert_called_once()
        args = mock_storage_adapter.upload.call_args[0]
        bucket = args[0]
        key = args[1]
        assert bucket == "tips-arf2"
        assert key.startswith("test-suites/")
        assert key.endswith(".json")
        # artifact_path와 일치
        assert result.artifact_path == key

    @pytest.mark.asyncio
    async def test_s3_upload_json_content(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given PASSED TestCase 존재
        When transfer_to_m2 호출하면
        Then S3에 JSON 형식 데이터가 업로드된다.
        """
        import json

        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="JSON 검증",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        await svc.transfer_to_m2(request)

        # 업로드된 데이터가 JSON 파싱 가능한지 확인
        upload_args = mock_storage_adapter.upload.call_args[0]
        json_data = upload_args[2]
        parsed = json.loads(json_data)
        assert "test_cases" in parsed
        assert len(parsed["test_cases"]) == 1

    @pytest.mark.asyncio
    async def test_db_metadata_record(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        mixed_test_cases,
    ):
        """[P0] Given 혼합 TestCase 5건
        When transfer_to_m2 호출하면
        Then DB에 TestSuiteRecord 메타데이터가 저장된다
        And total_cases는 PASSED 건수(3)와 일치.
        """
        from core.models.test_suite import TestSuiteRecord
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="DB 기록 검증",
            test_cases=mixed_test_cases,
            gold_labels=[ValidationStatus.PASSED] * 5,
        )
        await svc.transfer_to_m2(request)

        # session.add + commit 호출 검증
        mock_db_session.add.assert_called_once()
        mock_db_session.commit.assert_called()

        # add()에 전달된 레코드 검증
        added_record = mock_db_session.add.call_args[0][0]
        assert isinstance(added_record, TestSuiteRecord)
        assert added_record.total_cases == 3
        assert added_record.name == "DB 기록 검증"
        assert "test-suites/" in added_record.artifact_path
        assert added_record.experiment_id == request.experiment_id

    @pytest.mark.asyncio
    async def test_suite_id_consistency(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given PASSED TestCase 존재
        When transfer_to_m2 호출하면
        Then suite_id가 응답/S3 경로/DB 레코드 모두에서 일치.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="ID 일관성 검증",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)

        # 응답의 suite_id
        suite_id = result.suite_id
        # S3 경로에 포함된 ID
        assert str(suite_id) in result.artifact_path
        # DB 레코드의 ID
        added_record = mock_db_session.add.call_args[0][0]
        assert added_record.id == suite_id

    @pytest.mark.asyncio
    async def test_storage_error_wrapped(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given S3 업로드 실패 시
        When transfer_to_m2 호출하면
        Then DataGenerationError로 래핑.
        """
        from core.exceptions import StorageError
        from modules.m1.schemas import TransferTestCasesRequest

        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 연결 실패",
            error_code="STORAGE_ERROR",
        )
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="S3 에러 검증",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        with pytest.raises(DataGenerationError):
            await svc.transfer_to_m2(request)

    @pytest.mark.asyncio
    async def test_total_received_equals_sum(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        mixed_test_cases,
    ):
        """[P0] Given 혼합 TestCase
        When transfer_to_m2 호출하면
        Then total_received == total_passed + total_excluded.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="합계 검증",
            test_cases=mixed_test_cases,
            gold_labels=[ValidationStatus.PASSED] * 5,
        )
        result = await svc.transfer_to_m2(request)
        assert result.total_received == result.total_passed + result.total_excluded


# ==============================================================================
# AC-2: 전달 결과 APIResponse 반환
# ==============================================================================


@pytest.mark.acceptance
class TestAC2APIResponse:
    """AC-2: 전달 결과 APIResponse 형식 검증 (API 레벨)."""

    @pytest.mark.asyncio
    async def test_success_response_format(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        mixed_test_cases,
    ):
        """[P0] Given 혼합 TestCase
        When transfer_to_m2 Service 호출하면
        Then TransferTestCasesResponse에 suite_id, artifact_path, 건수 상세 포함.
        """
        from modules.m1.schemas import TransferTestCasesRequest, TransferTestCasesResponse

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="응답 형식 검증",
            test_cases=mixed_test_cases,
            gold_labels=[ValidationStatus.PASSED] * 5,
        )
        result = await svc.transfer_to_m2(request)

        assert isinstance(result, TransferTestCasesResponse)
        assert result.suite_id is not None
        assert result.artifact_path.startswith("test-suites/")
        assert result.total_received == 5
        assert result.total_passed == 3
        assert result.total_excluded == 2

    @pytest.mark.asyncio
    async def test_response_schema_fields(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given PASSED TestCase
        When transfer_to_m2 호출하면
        Then TransferTestCasesResponse에 필수 필드가 존재.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="필드 존재 검증",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        result = await svc.transfer_to_m2(request)

        # TransferTestCasesResponse 필수 필드 존재 확인
        assert hasattr(result, "suite_id")
        assert hasattr(result, "artifact_path")
        assert hasattr(result, "total_received")
        assert hasattr(result, "total_passed")
        assert hasattr(result, "total_excluded")

    @pytest.mark.asyncio
    async def test_transfer_request_empty_test_cases_error(self):
        """[P0] Given 빈 test_cases 리스트
        When TransferTestCasesRequest 생성하면
        Then ValueError 발생.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        with pytest.raises(ValueError):
            TransferTestCasesRequest(
                experiment_id=uuid4(),
                suite_name="빈 리스트",
                test_cases=[],
                gold_labels=[],
            )

    @pytest.mark.asyncio
    async def test_experiment_not_found_error(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        passed_test_case,
    ):
        """[P0] Given experiment_id가 존재하지 않을 때
        When transfer_to_m2 호출하면
        Then DataGenerationError(EXPERIMENT_NOT_FOUND) 발생.
        """
        from modules.m1.schemas import TransferTestCasesRequest

        # experiment_id 조회 시 None 반환 → 미존재
        mock_db_session.get = AsyncMock(return_value=None)
        svc = _svc(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="미존재 실험",
            test_cases=[passed_test_case],
            gold_labels=[ValidationStatus.PASSED],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await svc.transfer_to_m2(request)
        assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDITransferWiring:
    """DI: transfer_to_m2 메서드, transfer 라우터, DI 함수 정상 동작 검증."""

    def test_transfer_to_m2_method_exists(self):
        """[P0] M1Service에 transfer_to_m2 메서드가 존재한다."""
        from modules.m1.service import M1Service

        assert hasattr(M1Service, "transfer_to_m2")

    def test_transfer_to_m2_is_async(self):
        """[P0] transfer_to_m2는 async 함수이다."""
        from modules.m1.service import M1Service

        assert inspect.iscoroutinefunction(M1Service.transfer_to_m2)

    def test_transfer_to_m2_signature(self):
        """[P0] transfer_to_m2 시그니처에 request 파라미터가 있다."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.transfer_to_m2)
        params = list(sig.parameters.keys())
        assert "request" in params

    def test_transfer_router_file_exists(self):
        """[P0] app/api/v1/transfer.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py").exists()

    def test_transfer_router_has_router(self):
        """[P0] transfer.py에서 APIRouter가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert "APIRouter" in content or "router" in content

    def test_transfer_router_registered_in_v1(self):
        """[P0] transfer_router가 v1_router에 include되어 있다 (주석이 아닌 실제 코드)."""
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        # 주석이 아닌 줄에서 transfer_router include 확인
        active_lines = [
            line for line in content.splitlines() if "transfer" in line.lower() and not line.strip().startswith("#")
        ]
        assert len(active_lines) > 0, "app/api/router.py must include transfer_router (not just comments)"

    def test_transfer_testcases_endpoint_defined(self):
        """[P0] transfer.py에 POST /testcases 엔드포인트가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert "testcases" in content
        assert "post" in content.lower()

    def test_transfer_schemas_importable(self):
        """[P0] TransferTestCasesRequest/Response가 import 가능하다."""
        from modules.m1.schemas import TransferTestCasesRequest, TransferTestCasesResponse

        assert inspect.isclass(TransferTestCasesRequest)
        assert inspect.isclass(TransferTestCasesResponse)

    def test_m1_service_constructor_accepts_4_deps(self):
        """[P0] M1Service 생성자에 4개 의존성(session, autorag, cost, storage)."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.__init__)
        params = list(sig.parameters.keys())
        # self 제외 4개
        non_self = [p for p in params if p != "self"]
        assert len(non_self) == 4

    def test_di_functions_importable(self):
        """[P0] Transfer API에 필요한 DI 함수들이 import 가능하다."""
        from app.dependencies import (
            get_autorag_adapter,
            get_cost_tracker,
            get_db_session,
            get_settings,
            get_storage_adapter,
        )

        assert callable(get_settings)
        assert callable(get_db_session)
        assert callable(get_storage_adapter)
        assert callable(get_autorag_adapter)
        assert callable(get_cost_tracker)

    def test_no_m2_import_in_m1_service(self):
        """[P0] modules/m1/service.py에서 modules/m2/를 import하지 않는다 (ADR-003)."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "service.py"
        content = source_file.read_text()
        assert (
            "modules.m2" not in content and "from modules.m2" not in content
        ), "modules/m1/service.py must NOT import modules/m2 (ADR-003)"
