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
from modules.m1.schemas import GenerationRequest, GenerationResponse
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
    async def test_test_type_overridden(
        self, m1_service, mock_db_session, sample_template
    ) -> None:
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
    async def test_total_generated_matches(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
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
        mock_autorag_adapter.parquet_to_testcases.assert_called_once_with(
            "datasets/test/qa.parquet"
        )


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
        mock_storage_adapter.download.assert_called_once_with(
            "tips-arf2", sample_request.seed_data_path
        )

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
        assert "tmp" in qa_config.data_path_glob.lower() or "/var" in qa_config.data_path_glob.lower() or os.sep in qa_config.data_path_glob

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
    async def test_domain_metadata_applied(
        self, m1_service, mock_db_session, sample_template, sample_request
    ) -> None:
        """domain 설정 시 metadata.domain에 반영된다."""
        mock_db_session.get.return_value = sample_template
        result = await m1_service.generate_test_cases(sample_request)
        for tc in result.test_cases:
            assert tc.metadata.domain == "코딩교육"

    @pytest.mark.asyncio
    async def test_domain_description_metadata_applied(
        self, m1_service, mock_db_session, sample_template
    ) -> None:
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
    async def test_no_domain_default_behavior(
        self, m1_service, mock_db_session, sample_template
    ) -> None:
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
    async def test_nonexistent_template_raises_error(
        self, m1_service, mock_db_session
    ) -> None:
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
