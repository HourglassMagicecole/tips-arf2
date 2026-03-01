"""M2Service 단위 테스트 + DI 배선 검증.

Task 5: DI 배선 검증 (인스턴스화, 메서드 존재, 의존성 저장).
Task 7: M2Service 메서드 단위 테스트 (load/summary/upload/connection).
"""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import EvaluationError, StorageError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestSuite,
    TestType,
    ValidationStatus,
)
from modules.m2.schemas import (
    AgentEndpointConfig,
    TestSuiteUploadRequest,
)
from modules.m2.service import M2Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_session():
    """AsyncSession mock."""
    s = AsyncMock()
    s.add = MagicMock()
    s.commit = AsyncMock()
    s.refresh = AsyncMock()
    s.get = AsyncMock(return_value=MagicMock())
    return s


@pytest.fixture
def mock_storage():
    """StorageAdapter mock (spec=True)."""
    a = MagicMock(spec=StorageAdapter)
    a.upload.return_value = None
    a.delete.return_value = None
    a.default_bucket = "tips-arf2"
    return a


@pytest.fixture
def sample_test_suite():
    """테스트용 TestSuite."""
    return TestSuite(
        name="Unit Test Suite",
        test_cases=[
            TestCase(
                input=TestCaseInput(query="질문1", context=["문서1"]),
                expected_output=TestCaseExpectedOutput(response="응답1"),
                test_type=TestType.TESTING,
                validation_status=ValidationStatus.PASSED,
                metadata=TestCaseMetadata(domain="교육"),
            ),
            TestCase(
                input=TestCaseInput(query="질문2", context=["문서2"]),
                expected_output=TestCaseExpectedOutput(response="응답2"),
                test_type=TestType.TESTING,
                validation_status=ValidationStatus.PASSED,
                metadata=TestCaseMetadata(domain="교육"),
            ),
            TestCase(
                input=TestCaseInput(query="질문3", context=["문서3"]),
                expected_output=TestCaseExpectedOutput(response="응답3"),
                test_type=TestType.SECURITY,
                validation_status=ValidationStatus.FAILED,
                metadata=TestCaseMetadata(domain="금융"),
            ),
        ],
    )


@pytest.fixture
def mock_suite_record():
    """TestSuiteRecord mock."""
    record = MagicMock()
    record.id = uuid4()
    record.name = "Unit Test Suite"
    record.artifact_path = f"test-suites/{record.id}.json"
    record.total_cases = 3
    record.created_at = MagicMock()
    return record


@pytest.fixture
def valid_agent_config():
    """유효한 AgentEndpointConfig."""
    return AgentEndpointConfig(
        url="https://agent.example.com/api",
        api_key="sk-1234abcdefghijkl",
        name="My Agent",
        timeout_seconds=10,
    )


# ==============================================================================
# Task 5: DI 배선 검증
# ==============================================================================


class TestM2ServiceDI:
    """DI 배선 검증 테스트."""

    def test_m2service_instantiation(self, mock_session, mock_storage):
        """M2Service(session, storage_adapter) 정상 생성."""
        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        assert svc is not None

    def test_m2service_has_required_methods(self):
        """load_test_suite, get_suite_summary, upload_test_suite, test_agent_connection 존재."""
        assert hasattr(M2Service, "load_test_suite")
        assert hasattr(M2Service, "get_suite_summary")
        assert hasattr(M2Service, "upload_test_suite")
        assert hasattr(M2Service, "test_agent_connection")

    def test_m2service_dependencies_stored(self, mock_session, mock_storage):
        """생성자에서 주입된 의존성이 내부 속성에 저장."""
        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        assert svc._session is mock_session
        assert svc._storage_adapter is mock_storage

    def test_test_agent_connection_is_staticmethod(self):
        """test_agent_connection이 @staticmethod."""
        assert isinstance(M2Service.__dict__["test_agent_connection"], staticmethod)


# ==============================================================================
# Task 7.1: load_test_suite
# ==============================================================================


class TestLoadTestSuite:
    """load_test_suite 단위 테스트."""

    @pytest.mark.asyncio
    async def test_load_test_suite_success(self, mock_session, mock_storage, sample_test_suite, mock_suite_record):
        """정상 로딩: DB 레코드 + S3 JSON -> TestSuite 객체."""
        mock_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        result = await svc.load_test_suite(mock_suite_record.id)

        assert isinstance(result, TestSuite)
        assert len(result.test_cases) == 3

    @pytest.mark.asyncio
    async def test_load_test_suite_not_found(self, mock_session, mock_storage):
        """DB 레코드 없음 -> SUITE_NOT_FOUND."""
        mock_session.get = AsyncMock(return_value=None)
        svc = M2Service(session=mock_session, storage_adapter=mock_storage)

        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(uuid4())
        assert exc_info.value.error_code == "SUITE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_load_test_suite_invalid_json(self, mock_session, mock_storage, mock_suite_record):
        """손상된 JSON -> INVALID_TESTSUITE."""
        mock_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage.download.return_value = b"invalid json"

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(mock_suite_record.id)
        assert exc_info.value.error_code == "INVALID_TESTSUITE"

    @pytest.mark.asyncio
    async def test_load_test_suite_storage_error(self, mock_session, mock_storage, mock_suite_record):
        """StorageError -> SUITE_LOAD_FAILED."""
        mock_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage.download.side_effect = StorageError(message="download failed", error_code="STORAGE_ERROR")

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        with pytest.raises(EvaluationError) as exc_info:
            await svc.load_test_suite(mock_suite_record.id)
        assert exc_info.value.error_code == "SUITE_LOAD_FAILED"


# ==============================================================================
# Task 7.2: get_suite_summary
# ==============================================================================


class TestGetSuiteSummary:
    """get_suite_summary 단위 테스트."""

    @pytest.mark.asyncio
    async def test_get_suite_summary_distribution(
        self, mock_session, mock_storage, sample_test_suite, mock_suite_record
    ):
        """type/domain/status 분포 정확성."""
        mock_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage.download.return_value = sample_test_suite.model_dump_json().encode()

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        summary = await svc.get_suite_summary(mock_suite_record.id)

        assert summary.total_cases == 3
        assert summary.type_distribution == {"testing": 2, "security": 1}
        assert summary.domain_distribution == {"교육": 2, "금융": 1}
        assert summary.status_distribution == {"PASSED": 2, "FAILED": 1}

    @pytest.mark.asyncio
    async def test_get_suite_summary_null_domain(self, mock_session, mock_storage, mock_suite_record):
        """metadata.domain이 None -> "unknown"으로 집계."""
        suite = TestSuite(
            name="No Domain",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        mock_session.get = AsyncMock(return_value=mock_suite_record)
        mock_storage.download.return_value = suite.model_dump_json().encode()

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        summary = await svc.get_suite_summary(mock_suite_record.id)

        assert summary.domain_distribution.get("unknown", 0) >= 1


# ==============================================================================
# Task 7.3: upload_test_suite
# ==============================================================================


class TestUploadTestSuite:
    """upload_test_suite 단위 테스트."""

    @pytest.mark.asyncio
    async def test_upload_test_suite_success(self, mock_session, mock_storage):
        """정상 업로드: S3 + DB 저장 후 응답."""
        suite = TestSuite(
            name="Upload Test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Upload Test",
            test_suite=suite,
        )

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        result = await svc.upload_test_suite(request)

        assert result.suite_id is not None
        assert "test-suites/" in result.artifact_path
        assert result.total_cases == 1
        mock_storage.upload.assert_called_once()
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_test_suite_experiment_not_found(self, mock_session, mock_storage):
        """Experiment 미존재 -> EXPERIMENT_NOT_FOUND."""
        mock_session.get = AsyncMock(return_value=None)
        suite = TestSuite(
            name="test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Test",
            test_suite=suite,
        )

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)
        assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_upload_test_suite_db_failure_cleanup(self, mock_session, mock_storage):
        """DB commit 실패 -> S3 보상 삭제 + UPLOAD_FAILED."""
        mock_session.commit = AsyncMock(side_effect=Exception("DB commit failed"))
        suite = TestSuite(
            name="test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Test",
            test_suite=suite,
        )

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)

        assert exc_info.value.error_code == "UPLOAD_FAILED"
        mock_storage.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_upload_test_suite_db_failure_cleanup_s3_also_fails(self, mock_session, mock_storage):
        """DB commit 실패 + S3 삭제 실패 -> 원래 에러 유지."""
        mock_session.commit = AsyncMock(side_effect=Exception("DB commit failed"))
        mock_storage.delete.side_effect = Exception("S3 delete failed")
        suite = TestSuite(
            name="test",
            test_cases=[
                TestCase(
                    input=TestCaseInput(query="q", context=["c"]),
                    expected_output=TestCaseExpectedOutput(response="r"),
                    test_type=TestType.TESTING,
                ),
            ],
        )
        request = TestSuiteUploadRequest(
            experiment_id=uuid4(),
            suite_name="Test",
            test_suite=suite,
        )

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        with pytest.raises(EvaluationError) as exc_info:
            await svc.upload_test_suite(request)

        assert exc_info.value.error_code == "UPLOAD_FAILED"


# ==============================================================================
# Task 7.4: test_agent_connection
# ==============================================================================


class TestAgentConnection:
    """test_agent_connection 단위 테스트."""

    @pytest.mark.asyncio
    async def test_agent_connection_success(self, valid_agent_config):
        """200 응답 -> reachable=True."""
        import httpx

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_agent_config)

        assert result.reachable is True
        assert result.status_code == 200
        assert result.latency_ms >= 0

    @pytest.mark.asyncio
    async def test_agent_connection_sends_auth_header(self, valid_agent_config):
        """api_key 존재 시 Authorization: Bearer 헤더 전송."""
        import httpx

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            await M2Service.test_agent_connection(valid_agent_config)

        # get() 호출 시 headers 인자 확인
        call_kwargs = mock_client.get.call_args
        assert "headers" in call_kwargs.kwargs or (len(call_kwargs.args) > 1 or "headers" in (call_kwargs.kwargs or {}))
        headers = call_kwargs.kwargs.get("headers", {})
        assert headers.get("Authorization") == f"Bearer {valid_agent_config.api_key}"

    @pytest.mark.asyncio
    async def test_agent_connection_server_error(self, valid_agent_config):
        """500 응답 -> reachable=False."""
        import httpx

        mock_response = AsyncMock()
        mock_response.status_code = 500

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_agent_config)

        assert result.reachable is False
        assert result.status_code == 500
        assert "500" in result.error_message

    @pytest.mark.asyncio
    async def test_agent_connection_timeout(self, valid_agent_config):
        """TimeoutException -> reachable=False, "연결 시간 초과"."""
        import httpx

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_agent_config)

        assert result.reachable is False
        assert "시간 초과" in result.error_message

    @pytest.mark.asyncio
    async def test_agent_connection_connect_error(self, valid_agent_config):
        """ConnectError -> reachable=False, "연결 실패" 포함."""
        import httpx

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("DNS lookup failed"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_agent_config)

        assert result.reachable is False
        assert "연결 실패" in result.error_message

    @pytest.mark.asyncio
    async def test_agent_connection_api_key_masking(self, valid_agent_config):
        """결과에 마스킹된 API 키 포함."""
        import httpx

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_agent_config)

        assert result.masked_api_key == "sk-1****"
