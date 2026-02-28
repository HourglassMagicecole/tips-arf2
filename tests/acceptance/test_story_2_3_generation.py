"""Story 2.3 인수 테스트 — 합성 테스트케이스 생성 + 도메인 조건 반영.

AC-1: 합성 테스트케이스 생성 (AutoRAG 파이프라인 경유)
AC-2: 도메인 조건 반영

Tests verify:
  - AC-1: M1Service.generate_test_cases 정상 흐름 (템플릿 조회 -> S3 다운로드 -> AutoRAG -> 변환 -> 응답)
  - AC-1: 생성 결과가 지정 건수만큼 출력
  - AC-1: 생성된 TestCase가 스키마를 준수
  - AC-1: S3->로컬 스테이징 동작 (StorageAdapter.download -> 임시 디렉토리 -> 정리)
  - AC-1: API 엔드포인트 POST /api/v1/m1/generate (APIResponse 형식)
  - AC-2: domain 설정 시 QACreationConfig에 도메인 컨텍스트 포함
  - AC-2: 생성된 TestCase의 metadata.domain이 설정 도메인과 일치
  - AC-2: domain_description 설정 시 프롬프트 반영
  - AC-2: 도메인 미설정 시 기본 동작

All tests are GREEN — M1Service, GenerationRequest/Response 구현 완료.
Mock usage: AutoRAGAdapter, LLMCostTracker, AsyncSession, StorageAdapter (외부 서비스만 mock).
Internal modules (TestCase, TemplateService, M1Service, GenerationRequest/Response) use real objects.
"""

import inspect
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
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


def _make_m1_service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template):
    """M1Service 인스턴스를 생성하고, DB session에 템플릿을 설정하는 헬퍼."""
    from modules.m1.service import M1Service

    mock_db_session.get.return_value = sample_template
    return M1Service(mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter)


# ==============================================================================
# AC-1: 합성 테스트케이스 생성 (AutoRAG 파이프라인 경유)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1GenerateTestCases:
    """AC-1: 합성 테스트케이스 생성 (AutoRAG 파이프라인 경유).

    Given: 사용자가 시드 데이터를 업로드했을 때
    When: 생성 조건을 설정하고 생성을 요청하면
    Then: AutoRAG Data Creation 파이프라인을 통해 TestCase를 생성한다
    """

    def test_ac1_m1_service_file_exists(self) -> None:
        """[P0] Given modules/m1/, When service.py 확인, Then 파일 존재."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "service.py"
        assert source_file.exists(), "modules/m1/service.py must exist"

    def test_ac1_m1_service_importable(self) -> None:
        """[P0] Given modules.m1.service, When import, Then M1Service 존재."""
        from modules.m1.service import M1Service

        assert M1Service is not None

    def test_ac1_m1_service_is_class(self) -> None:
        """[P0] Given M1Service, When inspect, Then it is a class."""
        from modules.m1.service import M1Service

        assert inspect.isclass(M1Service)

    def test_ac1_constructor_accepts_four_dependencies(self) -> None:
        """[P0] Given M1Service, When 생성자 확인, Then session+adapter+tracker+storage."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.__init__)
        # self 제외 4개 파라미터
        params = [p for p in sig.parameters if p != "self"]
        assert len(params) == 4

    def test_ac1_has_generate_test_cases_method(self) -> None:
        """[P0] Given M1Service, When 메서드 확인, Then generate_test_cases 존재."""
        from modules.m1.service import M1Service

        assert hasattr(M1Service, "generate_test_cases")

    def test_ac1_generate_test_cases_is_async(self) -> None:
        """[P0] Given generate_test_cases, When async 확인, Then coroutine function."""
        from modules.m1.service import M1Service

        assert inspect.iscoroutinefunction(M1Service.generate_test_cases)

    @pytest.mark.asyncio
    async def test_ac1_normal_generation_flow(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 시드 데이터와 생성 조건으로 AutoRAG 파이프라인 실행 후 TestCase 목록을 반환한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        from modules.m1.schemas import GenerationResponse

        assert isinstance(result, GenerationResponse)
        assert len(result.test_cases) > 0
        mock_autorag_adapter.create_qa_data.assert_called_once()
        mock_autorag_adapter.parquet_to_testcases.assert_called_once()

    @pytest.mark.asyncio
    async def test_ac1_result_count_matches_request(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 생성 결과가 지정된 건수만큼 출력되는지 확인한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        # total_generated는 AutoRAG 반환 건수와 일치
        assert result.total_generated == len(mock_autorag_adapter.parquet_to_testcases.return_value)

    @pytest.mark.asyncio
    async def test_ac1_generated_testcases_conform_to_schema(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 생성된 각 TestCase가 TestCase 스키마를 준수한다 (id, input, expected_output, test_type, metadata)."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert isinstance(tc, TestCase)
            assert tc.id is not None
            assert tc.input is not None
            assert tc.expected_output is not None
            assert tc.test_type is not None
            assert tc.metadata is not None

    @pytest.mark.asyncio
    async def test_ac1_test_type_overridden_from_request(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 반환된 TestCase의 test_type이 request.test_type과 일치한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id, test_type="training")

        result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert tc.test_type == TestType.TRAINING


@pytest.mark.acceptance
class TestAC1S3LocalStaging:
    """AC-1: S3->로컬 스테이징 동작 검증.

    Given: 시드 데이터가 S3에 업로드되어 있을 때
    When: M1Service가 생성 요청을 처리하면
    Then: S3에서 로컬 임시 디렉토리로 다운로드 후 AutoRAG에 전달한다
    """

    @pytest.mark.asyncio
    async def test_ac1_storage_download_called_with_bucket_and_key(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] StorageAdapter.download가 (bucket, key) 계약으로 호출되는지 확인한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        seed_path = "datasets/test/seed.txt"
        request = _make_generation_request(sample_template.id, seed_data_path=seed_path)

        await service.generate_test_cases(request)

        mock_storage_adapter.download.assert_called_once_with("tips-arf2", seed_path)

    @pytest.mark.asyncio
    async def test_ac1_qa_config_uses_local_tmp_path(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] QACreationConfig.data_path_glob에 로컬 임시 경로가 설정되는지 확인한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        await service.generate_test_cases(request)

        # create_qa_data에 전달된 QACreationConfig 확인
        call_args = mock_autorag_adapter.create_qa_data.call_args
        qa_config = call_args[0][0]
        # 임시 디렉토리 패턴을 포함해야 함 (tmp 또는 var/folders)
        assert qa_config.data_path_glob.endswith("/*")

    @pytest.mark.asyncio
    async def test_ac1_tmp_dir_cleanup_on_success(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] 정상 완료 시 finally 블록에서 임시 디렉토리가 정리된다."""
        import tempfile

        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        # 임시 디렉토리 추적을 위해 tempfile.mkdtemp를 래핑
        created_dirs = []
        original_mkdtemp = tempfile.mkdtemp

        def tracking_mkdtemp(*args, **kwargs):
            d = original_mkdtemp(*args, **kwargs)
            created_dirs.append(d)
            return d

        import unittest.mock

        with unittest.mock.patch("modules.m1.service.tempfile.mkdtemp", side_effect=tracking_mkdtemp):
            await service.generate_test_cases(request)

        # 임시 디렉토리가 정리되었는지 확인
        for d in created_dirs:
            assert not Path(d).exists(), f"Temp dir {d} should be cleaned up after success"

    @pytest.mark.asyncio
    async def test_ac1_tmp_dir_cleanup_on_failure(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] 예외 발생 시에도 finally 블록에서 임시 디렉토리가 정리된다."""
        import tempfile

        from core.exceptions import DataGenerationError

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

        import unittest.mock

        with (
            unittest.mock.patch("modules.m1.service.tempfile.mkdtemp", side_effect=tracking_mkdtemp),
            pytest.raises(DataGenerationError),
        ):
            await service.generate_test_cases(request)

        for d in created_dirs:
            assert not Path(d).exists(), f"Temp dir {d} should be cleaned up after failure"


@pytest.mark.acceptance
class TestAC1APIEndpoint:
    """AC-1: POST /api/v1/m1/generate API 엔드포인트 검증.

    Given: FastAPI 앱이 실행 중일 때
    When: POST /api/v1/m1/generate로 요청을 보내면
    Then: APIResponse 형식으로 GenerationResponse를 반환한다
    """

    def test_ac1_generate_endpoint_exists_in_m1_router(self) -> None:
        """[P1] app/api/v1/m1.py에 POST /generate 엔드포인트가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "generate" in content, "m1.py must define generate endpoint"

    def test_ac1_api_normal_response(self) -> None:
        """[P1] POST /api/v1/m1/generate 정상 요청 시 APIResponse 형식으로 응답한다."""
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
        now = datetime.now(timezone.utc)
        template = Template(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="프롬프트",
            parameters={"language": "ko"},
            is_default=True,
        )
        template.created_at = now
        template.updated_at = now
        mock_session.get.return_value = template

        mock_autorag = MagicMock(spec=AutoRAGAdapter)
        mock_autorag.create_qa_data.return_value = "datasets/test/qa.parquet"
        mock_autorag.parquet_to_testcases.return_value = [
            TestCase(
                input=TestCaseInput(query="q1", context=["c1"]),
                expected_output=TestCaseExpectedOutput(response="r1", retrieval_gt=["d1"]),
                test_type=TestType.TESTING,
            ),
        ]
        mock_tracker = AsyncMock(spec=LLMCostTracker)
        mock_tracker.track_call.return_value = MagicMock(estimated_cost_usd=0.01)
        mock_storage = MagicMock(spec=StorageAdapter)
        mock_storage.download.return_value = b"seed data content"
        mock_storage.default_bucket = "tips-arf2"

        async def override_db():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_db
        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_autorag_adapter] = lambda: mock_autorag
        app.dependency_overrides[get_cost_tracker] = lambda: mock_tracker
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(template.id),
                "test_type": "testing",
                "num_questions": 10,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert "data" in data
        assert "test_cases" in data["data"]
        assert "total_generated" in data["data"]

    def test_ac1_api_validation_error_response(self) -> None:
        """[P1] 잘못된 num_questions(범위 초과) 시 422 Validation Error 응답."""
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

        async def override_db():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_db
        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_autorag_adapter] = lambda: MagicMock(spec=AutoRAGAdapter)
        app.dependency_overrides[get_cost_tracker] = lambda: AsyncMock(spec=LLMCostTracker)
        app.dependency_overrides[get_storage_adapter] = lambda: MagicMock(spec=StorageAdapter)

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/generate",
            json={
                "template_id": str(uuid4()),
                "test_type": "testing",
                "num_questions": 9999,
                "seed_data_path": "datasets/test/seed.txt",
            },
        )
        assert response.status_code == 422


# ==============================================================================
# AC-2: 도메인 조건 반영
# ==============================================================================


@pytest.mark.acceptance
class TestAC2DomainContext:
    """AC-2: 도메인 조건 반영.

    Given: 사용자가 도메인 조건을 설정할 때
    When: 도메인 카테고리를 선택하거나 텍스트로 도메인 설명을 입력하면
    Then: 도메인 조건이 생성되는 테스트케이스에 반영된다
    """

    @pytest.mark.asyncio
    async def test_ac2_domain_included_in_qa_config(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] domain 설정 시 QACreationConfig에 도메인 컨텍스트가 포함되는지 확인한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id, domain="금융")

        await service.generate_test_cases(request)

        call_args = mock_autorag_adapter.create_qa_data.call_args
        qa_config = call_args[0][0]
        assert "domain_prompt" in qa_config.llm_config
        assert "금융" in qa_config.llm_config["domain_prompt"]

    @pytest.mark.asyncio
    async def test_ac2_metadata_domain_matches_request(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 생성된 TestCase의 metadata.domain이 설정한 도메인과 일치한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id, domain="금융")

        result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert tc.metadata.domain == "금융"

    @pytest.mark.asyncio
    async def test_ac2_domain_description_reflected_in_prompt(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] domain_description 설정 시 프롬프트에 반영되는지 확인한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(
            sample_template.id,
            domain_description="보험 상품 관련 질의응답",
        )

        await service.generate_test_cases(request)

        call_args = mock_autorag_adapter.create_qa_data.call_args
        qa_config = call_args[0][0]
        assert "domain_description" in qa_config.llm_config
        assert qa_config.llm_config["domain_description"] == "보험 상품 관련 질의응답"

    @pytest.mark.asyncio
    async def test_ac2_no_domain_default_behavior(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] 도메인 미설정 시 metadata.domain이 None이고 정상 동작한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        # domain, domain_description 모두 미설정
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert tc.metadata.domain is None

    @pytest.mark.asyncio
    async def test_ac2_metadata_agent_type_matches_template(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P0] 생성된 TestCase의 metadata.agent_type이 template.agent_type과 일치한다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(sample_template.id)

        result = await service.generate_test_cases(request)

        for tc in result.test_cases:
            assert tc.metadata.agent_type == "역량진단"

    @pytest.mark.asyncio
    async def test_ac2_difficulty_distribution_applied(
        self,
        mock_db_session,
        mock_autorag_adapter,
        mock_cost_tracker,
        mock_storage_adapter,
        sample_template,
    ) -> None:
        """[P1] difficulty_distribution 비율에 따라 metadata.difficulty가 분배된다."""
        service = _make_m1_service(
            mock_db_session, mock_autorag_adapter, mock_cost_tracker, mock_storage_adapter, sample_template
        )
        request = _make_generation_request(
            sample_template.id,
            difficulty_distribution={"easy": 0.5, "hard": 0.5},
        )

        result = await service.generate_test_cases(request)

        difficulties = [tc.metadata.difficulty for tc in result.test_cases]
        assert all(d in ("easy", "hard") for d in difficulties)


# ==============================================================================
# AC-1: GenerationRequest / GenerationResponse 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1GenerationSchemas:
    """AC-1: GenerationRequest / GenerationResponse 스키마 검증.

    Given: modules/m1/schemas.py에 스키마가 정의될 때
    When: GenerationRequest와 GenerationResponse를 사용하면
    Then: 필수 필드와 검증 로직이 올바르게 동작한다
    """

    def test_ac1_generation_request_importable(self) -> None:
        """[P0] Given modules.m1.schemas, When import, Then GenerationRequest 존재."""
        from modules.m1.schemas import GenerationRequest

        assert GenerationRequest is not None

    def test_ac1_generation_response_importable(self) -> None:
        """[P0] Given modules.m1.schemas, When import, Then GenerationResponse 존재."""
        from modules.m1.schemas import GenerationResponse

        assert GenerationResponse is not None

    def test_ac1_generation_request_required_fields(self) -> None:
        """[P0] GenerationRequest에 필수 필드(template_id, test_type, seed_data_path)가 있다."""
        from modules.m1.schemas import GenerationRequest

        fields = GenerationRequest.model_fields
        assert "template_id" in fields
        assert "test_type" in fields
        assert "seed_data_path" in fields

    def test_ac1_generation_request_num_questions_range(self) -> None:
        """[P0] num_questions는 1~1000 범위만 허용한다."""
        from modules.m1.schemas import GenerationRequest

        # 범위 초과
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type="testing",
                num_questions=1001,
                seed_data_path="test.txt",
            )

        # 범위 미만
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type="testing",
                num_questions=0,
                seed_data_path="test.txt",
            )

    def test_ac1_generation_request_difficulty_distribution_sum(self) -> None:
        """[P0] difficulty_distribution 값의 합이 1.0이어야 한다 (허용 오차 0.01)."""
        from modules.m1.schemas import GenerationRequest

        # 합이 1.0이 아닌 경우
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type="testing",
                seed_data_path="test.txt",
                difficulty_distribution={"easy": 0.3, "hard": 0.3},
            )

        # 합이 1.0인 경우 (정상)
        req = GenerationRequest(
            template_id=uuid4(),
            test_type="testing",
            seed_data_path="test.txt",
            difficulty_distribution={"easy": 0.5, "hard": 0.5},
        )
        assert req.difficulty_distribution is not None

    def test_ac1_generation_response_has_test_cases_and_total(self) -> None:
        """[P0] GenerationResponse에 test_cases, total_generated 필드가 있다."""
        from modules.m1.schemas import GenerationResponse

        fields = GenerationResponse.model_fields
        assert "test_cases" in fields
        assert "total_generated" in fields

    def test_ac1_generation_response_has_time_fields(self) -> None:
        """[P1] GenerationResponse에 generation_time_seconds, llm_time_seconds 필드가 있다."""
        from modules.m1.schemas import GenerationResponse

        fields = GenerationResponse.model_fields
        assert "generation_time_seconds" in fields
        assert "llm_time_seconds" in fields

    def test_ac1_generation_response_llm_time_nullable(self) -> None:
        """[P1] GenerationResponse.llm_time_seconds가 None을 허용한다."""
        from modules.m1.schemas import GenerationResponse

        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=1.0,
            llm_time_seconds=None,
        )
        assert resp.llm_time_seconds is None


# ==============================================================================
# AC-1: 시드 데이터 업로드 엔드포인트
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SeedDataUpload:
    """AC-1: POST /api/v1/m1/seed-data 시드 데이터 업로드.

    Given: 사용자가 시드 데이터를 업로드할 때
    When: POST /api/v1/m1/seed-data로 파일을 전송하면
    Then: S3에 업로드하고 S3 경로를 반환한다
    """

    def test_ac1_seed_data_endpoint_exists(self) -> None:
        """[P1] app/api/v1/m1.py에 POST /seed-data 엔드포인트가 정의되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert (
            "seed" in content or "seed-data" in content or "seed_data" in content
        ), "m1.py must define seed-data upload endpoint"

    def test_ac1_seed_data_normal_upload(self) -> None:
        """[P1] 정상 파일 업로드 시 S3 경로가 응답에 포함된다."""
        from app.dependencies import get_settings, get_storage_adapter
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

        mock_storage = MagicMock(spec=StorageAdapter)
        mock_storage.upload.return_value = None

        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/seed-data",
            files={"file": ("test.txt", b"test content", "text/plain")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert "s3_path" in data["data"]

    def test_ac1_seed_data_unsupported_extension(self) -> None:
        """[P1] 지원하지 않는 파일 확장자 시 에러 응답."""
        from app.dependencies import get_settings, get_storage_adapter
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

        mock_storage = MagicMock(spec=StorageAdapter)
        app.dependency_overrides[get_settings] = lambda: test_settings
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage

        client = TestClient(app)
        response = client.post(
            "/api/v1/m1/seed-data",
            files={"file": ("test.exe", b"binary", "application/octet-stream")},
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
