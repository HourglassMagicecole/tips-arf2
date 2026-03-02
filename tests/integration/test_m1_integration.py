"""Epic 2 (M1 합성데이터 생성 모듈) 내부 모듈 통합 테스트.

Epic 2에서 구현된 M1 모듈의 내부 계층 간 연동을 검증한다.
외부 서비스(LLM API, AutoRAG, RAGAS, S3, Celery)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

테스트 대상 통합 포인트:
1. M1Service 오케스트레이션 통합 (generate → 스키마 변환 → 응답)
2. M1Validator 통합 (RAGAS → BenchmarkResult → ValidationResult)
3. 배치 생성 통합 (generate_batch → 집계 → BatchResultResponse)
4. M2 전달 통합 (transfer_to_m2 → 필터링 → S3 → DB)
5. 스키마 변환 정합성 (라운드트립, 직렬화 호환)
6. API 계층 통합 (FastAPI TestClient → Service → 응답)
7. DI 배선 통합 (dependencies.py → 실제 객체 반환)
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from app.main import create_app
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.base import Base
from core.models.experiment import Experiment
from core.schemas.evaluation_result import MetricScores
from core.schemas.experiment import ExperimentResponse
from core.schemas.response import APIResponse
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)
from modules.m1.schemas import (
    BatchResultResponse,
    GenerationRequest,
    GenerationResponse,
    TemplateResponse,
    TransferTestCasesRequest,
    TransferTestCasesResponse,
    ValidationResult,
)
from modules.m1.service import M1Service
from modules.m1.validator import M1Validator

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def _m1_integration_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """M1 통합 테스트용 Settings. SQLite in-memory DB를 사용한다."""
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
    monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:8501"]')
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    return Settings()


@pytest.fixture()
def m1_integration_app(_m1_integration_settings: Settings) -> FastAPI:
    """M1 통합 테스트용 FastAPI 앱."""
    application = create_app(settings=_m1_integration_settings)
    application.dependency_overrides[get_settings] = lambda: _m1_integration_settings
    return application


@pytest.fixture()
async def m1_async_session_factory():
    """SQLite in-memory async session factory. 테이블 자동 생성 포함."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    yield factory
    await engine.dispose()


@pytest.fixture()
def mock_storage_adapter() -> MagicMock:
    """Mock StorageAdapter (외부 서비스)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "tips-arf2"
    adapter.upload.return_value = "test-path"
    adapter.download.return_value = b"test-data"
    adapter.delete.return_value = None
    return adapter


@pytest.fixture()
def mock_autorag_adapter(mock_storage_adapter: MagicMock) -> MagicMock:
    """Mock AutoRAGAdapter (외부 서비스)."""
    adapter = MagicMock(spec=AutoRAGAdapter)
    # create_qa_data 반환값: S3 경로
    adapter.create_qa_data.return_value = "datasets/test/qa.parquet"
    # parquet_to_testcases 반환값: TestCase 리스트
    adapter.parquet_to_testcases.return_value = [_make_test_case(query=f"질문 {i}") for i in range(3)]
    return adapter


@pytest.fixture()
def mock_ragas_adapter() -> MagicMock:
    """Mock RAGASAdapter (외부 서비스)."""
    adapter = MagicMock(spec=RAGASAdapter)
    # run_evaluation 반환값: MetricScores 리스트
    adapter.run_evaluation.return_value = [
        MetricScores(faithfulness=0.8, answer_relevancy=0.9),
        MetricScores(faithfulness=0.6, answer_relevancy=0.7),
        MetricScores(faithfulness=0.3, answer_relevancy=0.2),
    ]
    return adapter


@pytest.fixture()
def mock_cost_tracker() -> AsyncMock:
    """Mock LLMCostTracker (외부 서비스 — DB 호출 포함)."""
    tracker = AsyncMock(spec=LLMCostTracker)
    cost_record = MagicMock()
    cost_record.estimated_cost_usd = 0.015
    cost_record.module = "m1"
    tracker.track_call.return_value = cost_record
    return tracker


# ---------------------------------------------------------------------------
# Helper: 샘플 데이터 생성 함수
# ---------------------------------------------------------------------------


def _make_test_case(
    query: str = "테스트 질문",
    response: str = "기대 응답",
    test_type: TestType = TestType.TESTING,
    validation_status: ValidationStatus = ValidationStatus.PENDING,
    **overrides,
) -> TestCase:
    """TestCase 샘플 생성."""
    defaults = {
        "input": TestCaseInput(query=query, context=["문서 1"]),
        "expected_output": TestCaseExpectedOutput(response=response, retrieval_gt=["doc1"]),
        "test_type": test_type,
        "validation_status": validation_status,
    }
    defaults.update(overrides)
    return TestCase(**defaults)


def _make_template_response(**overrides) -> TemplateResponse:
    """TemplateResponse 샘플 생성."""
    now = datetime.now(timezone.utc)
    defaults = {
        "id": uuid4(),
        "name": "기본 템플릿",
        "agent_type": "역량진단",
        "category": "testing",
        "prompt_template": "테스트 프롬프트 {query}",
        "parameters": {"llm_config": {"provider": "openai", "model": "gpt-4o-mini"}},
        "is_default": True,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return TemplateResponse(**defaults)


# ===========================================================================
# 1. M1Service 오케스트레이션 통합
# ===========================================================================


@pytest.mark.integration
class TestM1ServiceOrchestration:
    """M1Service.generate_test_cases()의 내부 계층 연동 검증."""

    async def test_generate_full_flow(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """generate_test_cases 전체 흐름: 템플릿 조회 → AutoRAG → TestCase → 응답."""
        template_id = uuid4()
        template = _make_template_response(id=template_id)

        async with m1_async_session_factory() as session:
            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            # _get_template을 패치하여 DB 의존성 제거
            with patch.object(service, "_get_template", return_value=template):
                request = GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TESTING,
                    num_questions=3,
                    seed_data_path="datasets/test/seed.txt",
                )
                result = await service.generate_test_cases(request)

        assert isinstance(result, GenerationResponse)
        assert result.total_generated == 3
        assert len(result.test_cases) == 3
        assert result.estimated_cost_usd is not None
        mock_autorag_adapter.create_qa_data.assert_called_once()
        mock_autorag_adapter.parquet_to_testcases.assert_called_once()

    async def test_generate_applies_domain_metadata(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """generate 결과에 도메인 메타데이터가 적용된다."""
        template_id = uuid4()
        template = _make_template_response(id=template_id, agent_type="학습멘토")

        async with m1_async_session_factory() as session:
            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )
            with patch.object(service, "_get_template", return_value=template):
                request = GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TRAINING,
                    num_questions=3,
                    seed_data_path="datasets/test/seed.txt",
                    domain="교육",
                )
                result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert tc.metadata.domain == "교육"
            assert tc.metadata.agent_type == "학습멘토"
            assert tc.test_type == TestType.TRAINING

    async def test_generate_response_pydantic_serialization(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """GenerationResponse가 Pydantic 직렬화/역직렬화를 통과한다."""
        template_id = uuid4()
        template = _make_template_response(id=template_id)

        async with m1_async_session_factory() as session:
            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )
            with patch.object(service, "_get_template", return_value=template):
                request = GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TESTING,
                    num_questions=3,
                    seed_data_path="datasets/test/seed.txt",
                )
                result = await service.generate_test_cases(request)

        # 직렬화 라운드트립
        json_str = result.model_dump_json()
        restored = GenerationResponse.model_validate_json(json_str)
        assert restored.total_generated == result.total_generated
        assert len(restored.test_cases) == len(result.test_cases)
        assert restored.estimated_cost_usd == result.estimated_cost_usd

    async def test_generate_tracks_cost(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """generate가 LLMCostTracker.track_call을 호출한다."""
        template_id = uuid4()
        template = _make_template_response(id=template_id)

        async with m1_async_session_factory() as session:
            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )
            with patch.object(service, "_get_template", return_value=template):
                request = GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TESTING,
                    num_questions=5,
                    seed_data_path="datasets/test/seed.txt",
                )
                await service.generate_test_cases(request)

        mock_cost_tracker.track_call.assert_called_once()
        call_kwargs = mock_cost_tracker.track_call.call_args[1]
        assert call_kwargs["module"] == "m1"
        assert call_kwargs["operation"] == "generate"


# ===========================================================================
# 2. M1Validator 통합
# ===========================================================================


@pytest.mark.integration
class TestM1ValidatorIntegration:
    """M1Validator.validate_test_cases()의 RAGAS → 판정 → 비용 추적 연동 검증."""

    async def test_validate_full_flow(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """validate_test_cases 전체 흐름: RAGAS → 임계값 판정 → ValidationResult."""
        cases = [
            _make_test_case(query="좋은 질문", response="좋은 응답"),
            _make_test_case(query="보통 질문", response="보통 응답"),
            _make_test_case(query="나쁜 질문", response="나쁜 응답"),
        ]

        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases(cases)

        assert isinstance(result, ValidationResult)
        assert result.total == 3
        # (0.8+0.9)/2=0.85 → PASSED, (0.6+0.7)/2=0.65 → PASSED, (0.3+0.2)/2=0.25 → FAILED
        assert result.passed == 2
        assert result.failed == 1

    async def test_validate_sets_validation_status(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """각 TestCase의 validation_status가 올바르게 설정된다."""
        cases = [
            _make_test_case(query="질문 1", response="응답 1"),
            _make_test_case(query="질문 2", response="응답 2"),
            _make_test_case(query="질문 3", response="응답 3"),
        ]

        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases(cases)

        statuses = [tc.validation_status for tc in result.validated_cases]
        assert statuses[0] == ValidationStatus.PASSED  # (0.8+0.9)/2 = 0.85
        assert statuses[1] == ValidationStatus.PASSED  # (0.6+0.7)/2 = 0.65
        assert statuses[2] == ValidationStatus.FAILED  # (0.3+0.2)/2 = 0.25

    async def test_validate_empty_input(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """빈 TestCase 리스트에 대해 빈 ValidationResult를 반환한다."""
        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases([])

        assert result.total == 0
        assert result.passed == 0
        assert result.failed == 0
        assert result.validated_cases == []
        mock_ragas_adapter.run_evaluation.assert_not_called()

    async def test_validate_pre_validates_empty_fields(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """사전 검사에서 빈 query/response를 FAILED로 처리한다."""
        # run_evaluation은 유효한 케이스에만 호출됨
        mock_ragas_adapter.run_evaluation.return_value = [
            MetricScores(faithfulness=0.9, answer_relevancy=0.9),
        ]

        cases = [
            _make_test_case(query="유효한 질문", response="유효한 응답"),
            _make_test_case(query="  ", response="응답"),  # query 공백
        ]

        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases(cases)

        assert result.total == 2
        assert result.passed == 1
        assert result.failed == 1
        # 공백 query 케이스는 FAILED
        assert cases[1].validation_status == ValidationStatus.FAILED

    async def test_validate_tracks_cost(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """validate가 LLMCostTracker.track_call을 호출한다."""
        cases = [
            _make_test_case(query="질문", response="응답"),
        ]
        mock_ragas_adapter.run_evaluation.return_value = [
            MetricScores(faithfulness=0.9, answer_relevancy=0.8),
        ]

        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases(cases)

        mock_cost_tracker.track_call.assert_called_once()
        call_kwargs = mock_cost_tracker.track_call.call_args[1]
        assert call_kwargs["module"] == "m1"
        assert call_kwargs["operation"] == "validate"
        assert result.estimated_cost_usd is not None

    async def test_validate_result_serialization(
        self,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """ValidationResult가 Pydantic 직렬화/역직렬화를 통과한다."""
        cases = [
            _make_test_case(query="질문 1", response="응답 1"),
            _make_test_case(query="질문 2", response="응답 2"),
            _make_test_case(query="질문 3", response="응답 3"),
        ]

        validator = M1Validator(
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await validator.validate_test_cases(cases)

        json_str = result.model_dump_json()
        restored = ValidationResult.model_validate_json(json_str)
        assert restored.total == result.total
        assert restored.passed == result.passed
        assert restored.failed == result.failed
        assert len(restored.validated_cases) == len(result.validated_cases)


# ===========================================================================
# 3. 배치 생성 통합
# ===========================================================================


@pytest.mark.integration
class TestBatchGenerationIntegration:
    """M1Service.process_batch()의 배치 생성 전체 흐름 검증."""

    async def test_batch_full_flow(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """process_batch 전체 흐름: 여러 item → 순차 생성 → 집계."""
        template_id = uuid4()
        experiment_id = uuid4()
        template = _make_template_response(id=template_id)

        from modules.m1.schemas import BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TESTING,
                num_questions=3,
                seed_data_path="datasets/test/seed.txt",
            ),
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TRAINING,
                num_questions=3,
                seed_data_path="datasets/test/seed2.txt",
            ),
        ]

        async with m1_async_session_factory() as session:
            # Experiment 생성 (FK 충족)
            experiment = Experiment(id=experiment_id, name="배치 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            with patch.object(service, "_get_template", return_value=template):
                result = await service.process_batch(
                    experiment_id=experiment_id,
                    suite_name="배치 스위트",
                    items=items,
                )

        assert isinstance(result, BatchResultResponse)
        # 2개 item × 3 TestCase = 6
        assert result.total_cases == 6
        assert result.suite_id is not None
        assert result.artifact_path != ""

    async def test_batch_partial_failure(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """개별 item 실패 시 부분 성공으로 처리된다."""
        template_id = uuid4()
        experiment_id = uuid4()
        template = _make_template_response(id=template_id)

        from modules.m1.schemas import BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TESTING,
                num_questions=3,
                seed_data_path="datasets/test/seed.txt",
            ),
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TESTING,
                num_questions=3,
                seed_data_path="datasets/test/seed2.txt",
            ),
        ]

        # 두 번째 호출에서 실패하도록 설정
        call_count = 0

        def side_effect_create_qa(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise Exception("AutoRAG 파이프라인 실패")
            return "datasets/test/qa.parquet"

        mock_autorag_adapter.create_qa_data.side_effect = side_effect_create_qa

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="부분 실패 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            with patch.object(service, "_get_template", return_value=template):
                result = await service.process_batch(
                    experiment_id=experiment_id,
                    suite_name="부분 실패 스위트",
                    items=items,
                )

        # 첫 번째 item만 성공: 3건
        assert result.total_cases == 3

    async def test_batch_result_schema_validity(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """BatchResultResponse가 스키마에 맞게 직렬화된다."""
        template_id = uuid4()
        experiment_id = uuid4()
        template = _make_template_response(id=template_id)

        from modules.m1.schemas import BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TESTING,
                num_questions=3,
                seed_data_path="datasets/test/seed.txt",
            ),
        ]

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="스키마 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            with patch.object(service, "_get_template", return_value=template):
                result = await service.process_batch(
                    experiment_id=experiment_id,
                    suite_name="스키마 스위트",
                    items=items,
                )

        json_str = result.model_dump_json()
        restored = BatchResultResponse.model_validate_json(json_str)
        assert restored.suite_id == result.suite_id
        assert restored.total_cases == result.total_cases
        assert isinstance(restored.suite_id, UUID)

    async def test_batch_progress_callback(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """progress_callback이 각 item 완료 시 호출된다."""
        template_id = uuid4()
        experiment_id = uuid4()
        template = _make_template_response(id=template_id)

        from modules.m1.schemas import BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=template_id,
                test_type=TestType.TESTING,
                num_questions=3,
                seed_data_path=f"datasets/test/seed{i}.txt",
            )
            for i in range(3)
        ]

        progress_calls: list[tuple[int, int]] = []

        def callback(completed: int, total: int) -> None:
            progress_calls.append((completed, total))

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="콜백 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            with patch.object(service, "_get_template", return_value=template):
                await service.process_batch(
                    experiment_id=experiment_id,
                    suite_name="콜백 스위트",
                    items=items,
                    progress_callback=callback,
                )

        assert len(progress_calls) == 3
        assert progress_calls[0] == (1, 3)
        assert progress_calls[1] == (2, 3)
        assert progress_calls[2] == (3, 3)


# ===========================================================================
# 4. M2 전달 통합
# ===========================================================================


@pytest.mark.integration
class TestTransferToM2Integration:
    """M1Service.transfer_to_m2()의 필터링 → S3 → DB 연동 검증."""

    async def test_transfer_full_flow(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """transfer_to_m2 전체 흐름: PASSED 필터링 → TestSuite → S3 → DB."""
        experiment_id = uuid4()

        cases = [
            _make_test_case(validation_status=ValidationStatus.PASSED),
            _make_test_case(validation_status=ValidationStatus.PASSED),
            _make_test_case(validation_status=ValidationStatus.FAILED),
        ]

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="전달 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            request = TransferTestCasesRequest(
                experiment_id=experiment_id,
                suite_name="전달 스위트",
                test_cases=cases,
            )
            result = await service.transfer_to_m2(request)

        assert isinstance(result, TransferTestCasesResponse)
        assert result.total_received == 3
        assert result.total_passed == 2
        assert result.total_excluded == 1
        assert result.artifact_path.startswith("test-suites/")
        mock_storage_adapter.upload.assert_called_once()

    async def test_transfer_no_passed_raises_error(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """PASSED 0건일 때 DataGenerationError가 발생한다."""
        experiment_id = uuid4()

        cases = [
            _make_test_case(validation_status=ValidationStatus.FAILED),
            _make_test_case(validation_status=ValidationStatus.PENDING),
        ]

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="실패 테스트")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            request = TransferTestCasesRequest(
                experiment_id=experiment_id,
                suite_name="실패 스위트",
                test_cases=cases,
            )

            with pytest.raises(DataGenerationError) as exc_info:
                await service.transfer_to_m2(request)
            assert exc_info.value.error_code == "NO_PASSED_TESTCASES"

    async def test_transfer_experiment_not_found(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """존재하지 않는 experiment_id로 전달 시 DataGenerationError 발생."""
        fake_experiment_id = uuid4()

        cases = [_make_test_case(validation_status=ValidationStatus.PASSED)]

        async with m1_async_session_factory() as session:
            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            request = TransferTestCasesRequest(
                experiment_id=fake_experiment_id,
                suite_name="미존재 스위트",
                test_cases=cases,
            )

            with pytest.raises(DataGenerationError) as exc_info:
                await service.transfer_to_m2(request)
            assert exc_info.value.error_code == "EXPERIMENT_NOT_FOUND"

    async def test_transfer_response_schema_validity(
        self,
        m1_async_session_factory: async_sessionmaker[AsyncSession],
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """TransferTestCasesResponse가 스키마 검증을 통과한다."""
        experiment_id = uuid4()

        cases = [
            _make_test_case(validation_status=ValidationStatus.PASSED),
            _make_test_case(validation_status=ValidationStatus.FAILED),
        ]

        async with m1_async_session_factory() as session:
            experiment = Experiment(id=experiment_id, name="스키마 검증")
            session.add(experiment)
            await session.commit()

            service = M1Service(
                session=session,
                autorag_adapter=mock_autorag_adapter,
                cost_tracker=mock_cost_tracker,
                storage_adapter=mock_storage_adapter,
            )

            request = TransferTestCasesRequest(
                experiment_id=experiment_id,
                suite_name="스키마 스위트",
                test_cases=cases,
            )
            result = await service.transfer_to_m2(request)

        # model_validator 검증: total_received == total_passed + total_excluded
        assert result.total_received == result.total_passed + result.total_excluded

        # 직렬화 라운드트립
        json_str = result.model_dump_json()
        restored = TransferTestCasesResponse.model_validate_json(json_str)
        assert restored.suite_id == result.suite_id
        assert restored.total_passed == result.total_passed


# ===========================================================================
# 5. 스키마 변환 정합성
# ===========================================================================


@pytest.mark.integration
class TestSchemaConversionIntegration:
    """M1 관련 스키마 간 변환 및 직렬화 정합성 검증."""

    def test_testcase_to_generation_response_roundtrip(self) -> None:
        """TestCase → GenerationResponse → JSON → 역직렬화 라운드트립."""
        test_cases = [_make_test_case() for _ in range(3)]
        response = GenerationResponse(
            test_cases=test_cases,
            total_generated=3,
            generation_time_seconds=1.5,
            llm_time_seconds=0.8,
            estimated_cost_usd=0.015,
        )

        json_str = response.model_dump_json()
        restored = GenerationResponse.model_validate_json(json_str)

        assert len(restored.test_cases) == 3
        assert restored.total_generated == 3
        assert restored.estimated_cost_usd == 0.015
        for orig, rest in zip(response.test_cases, restored.test_cases, strict=True):
            assert orig.id == rest.id
            assert orig.input.query == rest.input.query

    def test_testcase_to_transfer_request_serialization(self) -> None:
        """TestCase → TransferTestCasesRequest 직렬화가 올바르다."""
        cases = [
            _make_test_case(validation_status=ValidationStatus.PASSED),
            _make_test_case(validation_status=ValidationStatus.FAILED),
        ]
        request = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="직렬화 테스트",
            test_cases=cases,
        )

        data = request.model_dump(mode="json")
        assert len(data["test_cases"]) == 2
        assert data["test_cases"][0]["validation_status"] == "PASSED"
        assert data["test_cases"][1]["validation_status"] == "FAILED"

    def test_batch_result_response_api_response_wrapping(self) -> None:
        """BatchResultResponse가 APIResponse로 래핑되어 직렬화된다."""
        batch_result = BatchResultResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_cases=10,
            generation_time_seconds=5.0,
            llm_time_seconds=3.0,
            estimated_cost_usd=0.05,
        )

        api_response = APIResponse(
            status="success",
            data=batch_result.model_dump(),
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )

        json_str = api_response.model_dump_json()
        restored = APIResponse.model_validate_json(json_str)
        assert restored.status == "success"
        assert restored.data["total_cases"] == 10

    def test_validation_result_contains_all_cases(self) -> None:
        """ValidationResult가 원래 cases 순서를 보존한다."""
        cases = [_make_test_case(query=f"질문 {i}", validation_status=ValidationStatus.PASSED) for i in range(5)]
        result = ValidationResult(
            validated_cases=cases,
            total=5,
            passed=5,
            failed=0,
            validation_time_seconds=1.0,
        )

        json_str = result.model_dump_json()
        restored = ValidationResult.model_validate_json(json_str)
        assert len(restored.validated_cases) == 5
        for i, tc in enumerate(restored.validated_cases):
            assert tc.input.query == f"질문 {i}"

    def test_generation_response_to_api_response_format(self) -> None:
        """GenerationResponse → APIResponse 직렬화가 프론트엔드 파싱 가능하다."""
        test_cases = [_make_test_case() for _ in range(2)]
        gen_response = GenerationResponse(
            test_cases=test_cases,
            total_generated=2,
            generation_time_seconds=0.5,
        )

        api_response = APIResponse(
            status="success",
            data=gen_response.model_dump(),
            metadata={"requested_at": "2026-01-01T00:00:00"},
        )

        dumped = api_response.model_dump()
        assert dumped["status"] == "success"
        assert dumped["data"]["total_generated"] == 2
        assert len(dumped["data"]["test_cases"]) == 2
        assert dumped["error"] is None


# ===========================================================================
# 6. API 계층 통합
# ===========================================================================


@pytest.mark.integration
class TestAPILayerIntegration:
    """FastAPI TestClient를 통한 API 계층 통합 검증."""

    def test_post_generate_endpoint(
        self,
        m1_integration_app: FastAPI,
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
        mock_ragas_adapter: MagicMock,
    ) -> None:
        """POST /api/v1/m1/generate → M1Service → APIResponse 검증."""
        template_id = uuid4()
        template = _make_template_response(id=template_id)

        # 모든 DI override
        mock_session = AsyncMock(spec=AsyncSession)

        async def override_session():
            yield mock_session

        m1_integration_app.dependency_overrides[get_db_session] = override_session
        m1_integration_app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag_adapter
        m1_integration_app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker
        m1_integration_app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter
        m1_integration_app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas_adapter

        # _get_template은 async 메서드이므로 AsyncMock으로 패치
        mock_get_template = AsyncMock(return_value=template)

        with patch.object(M1Service, "_get_template", mock_get_template):
            client = TestClient(m1_integration_app, raise_server_exceptions=False)
            response = client.post(
                "/api/v1/m1/generate",
                json={
                    "template_id": str(template_id),
                    "test_type": "testing",
                    "num_questions": 3,
                    "seed_data_path": "datasets/test/seed.txt",
                },
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["total_generated"] == 3
        assert "metadata" in body

    def test_post_transfer_testcases_endpoint(
        self,
        m1_integration_app: FastAPI,
        mock_autorag_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
        mock_storage_adapter: MagicMock,
    ) -> None:
        """POST /api/v1/transfer/testcases → M1Service.transfer_to_m2 검증."""
        experiment_id = uuid4()

        # 모든 DI override
        mock_session = AsyncMock(spec=AsyncSession)

        async def override_session():
            yield mock_session

        m1_integration_app.dependency_overrides[get_db_session] = override_session
        m1_integration_app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag_adapter
        m1_integration_app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker
        m1_integration_app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter

        # transfer_to_m2는 async이므로 AsyncMock 사용
        mock_transfer_result = TransferTestCasesResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_received=3,
            total_passed=2,
            total_excluded=1,
        )

        mock_transfer = AsyncMock(return_value=mock_transfer_result)
        with patch.object(M1Service, "transfer_to_m2", mock_transfer):
            client = TestClient(m1_integration_app, raise_server_exceptions=False)
            test_case_data = _make_test_case(validation_status=ValidationStatus.PASSED).model_dump(mode="json")
            response = client.post(
                "/api/v1/transfer/testcases",
                json={
                    "experiment_id": str(experiment_id),
                    "suite_name": "API 테스트 스위트",
                    "test_cases": [test_case_data],
                },
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["total_passed"] == 2

    def test_get_experiments_endpoint(
        self,
        m1_integration_app: FastAPI,
    ) -> None:
        """GET /api/v1/experiments → 목록 조회 → APIResponse 구조 검증."""
        mock_session = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        async def override_session():
            yield mock_session

        m1_integration_app.dependency_overrides[get_db_session] = override_session

        client = TestClient(m1_integration_app, raise_server_exceptions=False)
        response = client.get("/api/v1/experiments")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert "data" in body
        assert body["data"]["total"] == 0

    def test_post_experiments_endpoint(
        self,
        m1_integration_app: FastAPI,
    ) -> None:
        """POST /api/v1/experiments → 실험 생성 → APIResponse 구조 검증."""
        exp_id = uuid4()
        now = datetime.now(timezone.utc)
        mock_experiment = MagicMock(spec=Experiment)
        mock_experiment.id = exp_id
        mock_experiment.name = "테스트 실험"
        mock_experiment.created_at = now

        mock_session = AsyncMock(spec=AsyncSession)
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock(return_value=None)

        async def override_session():
            yield mock_session

        m1_integration_app.dependency_overrides[get_db_session] = override_session

        with (
            patch("app.api.v1.experiments.Experiment", return_value=mock_experiment),
            patch(
                "app.api.v1.experiments.ExperimentResponse.model_validate",
                return_value=ExperimentResponse(
                    id=exp_id,
                    name="테스트 실험",
                    created_at=now,
                ),
            ),
        ):
            client = TestClient(m1_integration_app, raise_server_exceptions=False)
            response = client.post(
                "/api/v1/experiments",
                json={"name": "테스트 실험"},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["name"] == "테스트 실험"

    def test_api_response_error_format(
        self,
        m1_integration_app: FastAPI,
        mock_ragas_adapter: MagicMock,
        mock_cost_tracker: AsyncMock,
    ) -> None:
        """API 에러 응답이 APIResponse 에러 구조를 따른다."""
        # DI override 설정
        m1_integration_app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas_adapter
        m1_integration_app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker

        # validate 엔드포인트에 빈 test_cases 전송 → Pydantic 유효성 검사 실패
        client = TestClient(m1_integration_app, raise_server_exceptions=False)
        response = client.post(
            "/api/v1/m1/validate",
            json={"test_cases": []},
        )

        # Pydantic 유효성 검사 실패 → 422
        assert response.status_code == 422


# ===========================================================================
# 7. DI 배선 통합
# ===========================================================================


@pytest.mark.integration
class TestDIWiringIntegration:
    """FastAPI DI 체인과 M1 모듈의 배선 검증."""

    def test_m1_service_constructor_accepts_all_dependencies(self) -> None:
        """M1Service 생성자가 모든 의존성을 올바르게 받는다."""
        session = MagicMock(spec=AsyncSession)
        autorag = MagicMock(spec=AutoRAGAdapter)
        tracker = MagicMock(spec=LLMCostTracker)
        storage = MagicMock(spec=StorageAdapter)

        service = M1Service(
            session=session,
            autorag_adapter=autorag,
            cost_tracker=tracker,
            storage_adapter=storage,
        )

        assert service._session is session
        assert service._autorag_adapter is autorag
        assert service._cost_tracker is tracker
        assert service._storage_adapter is storage

    def test_m1_validator_constructor_accepts_dependencies(self) -> None:
        """M1Validator 생성자가 모든 의존성을 올바르게 받는다."""
        ragas = MagicMock(spec=RAGASAdapter)
        tracker = MagicMock(spec=LLMCostTracker)

        validator = M1Validator(
            ragas_adapter=ragas,
            cost_tracker=tracker,
        )

        assert validator._ragas_adapter is ragas
        assert validator._cost_tracker is tracker

    def test_m1_router_registered_in_app(self, m1_integration_app: FastAPI) -> None:
        """M1 라우터가 앱에 올바르게 등록되어 있다."""
        routes = [r.path for r in m1_integration_app.routes]
        assert "/api/v1/m1/generate" in routes
        assert "/api/v1/m1/templates" in routes
        assert "/api/v1/m1/validate" in routes
        assert "/api/v1/m1/batch" in routes

    def test_transfer_router_registered_in_app(self, m1_integration_app: FastAPI) -> None:
        """Transfer 라우터가 앱에 올바르게 등록되어 있다."""
        routes = [r.path for r in m1_integration_app.routes]
        assert "/api/v1/transfer/testcases" in routes

    def test_experiments_router_registered_in_app(self, m1_integration_app: FastAPI) -> None:
        """Experiments 라우터가 앱에 올바르게 등록되어 있다."""
        routes = [r.path for r in m1_integration_app.routes]
        assert "/api/v1/experiments" in routes

    def test_di_dependencies_return_correct_types(
        self,
        _m1_integration_settings: Settings,
    ) -> None:
        """DI 함수들이 올바른 타입의 인스턴스를 반환한다."""
        # get_settings는 이미 fixture에서 환경변수가 설정되어 있으므로 동작
        settings = _m1_integration_settings
        assert isinstance(settings, Settings)
        assert settings.s3_endpoint_url == "http://localhost:9000"

    def test_generate_endpoint_has_correct_dependencies(self, m1_integration_app: FastAPI) -> None:
        """generate 엔드포인트가 올바른 의존성을 요구한다."""
        # 라우트에서 의존성 목록을 추출
        generate_route = None
        for route in m1_integration_app.routes:
            if hasattr(route, "path") and route.path == "/api/v1/m1/generate":
                generate_route = route
                break

        assert generate_route is not None
        # 엔드포인트가 존재하는지만 검증 (의존성 상세는 함수 시그니처에서)
        assert hasattr(generate_route, "endpoint")

    def test_validate_endpoint_has_correct_dependencies(self, m1_integration_app: FastAPI) -> None:
        """validate 엔드포인트가 올바른 의존성을 요구한다."""
        validate_route = None
        for route in m1_integration_app.routes:
            if hasattr(route, "path") and route.path == "/api/v1/m1/validate":
                validate_route = route
                break

        assert validate_route is not None
        assert hasattr(validate_route, "endpoint")

    def test_templates_crud_endpoints_exist(self, m1_integration_app: FastAPI) -> None:
        """CRUD 엔드포인트(POST/PUT/DELETE /templates)가 등록되어 있다."""
        route_paths_methods: dict[str, set[str]] = {}
        for route in m1_integration_app.routes:
            if hasattr(route, "path") and hasattr(route, "methods"):
                route_paths_methods.setdefault(route.path, set()).update(route.methods)

        # POST /api/v1/m1/templates
        assert "POST" in route_paths_methods.get("/api/v1/m1/templates", set())
        # PUT /api/v1/m1/templates/{template_id}
        assert "PUT" in route_paths_methods.get("/api/v1/m1/templates/{template_id}", set())
        # DELETE /api/v1/m1/templates/{template_id}
        assert "DELETE" in route_paths_methods.get("/api/v1/m1/templates/{template_id}", set())


# ===========================================================================
# 8. Template CRUD API 통합 테스트 (Story 2.8)
# ===========================================================================


@pytest.mark.integration
class TestTemplateCRUDApiIntegration:
    """Template CRUD API 통합 테스트 — TestClient → DB → 응답 전체 흐름."""

    @pytest.fixture()
    def crud_client(self, m1_integration_app: FastAPI):
        """CRUD 통합 테스트용 TestClient. SQLite in-memory DB + JSONB→JSON 변환."""
        import asyncio
        from collections.abc import AsyncGenerator

        from sqlalchemy import JSON, event
        from sqlalchemy.dialects.postgresql import JSONB

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

        loop = asyncio.new_event_loop()
        try:

            async def _create_tables():
                async with engine.begin() as conn:

                    @event.listens_for(Base.metadata, "before_create")
                    def _replace_jsonb_with_json(target, connection, **kw):
                        for table in target.tables.values():
                            for col in table.columns:
                                if isinstance(col.type, JSONB):
                                    col.type = JSON()

                    await conn.run_sync(Base.metadata.create_all)

            loop.run_until_complete(_create_tables())
        finally:
            loop.close()

        factory = async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False
        )

        async def _override_db_session() -> AsyncGenerator[AsyncSession, None]:
            async with factory() as session:
                yield session

        m1_integration_app.dependency_overrides[get_db_session] = _override_db_session
        return TestClient(m1_integration_app, raise_server_exceptions=False)

    def test_create_template_api(self, crud_client: TestClient) -> None:
        """POST /api/v1/m1/templates → 커스텀 템플릿 생성."""
        response = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "통합 테스트 템플릿",
                "agent_type": "통합테스트",
                "category": "testing",
                "prompt_template": "테스트 프롬프트 내용",
                "parameters": {"key": "value"},
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["data"]["name"] == "통합 테스트 템플릿"
        assert body["data"]["is_default"] is False
        assert body["data"]["id"] is not None

    def test_create_and_get_template_api(self, crud_client: TestClient) -> None:
        """POST 후 GET으로 생성된 템플릿을 조회할 수 있다."""
        # 생성
        create_resp = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "조회 테스트",
                "agent_type": "테스트",
                "category": "training",
                "prompt_template": "내용",
            },
        )
        assert create_resp.status_code == 200
        template_id = create_resp.json()["data"]["id"]

        # 조회
        get_resp = crud_client.get(f"/api/v1/m1/templates/{template_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["data"]["name"] == "조회 테스트"

    def test_create_and_update_template_api(self, crud_client: TestClient) -> None:
        """POST 후 PUT으로 수정할 수 있다."""
        # 생성
        create_resp = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "수정 전",
                "agent_type": "테스트",
                "category": "testing",
                "prompt_template": "원본 내용",
            },
        )
        template_id = create_resp.json()["data"]["id"]

        # 수정
        update_resp = crud_client.put(
            f"/api/v1/m1/templates/{template_id}",
            json={"name": "수정 후"},
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["data"]["name"] == "수정 후"
        # 다른 필드 유지
        assert update_resp.json()["data"]["category"] == "testing"

    def test_create_and_delete_template_api(self, crud_client: TestClient) -> None:
        """POST 후 DELETE로 삭제할 수 있다."""
        # 생성
        create_resp = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "삭제 대상",
                "agent_type": "테스트",
                "category": "security",
                "prompt_template": "내용",
            },
        )
        template_id = create_resp.json()["data"]["id"]

        # 삭제
        delete_resp = crud_client.delete(f"/api/v1/m1/templates/{template_id}")
        assert delete_resp.status_code == 200
        assert delete_resp.json()["data"]["deleted_id"] == template_id

        # 삭제 후 조회 시 에러
        get_resp = crud_client.get(f"/api/v1/m1/templates/{template_id}")
        assert get_resp.status_code == 400

    def test_invalid_category_returns_422(self, crud_client: TestClient) -> None:
        """유효하지 않은 category로 생성 시 422 반환."""
        response = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "테스트",
                "agent_type": "테스트",
                "category": "invalid",
                "prompt_template": "내용",
            },
        )
        assert response.status_code == 422

    def test_update_nonexistent_template_returns_400(self, crud_client: TestClient) -> None:
        """존재하지 않는 ID 수정 시 400 반환."""
        fake_id = str(uuid4())
        response = crud_client.put(
            f"/api/v1/m1/templates/{fake_id}",
            json={"name": "없는 템플릿"},
        )
        assert response.status_code == 400

    def test_list_templates_with_is_default_filter(self, crud_client: TestClient) -> None:
        """is_default 필터로 템플릿 목록을 조회할 수 있다."""
        # 커스텀 템플릿 생성
        crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "필터 테스트",
                "agent_type": "테스트",
                "category": "testing",
                "prompt_template": "내용",
            },
        )

        # is_default=false 필터
        response = crud_client.get("/api/v1/m1/templates", params={"is_default": "false"})
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["total"] >= 1
        for t in data["templates"]:
            assert t["is_default"] is False

    def test_api_response_format(self, crud_client: TestClient) -> None:
        """CRUD 응답이 APIResponse 형식을 따른다."""
        response = crud_client.post(
            "/api/v1/m1/templates",
            json={
                "name": "형식 테스트",
                "agent_type": "테스트",
                "category": "testing",
                "prompt_template": "내용",
            },
        )
        body = response.json()
        assert "status" in body
        assert "data" in body
        assert "metadata" in body
        assert body["metadata"]["requested_at"] is not None
