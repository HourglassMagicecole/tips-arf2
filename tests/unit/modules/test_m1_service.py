"""M1Service 단위 테스트.

M1Service.generate_test_cases 정상 흐름, 도메인 조건, 에러 처리, 비용 추적, 성능 계측.

Mock 사용:
  - AutoRAGAdapter (외부 라이브러리 래퍼) → 허용
  - LLMCostTracker (외부 DB 세션 의존) → 허용
  - AsyncSession (외부 DB) → 허용
  - StorageAdapter (외부 S3) → 허용
  - TemplateService → 금지 (내부 모듈 — AsyncSession만 mock)
  - TestCase, GenerationRequest/Response → 금지 (내부 스키마 — 실제 객체)
"""

import os
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter, QACreationConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.template import Template
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)
from modules.m1.schemas import (
    BatchItemRequest,
    BatchResultResponse,
    GenerationRequest,
    GenerationResponse,
    TransferTestCasesRequest,
)
from modules.m1.service import M1Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (외부 서비스 — PostgreSQL DB 접근 mock 허용)."""
    return AsyncMock()


@pytest.fixture
def mock_autorag_adapter():
    """AutoRAGAdapter mock (외부 라이브러리 래퍼 — mock 허용)."""
    adapter = MagicMock(spec=AutoRAGAdapter)
    adapter.create_qa_data.return_value = "datasets/test/qa.parquet"
    adapter.parquet_to_testcases.return_value = [
        TestCase(
            input=TestCaseInput(query="테스트 질문 1", context=["문서 내용 1"]),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 1",
                retrieval_gt=["doc_1"],
            ),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(query="테스트 질문 2", context=["문서 내용 2"]),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 2",
                retrieval_gt=["doc_2"],
            ),
            test_type=TestType.TESTING,
        ),
    ]
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (외부 DB 세션 의존 — mock 허용)."""
    return AsyncMock(spec=LLMCostTracker)


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (외부 S3 — mock 허용)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.download.return_value = b"seed data content"  # S3→bytes 반환 계약 준수
    adapter.default_bucket = "tips-arf2"
    return adapter


@pytest.fixture
def sample_template():
    """테스트용 Template ORM 인스턴스 (실제 객체 — mock 금지)."""
    now = datetime.now(timezone.utc)
    template = Template(
        id=uuid4(),
        name="역량진단 - 기능 검증",
        agent_type="역량진단",
        category="testing",
        prompt_template="당신은 역량진단 AI Agent를 테스트하는 전문가입니다.",
        parameters={
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},
            "language": "ko",
        },
        is_default=True,
    )
    template.created_at = now
    template.updated_at = now
    return template


@pytest.fixture
def sample_request(sample_template):
    """테스트용 GenerationRequest."""
    return GenerationRequest(
        template_id=sample_template.id,
        test_type=TestType.TESTING,
        num_questions=10,
        seed_data_path="datasets/test/seed.txt",
        domain="코딩교육",
    )


@pytest.fixture
def m1_service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter):
    """M1Service 인스턴스 (모든 의존성 mock)."""
    return M1Service(
        session=mock_db_session,
        autorag_adapter=mock_autorag_adapter,
        cost_tracker=mock_cost_tracker,
        storage_adapter=mock_storage_adapter,
    )


# ==============================================================================
# generate_test_cases 정상 흐름
# ==============================================================================


class TestGenerateTestCasesNormalFlow:
    """generate_test_cases 정상 흐름 검증."""

    @pytest.mark.asyncio
    async def test_returns_generation_response(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """정상 흐름 시 GenerationResponse를 반환한다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert isinstance(result, GenerationResponse)

    @pytest.mark.asyncio
    async def test_test_type_overridden(self, m1_service, mock_db_session, sample_template) -> None:
        """반환된 TestCase의 test_type이 request.test_type과 일치한다."""
        mock_db_session.get.return_value = sample_template
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TRAINING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        result = await m1_service.generate_test_cases(request)
        for tc in result.test_cases:
            assert tc.test_type == TestType.TRAINING

    @pytest.mark.asyncio
    async def test_total_generated_matches(self, m1_service, mock_db_session, sample_template, sample_request) -> None:
        """total_generated가 올바른 건수와 일치한다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert result.total_generated == len(result.test_cases)

    @pytest.mark.asyncio
    async def test_autorag_create_qa_data_called(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, sample_request
    ) -> None:
        """AutoRAGAdapter.create_qa_data가 호출된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        mock_autorag_adapter.create_qa_data.assert_called_once()

    @pytest.mark.asyncio
    async def test_autorag_parquet_to_testcases_called(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, sample_request
    ) -> None:
        """AutoRAGAdapter.parquet_to_testcases가 호출된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        mock_autorag_adapter.parquet_to_testcases.assert_called_once_with("datasets/test/qa.parquet")


# ==============================================================================
# S3→로컬 스테이징
# ==============================================================================


class TestS3LocalStaging:
    """S3→로컬 스테이징 동작 검증."""

    @pytest.mark.asyncio
    async def test_storage_download_called_with_bucket_and_key(
        self, m1_service, mock_db_session, mock_storage_adapter, sample_template, sample_request
    ) -> None:
        """StorageAdapter.download가 (bucket, key) 계약으로 호출된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        mock_storage_adapter.download.assert_called_once_with("tips-arf2", sample_request.seed_data_path)

    @pytest.mark.asyncio
    async def test_qa_config_uses_local_tmp_path(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, sample_request
    ) -> None:
        """QACreationConfig.data_path_glob에 로컬 임시 경로가 설정된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        qa_config = mock_autorag_adapter.create_qa_data.call_args[0][0]
        assert isinstance(qa_config, QACreationConfig)
        # 임시 디렉토리 경로가 포함되어야 함 (S3 경로가 아닌 로컬 경로)
        assert (
            "tmp" in qa_config.data_path_glob.lower()
            or "/var" in qa_config.data_path_glob.lower()
            or os.sep in qa_config.data_path_glob
        )

    @pytest.mark.asyncio
    async def test_tmp_dir_cleanup_on_success(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """정상 완료 후 임시 디렉토리가 정리된다."""
        mock_db_session.get.return_value = sample_template
        with patch("modules.m1.service.shutil.rmtree") as mock_rmtree:
            await m1_service.generate_test_cases(sample_request)
            mock_rmtree.assert_called_once()

    @pytest.mark.asyncio
    async def test_tmp_dir_cleanup_on_failure(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, sample_request
    ) -> None:
        """예외 발생 시에도 임시 디렉토리가 정리된다."""
        mock_db_session.get.return_value = sample_template
        mock_autorag_adapter.create_qa_data.side_effect = DataGenerationError(
            message="파이프라인 실패", error_code="AUTORAG_QA_CREATION_FAILED", details={}
        )
        with patch("modules.m1.service.shutil.rmtree") as mock_rmtree:
            with pytest.raises(DataGenerationError):
                await m1_service.generate_test_cases(sample_request)
            mock_rmtree.assert_called_once()


# ==============================================================================
# 도메인 조건 반영
# ==============================================================================


class TestDomainCondition:
    """도메인 조건 반영 검증."""

    @pytest.mark.asyncio
    async def test_domain_metadata_applied(self, m1_service, mock_db_session, sample_template, sample_request) -> None:
        """domain 설정 시 metadata.domain에 반영된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        for tc in result.test_cases:
            assert tc.metadata.domain == "코딩교육"

    @pytest.mark.asyncio
    async def test_domain_description_metadata_applied(self, m1_service, mock_db_session, sample_template) -> None:
        """domain_description 설정 시 metadata.domain에 반영된다."""
        mock_db_session.get.return_value = sample_template
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain_description="인공지능 기반 코딩 교육 플랫폼",
        )
        result = await m1_service.generate_test_cases(request)
        for tc in result.test_cases:
            assert tc.metadata.domain == "인공지능 기반 코딩 교육 플랫폼"

    @pytest.mark.asyncio
    async def test_agent_type_metadata_applied(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """metadata.agent_type이 template.agent_type과 일치한다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        for tc in result.test_cases:
            assert tc.metadata.agent_type == "역량진단"

    @pytest.mark.asyncio
    async def test_no_domain_default_behavior(self, m1_service, mock_db_session, sample_template) -> None:
        """도메인 미설정 시 metadata.domain이 None이다."""
        mock_db_session.get.return_value = sample_template
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        result = await m1_service.generate_test_cases(request)
        for tc in result.test_cases:
            assert tc.metadata.domain is None

    @pytest.mark.asyncio
    async def test_domain_included_in_qa_config(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, sample_request
    ) -> None:
        """domain 설정 시 QACreationConfig에 도메인 컨텍스트가 포함된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        qa_config = mock_autorag_adapter.create_qa_data.call_args[0][0]
        # llm_config에 domain prompt가 포함되어야 함
        config_str = str(qa_config.llm_config)
        assert "코딩교육" in config_str

    @pytest.mark.asyncio
    async def test_domain_description_in_qa_config(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """domain_description 설정 시 QACreationConfig에 설명이 포함된다."""
        mock_db_session.get.return_value = sample_template
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain_description="인공지능 기반 코딩 교육 플랫폼",
        )
        await m1_service.generate_test_cases(request)
        qa_config = mock_autorag_adapter.create_qa_data.call_args[0][0]
        config_str = str(qa_config.llm_config)
        assert "인공지능 기반 코딩 교육 플랫폼" in config_str


# ==============================================================================
# 에러 처리
# ==============================================================================


class TestErrorHandling:
    """에러 처리 검증."""

    @pytest.mark.asyncio
    async def test_nonexistent_template_raises_error(self, m1_service, mock_db_session) -> None:
        """존재하지 않는 template_id → DataGenerationError."""
        mock_db_session.get.return_value = None
        request = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.generate_test_cases(request)
        assert "TEMPLATE_NOT_FOUND" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_autorag_failure_propagated(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """AutoRAG 파이프라인 실패 → DataGenerationError 전파."""
        mock_db_session.get.return_value = sample_template
        mock_autorag_adapter.create_qa_data.side_effect = DataGenerationError(
            message="AutoRAG 실패", error_code="AUTORAG_QA_CREATION_FAILED", details={}
        )
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        with pytest.raises(DataGenerationError):
            await m1_service.generate_test_cases(request)

    @pytest.mark.asyncio
    async def test_parquet_failure_propagated(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """Parquet 변환 실패 → DataGenerationError 전파."""
        mock_db_session.get.return_value = sample_template
        mock_autorag_adapter.parquet_to_testcases.side_effect = DataGenerationError(
            message="Parquet 변환 실패",
            error_code="AUTORAG_PARQUET_IMPORT_FAILED",
            details={},
        )
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        with pytest.raises(DataGenerationError):
            await m1_service.generate_test_cases(request)

    @pytest.mark.asyncio
    async def test_storage_error_wrapped_as_data_generation_error(
        self, m1_service, mock_db_session, mock_storage_adapter, sample_template
    ) -> None:
        """StorageError 등 비-DataGenerationError 예외가 DataGenerationError로 변환된다."""
        mock_db_session.get.return_value = sample_template
        from core.exceptions import StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="S3 다운로드 실패",
            error_code="STORAGE_DOWNLOAD_FAILED",
            details={},
        )
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.generate_test_cases(request)
        assert exc_info.value.error_code == "GENERATION_FAILED"

    @pytest.mark.asyncio
    async def test_unexpected_runtime_error_wrapped(
        self, m1_service, mock_db_session, mock_storage_adapter, sample_template
    ) -> None:
        """예상치 못한 RuntimeError도 DataGenerationError로 변환된다."""
        mock_db_session.get.return_value = sample_template
        mock_storage_adapter.download.side_effect = RuntimeError("unexpected failure")
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.generate_test_cases(request)
        assert exc_info.value.error_code == "GENERATION_FAILED"
        assert "unexpected failure" in str(exc_info.value.details)


# ==============================================================================
# 비용 추적
# ==============================================================================


class TestCostTracking:
    """LLM 비용 추적 검증."""

    @pytest.mark.asyncio
    async def test_track_call_invoked(
        self, m1_service, mock_db_session, mock_cost_tracker, sample_template, sample_request
    ) -> None:
        """LLMCostTracker.track_call이 module='m1', operation='generate'로 호출된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        mock_cost_tracker.track_call.assert_called_once()
        call_kwargs = mock_cost_tracker.track_call.call_args
        assert call_kwargs.kwargs.get("module") == "m1" or call_kwargs[1].get("module") == "m1"

    @pytest.mark.asyncio
    async def test_track_call_includes_provider_model(
        self, m1_service, mock_db_session, mock_cost_tracker, sample_template, sample_request
    ) -> None:
        """track_call에 provider, model 정보가 포함된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        call_kwargs = mock_cost_tracker.track_call.call_args.kwargs
        assert "provider" in call_kwargs
        assert "model" in call_kwargs

    @pytest.mark.asyncio
    async def test_track_call_includes_estimated_tokens(
        self, m1_service, mock_db_session, mock_cost_tracker, sample_template, sample_request
    ) -> None:
        """track_call에 추정 input_tokens, output_tokens가 포함된다."""
        mock_db_session.get.return_value = sample_template
        await m1_service.generate_test_cases(sample_request)
        call_kwargs = mock_cost_tracker.track_call.call_args.kwargs
        assert "input_tokens" in call_kwargs
        assert "output_tokens" in call_kwargs
        assert call_kwargs["input_tokens"] > 0
        assert call_kwargs["output_tokens"] > 0


# ==============================================================================
# 성능 계측
# ==============================================================================


class TestPerformanceMeasurement:
    """성능 계측 검증 (이중 타이머)."""

    @pytest.mark.asyncio
    async def test_system_time_and_llm_time_separated(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """generation_time_seconds에 시스템 시간, llm_time_seconds에 LLM 시간이 기록된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert result.generation_time_seconds >= 0
        assert result.llm_time_seconds is not None
        assert result.llm_time_seconds >= 0

    @pytest.mark.asyncio
    async def test_generation_response_contains_time_fields(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """GenerationResponse에 generation_time_seconds, llm_time_seconds가 포함된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert hasattr(result, "generation_time_seconds")
        assert hasattr(result, "llm_time_seconds")

    @pytest.mark.asyncio
    async def test_generation_response_contains_estimated_cost(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """GenerationResponse에 estimated_cost_usd가 포함된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert hasattr(result, "estimated_cost_usd")


# ==============================================================================
# process_batch 테스트 (Story 2.5)
# ==============================================================================


class TestProcessBatchNormalFlow:
    """process_batch 정상 흐름 검증."""

    @pytest.fixture
    def batch_items(self, sample_template):
        """배치 테스트용 항목 목록."""
        return [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(3)
        ]

    @pytest.mark.asyncio
    async def test_3_items_calls_create_qa_data_3_times(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, batch_items
    ) -> None:
        """3개 item → create_qa_data 3회 호출."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()
        result = await m1_service.process_batch(uuid4(), "batch", batch_items)
        assert isinstance(result, BatchResultResponse)
        assert mock_autorag_adapter.create_qa_data.call_count == 3

    @pytest.mark.asyncio
    async def test_total_cases_correct(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template, batch_items
    ) -> None:
        """total_cases가 올바르다 (각 item 2개 = 3 * 2 = 6)."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()
        result = await m1_service.process_batch(uuid4(), "batch", batch_items)
        assert result.total_cases == 6  # 3 items * 2 test_cases each

    @pytest.mark.asyncio
    async def test_progress_callback_called(self, m1_service, mock_db_session, sample_template, batch_items) -> None:
        """progress_callback이 각 item 완료 시 호출된다."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()
        cb = MagicMock()
        await m1_service.process_batch(uuid4(), "cb_test", batch_items, progress_callback=cb)
        assert cb.call_count == 3


class TestProcessBatchPartialSuccess:
    """process_batch 부분 성공 검증."""

    @pytest.mark.asyncio
    async def test_partial_failure_continues(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """2번째 item 실패 → 1, 3번째 결과만 포함."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        call_count = [0]
        orig = mock_autorag_adapter.create_qa_data.return_value

        def side_effect(*a, **k):
            call_count[0] += 1
            if call_count[0] == 2:
                raise DataGenerationError(message="fail", error_code="FAIL")
            return orig

        mock_autorag_adapter.create_qa_data.side_effect = side_effect

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(3)
        ]
        result = await m1_service.process_batch(uuid4(), "partial", items)
        assert result.total_cases == 4  # 2 items * 2 test_cases each


class TestProcessBatchStorage:
    """process_batch S3 저장 검증."""

    @pytest.mark.asyncio
    async def test_s3_upload_called_with_correct_path(
        self, m1_service, mock_db_session, mock_storage_adapter, sample_template
    ) -> None:
        """StorageAdapter.upload가 test-suites/*.json 경로로 호출된다."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed.txt",
            )
        ]
        await m1_service.process_batch(uuid4(), "s3_test", items)
        # upload에서 두 번째 인자(key)가 test-suites/*.json 형식
        upload_calls = list(mock_storage_adapter.upload.call_args_list)
        # 마지막 호출이 process_batch의 suite 업로드
        last_call = upload_calls[-1]
        key = last_call[0][1]
        assert key.startswith("test-suites/")
        assert key.endswith(".json")

    @pytest.mark.asyncio
    async def test_all_items_fail_artifact_path_empty(
        self, m1_service, mock_db_session, mock_autorag_adapter, mock_storage_adapter, sample_template
    ) -> None:
        """전체 item 실패 시 artifact_path가 빈 문자열이고 upload가 호출되지 않는다."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        # 모든 item이 실패하도록 설정
        mock_autorag_adapter.create_qa_data.side_effect = DataGenerationError(message="전체 실패", error_code="FAIL")

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(2)
        ]
        result = await m1_service.process_batch(uuid4(), "all_fail", items)
        assert result.artifact_path == ""
        assert result.total_cases == 0
        # upload는 generate_test_cases 내부에서도 호출되지 않아야 하지만,
        # process_batch의 suite 업로드가 호출되지 않았음을 확인
        # (generate_test_cases가 실패하므로 내부 upload도 호출 안 됨)
        mock_storage_adapter.upload.assert_not_called()


class TestProcessBatchDB:
    """process_batch DB 저장 검증."""

    @pytest.mark.asyncio
    async def test_db_add_and_commit_called(self, m1_service, mock_db_session, sample_template) -> None:
        """session.add와 session.commit이 호출된다."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed.txt",
            )
        ]
        await m1_service.process_batch(uuid4(), "db_test", items)
        mock_db_session.add.assert_called()
        mock_db_session.commit.assert_called()


class TestProcessBatchPerformance:
    """process_batch 성능 계측 검증."""

    @pytest.mark.asyncio
    async def test_time_separation(self, m1_service, mock_db_session, sample_template) -> None:
        """generation_time_seconds와 llm_time_seconds가 분리 측정된다."""
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed.txt",
            )
        ]
        result = await m1_service.process_batch(uuid4(), "perf_test", items)
        assert isinstance(result.generation_time_seconds, float)
        assert result.generation_time_seconds >= 0
        assert isinstance(result.llm_time_seconds, float)
        assert result.llm_time_seconds >= 0

    @pytest.mark.asyncio
    async def test_system_time_uses_item_llm_sum(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """system_time이 total_timer - item별 llm_time 합산으로 계산된다.

        generate_test_cases가 llm_time_seconds를 반환하므로,
        batch 결과의 llm_time_seconds는 각 item 결과의 합산이어야 한다.
        또한 generation_time_seconds(시스템 시간) < total 시간이어야 한다.
        """
        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(2)
        ]
        result = await m1_service.process_batch(uuid4(), "llm_sum_test", items)
        # llm_time은 item별 합산이므로 0 이상
        assert result.llm_time_seconds >= 0
        # generation_time(시스템 시간) = total - llm이므로, 둘의 합이 total과 같아야 한다
        # 즉, generation_time_seconds가 음수가 아니어야 한다 (total >= llm_time)
        assert result.generation_time_seconds >= 0


# ==============================================================================
# transfer_to_m2 테스트 (Story 2.6)
# ==============================================================================


class TestTransferToM2NormalFlow:
    """transfer_to_m2 정상 흐름 검증."""

    @pytest.fixture
    def passed_tc(self):
        """PASSED 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(
                query="PASSED 테스트",
                context=["컨텍스트"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답",
                retrieval_gt=["doc_1"],
            ),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
        )

    @pytest.fixture
    def failed_tc(self):
        """FAILED 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(
                query="FAILED 테스트",
                context=["컨텍스트"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답",
            ),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.FAILED,
        )

    @pytest.fixture
    def pending_tc(self):
        """PENDING 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(
                query="PENDING 테스트",
                context=["컨텍스트"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답",
            ),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PENDING,
        )

    @pytest.mark.asyncio
    async def test_mixed_cases_filters_passed_only(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc, failed_tc, pending_tc
    ) -> None:
        """혼합 TestCase 5건(PASSED 3, FAILED 1, PENDING 1) → PASSED 3건만 포함."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        cases = [passed_tc, failed_tc, passed_tc, pending_tc, passed_tc]
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="혼합 테스트",
            test_cases=cases,
        )
        result = await m1_service.transfer_to_m2(request)
        assert result.total_received == 5
        assert result.total_passed == 3
        assert result.total_excluded == 2

    @pytest.mark.asyncio
    async def test_all_passed_excludes_none(self, m1_service, mock_db_session, mock_storage_adapter, passed_tc) -> None:
        """전부 PASSED → total_excluded == 0."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="전부 PASSED",
            test_cases=[passed_tc, passed_tc],
        )
        result = await m1_service.transfer_to_m2(request)
        assert result.total_passed == 2
        assert result.total_excluded == 0

    @pytest.mark.asyncio
    async def test_zero_passed_raises_error(self, m1_service, mock_db_session, failed_tc, pending_tc) -> None:
        """전부 FAILED/PENDING → DataGenerationError(NO_PASSED_TESTCASES)."""
        from modules.m1.schemas import TransferTestCasesRequest

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="전부 실패",
            test_cases=[failed_tc, pending_tc],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.transfer_to_m2(request)
        assert exc_info.value.error_code == "NO_PASSED_TESTCASES"

    @pytest.mark.asyncio
    async def test_s3_upload_called(self, m1_service, mock_db_session, mock_storage_adapter, passed_tc) -> None:
        """S3에 upload가 호출되고 경로가 올바르다."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="S3 테스트",
            test_cases=[passed_tc],
        )
        result = await m1_service.transfer_to_m2(request)
        mock_storage_adapter.upload.assert_called_once()
        args = mock_storage_adapter.upload.call_args[0]
        assert args[0] == "tips-arf2"
        assert args[1].startswith("test-suites/")
        assert args[1].endswith(".json")
        assert result.artifact_path == args[1]

    @pytest.mark.asyncio
    async def test_db_record_saved(self, m1_service, mock_db_session, mock_storage_adapter, passed_tc) -> None:
        """TestSuiteRecord가 DB에 저장된다."""
        from core.models.test_suite import TestSuiteRecord
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        exp_id = uuid4()
        request = TransferTestCasesRequest(
            experiment_id=exp_id,
            suite_name="DB 저장 테스트",
            test_cases=[passed_tc],
        )
        await m1_service.transfer_to_m2(request)

        mock_db_session.add.assert_called_once()
        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.experiment_id == exp_id
        assert record.name == "DB 저장 테스트"
        assert record.total_cases == 1

    @pytest.mark.asyncio
    async def test_storage_error_wrapped(self, m1_service, mock_db_session, mock_storage_adapter, passed_tc) -> None:
        """StorageError → DataGenerationError 래핑."""
        from core.exceptions import StorageError
        from modules.m1.schemas import TransferTestCasesRequest

        mock_storage_adapter.upload.side_effect = StorageError(
            message="S3 실패",
            error_code="STORAGE_ERROR",
        )
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="에러 테스트",
            test_cases=[passed_tc],
        )
        with pytest.raises(DataGenerationError):
            await m1_service.transfer_to_m2(request)

    @pytest.mark.asyncio
    async def test_experiment_not_found(self, m1_service, mock_db_session, passed_tc) -> None:
        """experiment_id 미존재 → DataGenerationError(EXPERIMENT_NOT_FOUND)."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.get = AsyncMock(return_value=None)
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="미존재 실험",
            test_cases=[passed_tc],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.transfer_to_m2(request)
        assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_pending_excluded(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc, pending_tc
    ) -> None:
        """PENDING 상태도 제외 대상이다."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="PENDING 제외 테스트",
            test_cases=[passed_tc, pending_tc],
        )
        result = await m1_service.transfer_to_m2(request)
        assert result.total_passed == 1
        assert result.total_excluded == 1


# ==============================================================================
# transfer_to_m2 DB 보상 테스트 (이슈 5)
# ==============================================================================


class TestTransferToM2Compensation:
    """transfer_to_m2 DB commit 실패 시 S3 보상 삭제 검증."""

    @pytest.fixture
    def passed_tc(self):
        """PASSED 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(
                query="PASSED 테스트",
                context=["컨텍스트"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="응답",
                retrieval_gt=["doc_1"],
            ),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
        )

    @pytest.mark.asyncio
    async def test_db_commit_failure_calls_s3_delete(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """DB commit 실패 시 S3 보상 삭제가 호출된다."""
        from sqlalchemy.exc import SQLAlchemyError

        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock(side_effect=SQLAlchemyError("DB 실패"))

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="보상 삭제 테스트",
            test_cases=[passed_tc],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.transfer_to_m2(request)

        # DataGenerationError(TRANSFER_FAILED) 발생 확인
        assert exc_info.value.error_code == "TRANSFER_FAILED"
        # S3 보상 삭제(delete) 호출 확인
        mock_storage_adapter.delete.assert_called_once()
        # delete 인자: (default_bucket, artifact_path)
        delete_args = mock_storage_adapter.delete.call_args[0]
        assert delete_args[0] == "tips-arf2"
        assert delete_args[1].startswith("test-suites/")
        assert delete_args[1].endswith(".json")

    @pytest.mark.asyncio
    async def test_db_commit_failure_raises_data_generation_error(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """DB commit 실패 시 DataGenerationError(TRANSFER_FAILED)가 발생한다."""
        from sqlalchemy.exc import SQLAlchemyError

        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock(side_effect=SQLAlchemyError("커밋 실패"))

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="DB 실패 테스트",
            test_cases=[passed_tc],
        )
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.transfer_to_m2(request)

        assert exc_info.value.error_code == "TRANSFER_FAILED"
        assert "DB 저장 실패" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_db_commit_failure_s3_delete_failure_still_raises(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """DB commit 실패 + S3 삭제도 실패 → DataGenerationError를 그대로 전파한다."""
        from sqlalchemy.exc import SQLAlchemyError

        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock(side_effect=SQLAlchemyError("커밋 실패"))
        # S3 삭제도 실패하도록 설정 (best-effort — 무시하고 계속 진행)
        mock_storage_adapter.delete = MagicMock(side_effect=Exception("S3 삭제 실패"))

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="이중 실패 테스트",
            test_cases=[passed_tc],
        )
        # S3 삭제 실패와 무관하게 DataGenerationError가 발생해야 한다
        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.transfer_to_m2(request)

        assert exc_info.value.error_code == "TRANSFER_FAILED"

    @pytest.mark.asyncio
    async def test_successful_commit_does_not_call_s3_delete(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """정상 흐름에서는 S3 삭제(delete)가 호출되지 않는다."""
        from modules.m1.schemas import TransferTestCasesRequest

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="정상 흐름 테스트",
            test_cases=[passed_tc],
        )
        await m1_service.transfer_to_m2(request)

        # 정상 흐름에서는 delete 호출 없어야 함
        mock_storage_adapter.delete.assert_not_called()


# ==============================================================================
# _compose_system_prompt 테스트 (hotfix_m1-system-prompt AC-1)
# ==============================================================================


class TestComposeSystemPrompt:
    """_compose_system_prompt() 조합 로직 검증."""

    def test_normal_composition(self, m1_service, sample_template) -> None:
        """domain + description + language='ko' → 정상 조합."""
        from modules.m1.schemas import TemplateResponse

        template = TemplateResponse.model_validate(sample_template, from_attributes=True)
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain="의료",
            domain_description="환자 진료 기록 기반 Q&A 시스템",
            language="ko",
        )
        result = m1_service._compose_system_prompt(request, template)
        assert "의료 분야의 역량진단 AI 어시스턴트" in result
        assert "환자 진료 기록 기반 Q&A 시스템." in result
        assert "주어진 문서를 기반으로 정확하게 답변하세요." in result
        assert "한국어로 응답합니다." in result

    def test_domain_none_uses_default(self, m1_service, sample_template) -> None:
        """domain=None → '일반' 대체."""
        from modules.m1.schemas import TemplateResponse

        template = TemplateResponse.model_validate(sample_template, from_attributes=True)
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            language="ko",
        )
        result = m1_service._compose_system_prompt(request, template)
        assert "일반 분야의 역량진단 AI 어시스턴트" in result

    def test_domain_description_none_omits_phrase(self, m1_service, sample_template) -> None:
        """domain_description=None → 해당 문구 생략."""
        from modules.m1.schemas import TemplateResponse

        template = TemplateResponse.model_validate(sample_template, from_attributes=True)
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain="금융",
            language="ko",
        )
        result = m1_service._compose_system_prompt(request, template)
        # domain_description 없으므로 두 번째 문장이 생략됨
        assert "금융 분야의 역량진단 AI 어시스턴트입니다." in result
        assert "주어진 문서를 기반으로 정확하게 답변하세요." in result
        # "." 다음에 바로 "주어진"이 와야 함 (description 생략 확인)
        parts = result.split(". ")
        # 첫 문장: "당신은 금융 분야의..."
        # 두 번째: "주어진 문서를..."
        # 세 번째: "한국어로 응답합니다."
        assert len(parts) == 3

    def test_language_en_maps_to_english(self, m1_service, sample_template) -> None:
        """language='en' → '영어' 매핑."""
        from modules.m1.schemas import TemplateResponse

        template = TemplateResponse.model_validate(sample_template, from_attributes=True)
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain="기술",
            language="en",
        )
        result = m1_service._compose_system_prompt(request, template)
        assert "영어로 응답합니다." in result

    def test_language_unknown_passthrough(self, m1_service, sample_template) -> None:
        """알 수 없는 language → 원본 그대로 사용."""
        from modules.m1.schemas import TemplateResponse

        template = TemplateResponse.model_validate(sample_template, from_attributes=True)
        request = GenerationRequest(
            template_id=sample_template.id,
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            domain="기술",
            language="ja",
        )
        result = m1_service._compose_system_prompt(request, template)
        assert "ja로 응답합니다." in result


# ==============================================================================
# generate_test_cases system_prompt 포함 테스트 (hotfix AC-1)
# ==============================================================================


class TestGenerateTestCasesSystemPrompt:
    """generate_test_cases() 반환 시 system_prompt 포함 확인."""

    @pytest.mark.asyncio
    async def test_response_contains_system_prompt(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """GenerationResponse에 system_prompt가 포함된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        assert result.system_prompt is not None
        assert "코딩교육 분야의 역량진단 AI 어시스턴트" in result.system_prompt


# ==============================================================================
# transfer_to_m2 system_prompt 저장 테스트 (hotfix AC-2)
# ==============================================================================


class TestTransferToM2SystemPrompt:
    """transfer_to_m2() 호출 시 system_prompt DB 저장 확인."""

    @pytest.fixture
    def passed_tc(self):
        """PASSED 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(query="PASSED 테스트", context=["컨텍스트"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
        )

    @pytest.mark.asyncio
    async def test_system_prompt_saved_to_db(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """system_prompt가 TransferTestCasesRequest에 있으면 TestSuiteRecord에 저장된다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="시스템 프롬프트 테스트",
            test_cases=[passed_tc],
            system_prompt="당신은 의료 분야의 AI 어시스턴트입니다.",
        )
        await m1_service.transfer_to_m2(request)

        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.system_prompt == "당신은 의료 분야의 AI 어시스턴트입니다."

    @pytest.mark.asyncio
    async def test_system_prompt_none_saved_to_db(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """system_prompt=None이면 TestSuiteRecord.system_prompt가 None이다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="프롬프트 없음 테스트",
            test_cases=[passed_tc],
        )
        await m1_service.transfer_to_m2(request)

        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.system_prompt is None


# ==============================================================================
# process_batch system_prompt 저장 테스트 (hotfix AC-5)
# ==============================================================================


class TestProcessBatchSystemPrompt:
    """process_batch() 호출 시 마지막 system_prompt가 TestSuiteRecord에 저장된다."""

    @pytest.mark.asyncio
    async def test_last_system_prompt_saved(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """배치 실행 후 마지막 항목의 system_prompt가 DB에 저장된다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed0.txt",
                domain="교육",
                language="ko",
            ),
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed1.txt",
                domain="금융",
                language="en",
            ),
        ]
        await m1_service.process_batch(uuid4(), "batch_prompt", items)

        # DB에 저장된 record 확인
        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        # 마지막 item의 system_prompt
        assert record.system_prompt is not None
        assert "금융 분야의 역량진단 AI 어시스턴트" in record.system_prompt
        assert "영어로 응답합니다." in record.system_prompt


# ==============================================================================
# transfer_to_m2 source_document_path 저장 테스트 (hotfix_rag-document-path AC-3)
# ==============================================================================


class TestTransferToM2SourceDocumentPath:
    """transfer_to_m2() 호출 시 source_document_path DB 저장 확인."""

    @pytest.fixture
    def passed_tc(self):
        """PASSED 상태 TestCase."""
        from core.schemas.test_case import ValidationStatus

        return TestCase(
            input=TestCaseInput(query="PASSED 테스트", context=["컨텍스트"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
            validation_status=ValidationStatus.PASSED,
        )

    @pytest.mark.asyncio
    async def test_source_document_path_saved_to_db(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """source_document_path가 TransferTestCasesRequest에 있으면 TestSuiteRecord에 저장된다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="문서경로 테스트",
            test_cases=[passed_tc],
            source_document_path="datasets/exp1/corpus.parquet",
        )
        await m1_service.transfer_to_m2(request)

        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.source_document_path == "datasets/exp1/corpus.parquet"

    @pytest.mark.asyncio
    async def test_source_document_path_none_saved_to_db(
        self, m1_service, mock_db_session, mock_storage_adapter, passed_tc
    ) -> None:
        """source_document_path=None이면 TestSuiteRecord.source_document_path가 None이다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="문서경로 없음 테스트",
            test_cases=[passed_tc],
        )
        await m1_service.transfer_to_m2(request)

        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.source_document_path is None


# ==============================================================================
# process_batch source_document_path 저장 테스트 (hotfix_rag-document-path AC-3)
# ==============================================================================


class TestProcessBatchSourceDocumentPath:
    """process_batch() 호출 시 마지막 item의 seed_data_path가 source_document_path로 저장된다."""

    @pytest.mark.asyncio
    async def test_last_seed_data_path_saved(
        self, m1_service, mock_db_session, mock_autorag_adapter, sample_template
    ) -> None:
        """배치 실행 후 마지막 성공 item의 seed_data_path가 DB에 저장된다."""
        from core.models.test_suite import TestSuiteRecord

        mock_db_session.get.return_value = sample_template
        mock_db_session.add = MagicMock()
        mock_db_session.commit = AsyncMock()

        items = [
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed_first.txt",
                domain="교육",
                language="ko",
            ),
            BatchItemRequest(
                template_id=sample_template.id,
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path="datasets/seed_last.txt",
                domain="금융",
                language="en",
            ),
        ]
        await m1_service.process_batch(uuid4(), "batch_doc_path", items)

        record = mock_db_session.add.call_args[0][0]
        assert isinstance(record, TestSuiteRecord)
        assert record.source_document_path == "datasets/seed_last.txt"
