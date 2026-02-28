"""Story 2.3 인수 테스트 — 에러 처리 + LLM 비용 추적 + DI 배선 검증.

AC-3: 에러 처리
AC-4: LLM 비용 추적 및 성능 계측
DI 배선 검증: M1Service 4개 의존성 주입, get_cost_tracker() DI

Tests verify:
  - AC-3: 존재하지 않는 template_id -> DataGenerationError(TEMPLATE_NOT_FOUND)
  - AC-3: AutoRAG 파이프라인 실패 -> DataGenerationError 전파
  - AC-3: Parquet 변환 실패 -> DataGenerationError 전파
  - AC-3: API 엔드포인트에서 에러 시 에러 응답 형식
  - AC-4: LLMCostTracker.track_call 호출 확인 (module="m1", operation="generate")
  - AC-4: 시스템 시간과 LLM 시간 분리 측정
  - AC-4: GenerationResponse에 generation_time_seconds, llm_time_seconds 포함
  - DI: get_cost_tracker() DI 배선
  - DI: M1Service에 4개 의존성 주입
  - DI: API 엔드포인트에서 DI 체인 동작

All tests are GREEN — M1Service, GenerationRequest/Response 구현 완료.
Mock usage: AutoRAGAdapter, LLMCostTracker, AsyncSession, StorageAdapter (외부 서비스만 mock).
Internal modules (TestCase, TemplateService, M1Service, DataGenerationError) use real objects.
"""

import importlib
import inspect
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import ARFBaseError, DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.template import Template
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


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
    ]
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (외부 DB 세션 의존 — mock 허용)."""
    tracker = AsyncMock(spec=LLMCostTracker)
    tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.05)
    return tracker


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (외부 S3 서비스 — mock 허용)."""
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


def _make_generation_request(template_id, **kwargs):
    """GenerationRequest를 생성하는 헬퍼 (실제 스키마 사용)."""
    from modules.m1.schemas import GenerationRequest

    defaults = {
        "template_id": template_id,
        "test_type": "testing",
        "num_questions": 10,
        "seed_data_path": "datasets/test/seed.txt",
    }
    defaults.update(kwargs)
    return GenerationRequest(**defaults)


def _make_m1_service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, template=None):
    """M1Service 인스턴스를 생성하는 헬퍼."""
    from modules.m1.service import M1Service

    if template is not None:
        mock_db_session.get.return_value = template
    return M1Service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)


# ==============================================================================
# AC-3: 에러 처리
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ErrorHandling:
    """AC-3: 에러 처리.

    Given: 생성 과정에서 에러가 발생할 때
    When: LLM API 호출 실패 또는 데이터 파싱 오류가 발생하면
    Then: DataGenerationError가 발생하고 사용자에게 명확한 에러 메시지가 표시된다
    """

    @pytest.mark.asyncio
    async def test_ac3_nonexistent_template_id_raises_error(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
    ) -> None:
        """[P0] 존재하지 않는 template_id -> DataGenerationError(TEMPLATE_NOT_FOUND)."""
        mock_db_session.get.return_value = None
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter
        )
        request = _make_generation_request(uuid4())

        with pytest.raises(DataGenerationError) as exc_info:
            await service.generate_test_cases(request)

        assert "TEMPLATE_NOT_FOUND" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_ac3_template_not_found_error_code(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
    ) -> None:
        """[P0] TEMPLATE_NOT_FOUND 에러의 error_code가 올바르다."""
        mock_db_session.get.return_value = None
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter
        )
        request = _make_generation_request(uuid4())

        with pytest.raises(DataGenerationError) as exc_info:
            await service.generate_test_cases(request)

        assert exc_info.value.error_code == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_ac3_autorag_pipeline_failure_propagated(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] AutoRAG 파이프라인 실패 -> DataGenerationError 전파."""
        mock_autorag_adapter.create_qa_data.side_effect = DataGenerationError(
            message="AutoRAG QA 생성 실패",
            error_code="AUTORAG_QA_CREATION_FAILED",
        )
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.generate_test_cases(request)

        assert "AUTORAG" in exc_info.value.error_code

    @pytest.mark.asyncio
    async def test_ac3_parquet_conversion_failure_propagated(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] Parquet 변환 실패 -> DataGenerationError 전파."""
        mock_autorag_adapter.parquet_to_testcases.side_effect = DataGenerationError(
            message="Parquet 변환 실패",
            error_code="AUTORAG_PARQUET_IMPORT_FAILED",
        )
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        with pytest.raises(DataGenerationError) as exc_info:
            await service.generate_test_cases(request)

        assert "PARQUET" in exc_info.value.error_code

    def test_ac3_error_inherits_arf_base_error(self) -> None:
        """[P0] DataGenerationError는 ARFBaseError 하위 클래스이다."""
        assert issubclass(DataGenerationError, ARFBaseError)

    def test_ac3_api_error_response_format(self) -> None:
        """[P1] API 엔드포인트에서 에러 시 에러 응답 형식(status=error, error.code)."""
        from app.dependencies import (
            get_autorag_adapter,
            get_cost_tracker,
            get_db_session,
            get_settings,
            get_storage_adapter,
        )
        from app.main import create_app
        from core.config import Settings

        test_settings = Settings(
            database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
            redis_url="redis://localhost:6379/1",
            s3_endpoint_url="http://localhost:9000",
            s3_access_key="testkey",
            s3_secret_key="testsecret",
            s3_bucket_name="test-bucket",
        )
        app = create_app(settings=test_settings)

        mock_session = AsyncMock()
        mock_session.get.return_value = None  # 템플릿 없음

        async def override_db():
            yield mock_session

        mock_tracker = AsyncMock(spec=LLMCostTracker)
        mock_storage = MagicMock(spec=StorageAdapter)
        mock_storage.download.return_value = b"seed data content"
        mock_storage.default_bucket = "tips-arf2"

        app.dependency_overrides[get_db_session] = override_db
        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_autorag_adapter] = lambda: MagicMock(spec=AutoRAGAdapter)
        app.dependency_overrides[get_cost_tracker] = lambda: mock_tracker
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(uuid4()),
                "test_type": "testing",
                "num_questions": 10,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert "error" in data
        assert data["error"]["code"] == "TEMPLATE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_ac3_tmp_dir_cleaned_on_error(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] 에러 발생 시에도 try/finally로 임시 디렉토리가 정리된다."""
        import tempfile

        mock_autorag_adapter.create_qa_data.side_effect = DataGenerationError(
            message="AutoRAG 실패",
            error_code="AUTORAG_QA_CREATION_FAILED",
        )
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        created_dirs = []
        original_mkdtemp = tempfile.mkdtemp

        def tracking_mkdtemp(*args, **kwargs):
            d = original_mkdtemp(*args, **kwargs)
            created_dirs.append(d)
            return d

        with patch("modules.m1.service.tempfile.mkdtemp", side_effect=tracking_mkdtemp), pytest.raises(DataGenerationError):
            await service.generate_test_cases(request)

        for d in created_dirs:
            assert not Path(d).exists(), f"Temp dir {d} should be cleaned up even on error"


# ==============================================================================
# AC-4: LLM 비용 추적 및 성능 계측
# ==============================================================================


@pytest.mark.acceptance
class TestAC4CostTracking:
    """AC-4: LLM 비용 추적.

    Given: LLM API가 호출될 때
    When: 합성 데이터 생성이 실행되면
    Then: LLMCostTracker를 통해 호출 비용이 기록된다
    """

    @pytest.mark.asyncio
    async def test_ac4_track_call_invoked(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] LLMCostTracker.track_call이 module='m1', operation='generate'로 호출된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        await service.generate_test_cases(request)

        mock_cost_tracker.track_call.assert_called_once()
        call_kwargs = mock_cost_tracker.track_call.call_args
        # keyword arguments 확인
        assert call_kwargs.kwargs.get("module") == "m1" or (call_kwargs[1].get("module") == "m1")
        assert call_kwargs.kwargs.get("operation") == "generate" or (call_kwargs[1].get("operation") == "generate")

    @pytest.mark.asyncio
    async def test_ac4_track_call_includes_provider_model(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] track_call에 provider, model 정보가 포함된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        await service.generate_test_cases(request)

        call_kwargs = mock_cost_tracker.track_call.call_args.kwargs
        assert "provider" in call_kwargs
        assert "model" in call_kwargs
        assert call_kwargs["provider"] is not None
        assert call_kwargs["model"] is not None

    @pytest.mark.asyncio
    async def test_ac4_track_call_includes_estimated_tokens(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] track_call에 추정 input_tokens, output_tokens가 포함된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id, num_questions=10)

        await service.generate_test_cases(request)

        call_kwargs = mock_cost_tracker.track_call.call_args.kwargs
        assert "input_tokens" in call_kwargs
        assert "output_tokens" in call_kwargs
        # 10 questions * 200 input tokens per QA = 2000
        assert call_kwargs["input_tokens"] == 2000
        # 10 questions * 300 output tokens per QA = 3000
        assert call_kwargs["output_tokens"] == 3000


@pytest.mark.acceptance
class TestAC4PerformanceMeasurement:
    """AC-4: 시스템 처리 시간과 LLM API 호출 시간 분리 측정.

    Given: M1Service.generate_test_cases가 실행될 때
    When: measure_time으로 이중 타이머를 사용하면
    Then: 시스템 시간과 LLM 시간이 분리 측정된다
    """

    @pytest.mark.asyncio
    async def test_ac4_system_time_and_llm_time_separated(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] generation_time_seconds에 시스템 시간, llm_time_seconds에 LLM 시간이 기록된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        assert result.generation_time_seconds is not None
        assert result.llm_time_seconds is not None
        assert isinstance(result.generation_time_seconds, float)
        assert isinstance(result.llm_time_seconds, float)
        assert result.generation_time_seconds >= 0
        assert result.llm_time_seconds >= 0

    @pytest.mark.asyncio
    async def test_ac4_generation_response_contains_time_fields(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] GenerationResponse에 generation_time_seconds, llm_time_seconds가 포함된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        from modules.m1.schemas import GenerationResponse

        assert isinstance(result, GenerationResponse)
        # 필드가 존재하고 값이 설정됨
        assert hasattr(result, "generation_time_seconds")
        assert hasattr(result, "llm_time_seconds")

    @pytest.mark.asyncio
    async def test_ac4_generation_response_contains_estimated_cost(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] GenerationResponse에 estimated_cost_usd가 포함된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        assert hasattr(result, "estimated_cost_usd")
        assert result.estimated_cost_usd == 0.05  # mock에서 설정한 값


# ==============================================================================
# DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDICostTrackerWiring:
    """DI 배선: get_cost_tracker() DI 함수 검증.

    Given: app/dependencies.py에 DI 함수가 정의될 때
    When: get_cost_tracker()를 호출하면
    Then: LLMCostTracker 인스턴스를 반환한다
    """

    def test_di_get_cost_tracker_exists(self) -> None:
        """[P1] app/dependencies.py에 get_cost_tracker 함수가 존재한다."""
        source_file = PROJECT_ROOT / "app" / "dependencies.py"
        content = source_file.read_text()
        assert "get_cost_tracker" in content, "dependencies.py must define get_cost_tracker"

    def test_di_get_cost_tracker_importable(self) -> None:
        """[P1] app.dependencies에서 get_cost_tracker를 import할 수 있다."""
        from app.dependencies import get_cost_tracker

        assert get_cost_tracker is not None

    def test_di_get_cost_tracker_returns_llm_cost_tracker(self) -> None:
        """[P1] get_cost_tracker()가 LLMCostTracker 인스턴스를 반환한다."""
        import core.database

        importlib.reload(core.database)
        from core.database import init_db

        init_db("sqlite+aiosqlite:///:memory:")

        from app.dependencies import get_cost_tracker, get_settings

        get_settings.cache_clear()
        get_cost_tracker.cache_clear()

        import os

        os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
        os.environ.setdefault("S3_ACCESS_KEY", "testkey")
        os.environ.setdefault("S3_SECRET_KEY", "testsecret")

        tracker = get_cost_tracker()
        assert isinstance(tracker, LLMCostTracker)

        get_settings.cache_clear()
        get_cost_tracker.cache_clear()

    def test_di_get_cost_tracker_is_cached(self) -> None:
        """[P1] get_cost_tracker()에 @lru_cache가 적용되어 있다 (싱글턴)."""
        from app.dependencies import get_cost_tracker

        assert hasattr(get_cost_tracker, "cache_clear")


@pytest.mark.acceptance
class TestDIM1ServiceWiring:
    """DI 배선: M1Service 4개 의존성 주입 검증.

    Given: M1Service 클래스가 정의될 때
    When: 생성자에 4개 의존성을 주입하면
    Then: 올바르게 초기화된다
    """

    def test_di_m1_service_constructor_4_deps(self) -> None:
        """[P1] M1Service 생성자가 session, autorag_adapter, cost_tracker, storage_adapter를 받는다."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.__init__)
        params = [p for p in sig.parameters if p != "self"]
        assert len(params) == 4
        assert "session" in params
        assert "autorag_adapter" in params
        assert "cost_tracker" in params
        assert "storage_adapter" in params

    def test_di_m1_service_stores_dependencies(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
    ) -> None:
        """[P1] M1Service 인스턴스에 4개 의존성이 저장된다."""
        from modules.m1.service import M1Service

        service = M1Service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)
        assert service._session is mock_db_session
        assert service._autorag_adapter is mock_autorag_adapter
        assert service._cost_tracker is mock_cost_tracker
        assert service._storage_adapter is mock_storage_adapter

    def test_di_api_endpoint_assembles_m1_service(self) -> None:
        """[P1] API 엔드포인트에서 Depends를 통해 M1Service 의존성이 조립된다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        # M1Service가 API에서 사용되는지 확인
        assert "M1Service" in content
        # 4개 DI 의존성이 Depends로 주입되는지 확인
        assert "get_db_session" in content
        assert "get_autorag_adapter" in content
        assert "get_cost_tracker" in content
        assert "get_storage_adapter" in content

    def test_di_m1_service_exported_from_init(self) -> None:
        """[P1] modules/m1/__init__.py에서 M1Service가 re-export된다."""
        from modules.m1 import M1Service

        assert M1Service is not None
        assert inspect.isclass(M1Service)

    def test_di_m1_init_file_has_m1_service_import(self) -> None:
        """[P1] modules/m1/__init__.py에 M1Service import가 있다."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "__init__.py"
        content = source_file.read_text()
        assert "M1Service" in content, "modules/m1/__init__.py must export M1Service"
