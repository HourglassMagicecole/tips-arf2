"""Epic 1 내부 모듈 통합 테스트.

Epic 1에서 구현된 코어 인프라 모듈 간의 계층 연동을 검증한다.
개별 모듈의 단위 테스트(tests/unit/)나 기존 통합 테스트(test_app_init.py,
test_error_handlers.py)와 중복되지 않도록 **모듈 간 연동 포인트**에 집중한다.

테스트 대상 통합 포인트:
1. Config → FastAPI 앱 DI 배선 일관성
2. Exceptions → Error Handlers → APIResponse 계층 전파
3. Schemas 직렬화/역직렬화 라운드트립 + 참조 관계
4. Config → Database 세션 연동
5. ORM Models → Schemas 변환
6. LLMCostTracker → DB 세션 (track_call + check_budget 전체 흐름)
7. Performance middleware async/sync 함수 연동
8. DI 배선 통합 (dependencies.py 실제 객체 반환)
"""

import asyncio
import importlib
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.dependencies import get_settings
from app.main import create_app
from core.config import Settings
from core.exceptions import (
    ARFBaseError,
    CostLimitExceededError,
    DataGenerationError,
    ExternalServiceError,
    LLMAPIError,
    StorageError,
    ValidationError,
)
from core.middleware.cost_tracker import LLMCostTracker
from core.middleware.performance import TimerResult, measure_performance, measure_time
from core.models.cost import LLMCostRecord
from core.models.experiment import Experiment
from core.schemas.evaluation_result import (
    EvaluationResult,
    EvaluationSummary,
    MetricScores,
)
from core.schemas.optimization_result import (
    OptimizationResult,
    SuggestedTestCase,
    TrialResult,
    WeakPoint,
)
from core.schemas.pipeline import PipelineConfig, PipelineStage, PipelineStatus
from core.schemas.response import APIResponse, ErrorDetail
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestSuite,
    TestType,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def integration_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """통합 테스트용 Settings. SQLite in-memory DB를 사용한다."""
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("S3_ACCESS_KEY", "testkey")
    monkeypatch.setenv("S3_SECRET_KEY", "testsecret")
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:8501"]')
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    return Settings()


@pytest.fixture()
def integration_app(integration_settings: Settings) -> FastAPI:
    """통합 테스트용 FastAPI 앱."""
    application = create_app(settings=integration_settings)
    application.dependency_overrides[get_settings] = lambda: integration_settings
    return application


@pytest.fixture()
def integration_client(integration_app: FastAPI) -> TestClient:
    """통합 테스트용 TestClient."""
    return TestClient(integration_app, raise_server_exceptions=False)


@pytest.fixture()
async def async_session_factory():
    """SQLite in-memory async session factory. 테이블 자동 생성 포함."""
    from tests.conftest import sqlite_create_all_safe

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    yield factory
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helper: 샘플 데이터 생성 함수
# ---------------------------------------------------------------------------


def _make_test_case(**overrides) -> TestCase:
    """테스트 케이스 샘플 생성."""
    defaults = {
        "input": TestCaseInput(query="테스트 질문", context=["문서 1"]),
        "expected_output": TestCaseExpectedOutput(response="기대 응답", retrieval_gt=["doc1"]),
        "test_type": TestType.TESTING,
    }
    defaults.update(overrides)
    return TestCase(**defaults)


def _make_evaluation_result(**overrides) -> EvaluationResult:
    """평가 결과 샘플 생성."""
    defaults = {
        "testcase_id": uuid4(),
        "actual_output": "실제 LLM 응답",
        "metrics": MetricScores(context_precision=0.85, faithfulness=0.9),
        "pass_status": True,
        "latency_ms": 150.0,
    }
    defaults.update(overrides)
    return EvaluationResult(**defaults)


def _make_optimization_result(**overrides) -> OptimizationResult:
    """최적화 결과 샘플 생성."""
    defaults = {
        "evaluation_id": uuid4(),
        "best_config": {"node_1": {"module": "bm25"}},
        "improvement_rate": 12.5,
        "total_trials": 10,
        "best_trial_id": 3,
    }
    defaults.update(overrides)
    return OptimizationResult(**defaults)


# ===========================================================================
# 1. Config → FastAPI 앱 DI 배선 일관성
# ===========================================================================


class TestConfigToAppDIWiring:
    """Settings → FastAPI 앱 DI 배선 일관성 검증.

    기존 test_app_init.py는 CORS/health/router를 검증하므로,
    여기서는 Settings 값이 실제 앱 동작에 반영되는 연동을 검증한다.
    """

    def test_settings_cors_origins_reflected_in_app(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Settings의 cors_origins가 실제 CORS 응답에 반영된다."""
        custom_origin = "http://custom-origin.example.com"
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("S3_ACCESS_KEY", "key")
        monkeypatch.setenv("S3_SECRET_KEY", "secret")
        monkeypatch.setenv("CORS_ORIGINS", f'["{custom_origin}"]')

        settings = Settings()
        application = create_app(settings=settings)
        client = TestClient(application)

        response = client.options(
            "/health",
            headers={
                "Origin": custom_origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.headers.get("access-control-allow-origin") == custom_origin

    def test_settings_log_level_applied_to_app(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Settings의 log_level이 create_app에서 오류 없이 적용된다."""
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
        monkeypatch.setenv("S3_ACCESS_KEY", "key")
        monkeypatch.setenv("S3_SECRET_KEY", "secret")
        monkeypatch.setenv("LOG_LEVEL", "WARNING")

        settings = Settings()
        # create_app 내부에서 setup_logging(log_level=settings.log_level) 호출
        # 오류 없이 앱이 생성되는지 검증
        application = create_app(settings=settings)
        assert application is not None

    def test_app_title_and_version_from_create_app(self, integration_app: FastAPI) -> None:
        """create_app이 올바른 title과 version을 설정한다."""
        assert integration_app.title == "tips-arf2"
        assert integration_app.version == "0.1.0"


# ===========================================================================
# 2. Exceptions → Error Handlers → APIResponse 계층 전파
# ===========================================================================


class TestExceptionHierarchyPropagation:
    """예외 계층이 에러 핸들러를 통해 올바른 APIResponse로 전파되는지 검증.

    기존 test_error_handlers.py는 개별 예외 유형별 HTTP 상태 코드를 검증하므로,
    여기서는 **계층 상속 관계**에 기반한 전파 동작을 검증한다.
    """

    def test_subclass_inherits_parent_handler(self, integration_app: FastAPI) -> None:
        """ExternalServiceError의 하위 클래스(LLMAPIError)가
        부모 핸들러를 통해 같은 HTTP 502를 반환한다."""

        @integration_app.get("/test/llmapi-inherit")
        async def raise_llmapi():
            raise LLMAPIError(
                message="LLM 호출 실패",
                error_code="LLM_INHERIT_TEST",
            )

        client = TestClient(integration_app, raise_server_exceptions=False)
        resp = client.get("/test/llmapi-inherit")
        assert resp.status_code == 502
        body = resp.json()
        assert body["status"] == "error"
        assert body["error"]["code"] == "LLM_INHERIT_TEST"

    def test_exception_details_preserved_through_handler(self, integration_app: FastAPI) -> None:
        """예외의 details 딕셔너리가 API 응답까지 손실 없이 전달된다."""
        detail_payload = {
            "step": "data_parsing",
            "file": "input.csv",
            "row": 42,
        }

        @integration_app.get("/test/details-preserved")
        async def raise_with_details():
            raise DataGenerationError(
                message="파싱 실패",
                error_code="PARSE_ERROR",
                details=detail_payload,
            )

        client = TestClient(integration_app, raise_server_exceptions=False)
        resp = client.get("/test/details-preserved")
        body = resp.json()
        assert body["error"]["details"] == detail_payload

    def test_exception_chain_isinstance_check(self) -> None:
        """예외 계층의 isinstance 관계가 올바르게 동작한다.

        에러 핸들러의 isinstance 체인이 하위→상위 순서로 올바르게 검사되려면
        상속 관계가 정확해야 한다.
        """
        llm_err = LLMAPIError(message="test", error_code="TEST", details={})
        assert isinstance(llm_err, LLMAPIError)
        assert isinstance(llm_err, ExternalServiceError)
        assert isinstance(llm_err, ARFBaseError)
        assert isinstance(llm_err, Exception)

        cost_err = CostLimitExceededError(message="test", error_code="TEST")
        assert isinstance(cost_err, ARFBaseError)
        assert not isinstance(cost_err, ExternalServiceError)

    def test_error_handler_returns_correct_content_type(self, integration_app: FastAPI) -> None:
        """에러 핸들러가 application/json Content-Type을 반환한다."""

        @integration_app.get("/test/content-type-check")
        async def raise_storage():
            raise StorageError(
                message="S3 실패",
                error_code="STORAGE_TEST",
            )

        client = TestClient(integration_app, raise_server_exceptions=False)
        resp = client.get("/test/content-type-check")
        assert "application/json" in resp.headers.get("content-type", "")


# ===========================================================================
# 3. Schemas 직렬화/역직렬화 라운드트립 + 참조 관계
# ===========================================================================


class TestSchemaSerializationRoundtrip:
    """스키마 직렬화 → 역직렬화 라운드트립 및 상호 참조 관계 검증."""

    def test_testcase_roundtrip(self) -> None:
        """TestCase → JSON → TestCase 라운드트립이 정확하다."""
        original = _make_test_case()
        json_str = original.model_dump_json()
        restored = TestCase.model_validate_json(json_str)

        assert restored.id == original.id
        assert restored.input.query == original.input.query
        assert restored.expected_output.response == original.expected_output.response
        assert restored.test_type == original.test_type
        assert restored.validation_status == original.validation_status

    def test_evaluation_result_roundtrip(self) -> None:
        """EvaluationResult → JSON → EvaluationResult 라운드트립이 정확하다."""
        original = _make_evaluation_result()
        json_str = original.model_dump_json()
        restored = EvaluationResult.model_validate_json(json_str)

        assert restored.evaluation_id == original.evaluation_id
        assert restored.metrics.context_precision == 0.85
        assert restored.metrics.faithfulness == 0.9
        assert restored.pass_status is True

    def test_optimization_result_roundtrip(self) -> None:
        """OptimizationResult → JSON → OptimizationResult 라운드트립이 정확하다."""
        original = _make_optimization_result()
        json_str = original.model_dump_json()
        restored = OptimizationResult.model_validate_json(json_str)

        assert restored.optimization_id == original.optimization_id
        assert restored.best_config == {"node_1": {"module": "bm25"}}
        assert restored.improvement_rate == 12.5

    def test_pipeline_status_roundtrip(self) -> None:
        """PipelineStatus → JSON → PipelineStatus 라운드트립이 정확하다."""
        run_id = uuid4()
        exp_id = uuid4()
        original = PipelineStatus(
            pipeline_run_id=run_id,
            experiment_id=exp_id,
            stage=PipelineStage.M1_RUNNING,
            m1_progress=50,
        )
        json_str = original.model_dump_json()
        restored = PipelineStatus.model_validate_json(json_str)

        assert restored.pipeline_run_id == run_id
        assert restored.stage == PipelineStage.M1_RUNNING
        assert restored.m1_progress == 50

    def test_testsuite_contains_testcases(self) -> None:
        """TestSuite가 TestCase 리스트를 포함하고 직렬화/역직렬화된다."""
        tc1 = _make_test_case()
        tc2 = _make_test_case(
            input=TestCaseInput(query="질문 2", context=["문서 2"]),
            test_type=TestType.SECURITY,
        )
        suite = TestSuite(name="통합 스위트", test_cases=[tc1, tc2])

        json_str = suite.model_dump_json()
        restored = TestSuite.model_validate_json(json_str)

        assert len(restored.test_cases) == 2
        assert restored.test_cases[0].id == tc1.id
        assert restored.test_cases[1].test_type == TestType.SECURITY

    def test_evaluation_summary_references_evaluation_results(self) -> None:
        """EvaluationSummary가 EvaluationResult 리스트를 포함하고 직렬화된다."""
        result1 = _make_evaluation_result(pass_status=True)
        result2 = _make_evaluation_result(pass_status=False, failure_reason="점수 미달")

        summary = EvaluationSummary(
            suite_id=uuid4(),
            results=[result1, result2],
            aggregate_metrics=MetricScores(context_precision=0.8),
            total_cases=2,
            passed_cases=1,
            failed_cases=1,
            total_security_findings=0,
        )

        json_str = summary.model_dump_json()
        restored = EvaluationSummary.model_validate_json(json_str)

        assert restored.total_cases == 2
        assert restored.passed_cases == 1
        assert len(restored.results) == 2
        assert restored.results[1].failure_reason == "점수 미달"

    def test_optimization_result_nested_structures(self) -> None:
        """OptimizationResult의 중첩 구조(TrialResult, WeakPoint, SuggestedTestCase)가 올바르게 직렬화된다."""
        trial = TrialResult(
            trial_id=1,
            config={"node": "bm25"},
            metrics={"precision": 0.8},
            duration_seconds=120.5,
            status="completed",
        )
        weak = WeakPoint(
            area="retrieval",
            metric_name="context_recall",
            current_score=0.6,
            target_score=0.8,
            description="재현율 부족",
        )
        suggested = SuggestedTestCase(
            test_type="testing",
            focus_area="retrieval",
            description="재현율 보강 케이스",
            priority="high",
        )

        opt = _make_optimization_result(
            trials=[trial],
            weak_points=[weak],
            suggested_testcases=[suggested],
        )

        json_str = opt.model_dump_json()
        restored = OptimizationResult.model_validate_json(json_str)

        assert len(restored.trials) == 1
        assert restored.trials[0].trial_id == 1
        assert len(restored.weak_points) == 1
        assert restored.weak_points[0].area == "retrieval"
        assert len(restored.suggested_testcases) == 1
        assert restored.suggested_testcases[0].priority == "high"

    def test_apiresponse_wraps_schema(self) -> None:
        """APIResponse가 도메인 스키마를 data 필드에 감싸 직렬화한다."""
        tc = _make_test_case()
        response = APIResponse(
            status="success",
            data=tc.model_dump(),
            metadata={"requested_at": "2026-01-01T00:00:00"},
        )
        json_str = response.model_dump_json()
        restored = APIResponse.model_validate_json(json_str)

        assert restored.status == "success"
        assert restored.data is not None
        assert restored.data["input"]["query"] == "테스트 질문"

    def test_apiresponse_error_format(self) -> None:
        """APIResponse 에러 형식이 ErrorDetail 구조를 포함한다."""
        error_detail = ErrorDetail(
            code="TEST_ERROR",
            message="테스트 실패",
            details={"key": "value"},
        )
        response = APIResponse(
            status="error",
            error=error_detail,
        )
        dumped = response.model_dump()
        assert dumped["status"] == "error"
        assert dumped["data"] is None
        assert dumped["error"]["code"] == "TEST_ERROR"


# ===========================================================================
# 4. Config → Database 세션 연동
# ===========================================================================


class TestConfigToDatabaseSession:
    """Settings의 DB URL로 엔진/세션이 올바르게 생성되고 동작하는지 검증.

    기존 test_app_init.py는 lifespan을 통한 init/close만 검증하므로,
    여기서는 실제 세션 동작(SQL 실행)까지 검증한다.
    """

    async def test_init_db_creates_working_session(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """init_db() 후 get_async_session이 실제 SQL을 실행할 수 있다."""
        import core.database

        importlib.reload(core.database)
        from core.database import (
            get_async_session,
            get_session_factory,
            init_db,
        )

        init_db("sqlite+aiosqlite:///:memory:")
        factory = get_session_factory()
        assert factory is not None

        async for session in get_async_session():
            result = await session.execute(text("SELECT 1"))
            row = result.scalar()
            assert row == 1

    def test_get_async_database_url_conversion(self) -> None:
        """get_async_database_url이 postgresql:// → postgresql+asyncpg:// 변환을 수행한다."""
        from core.database import get_async_database_url

        assert get_async_database_url("postgresql://user:pass@host/db") == ("postgresql+asyncpg://user:pass@host/db")
        # 이미 변환된 URL은 그대로
        assert get_async_database_url("postgresql+asyncpg://host/db") == ("postgresql+asyncpg://host/db")
        # SQLite는 변환하지 않음
        assert get_async_database_url("sqlite+aiosqlite:///:memory:") == ("sqlite+aiosqlite:///:memory:")


# ===========================================================================
# 5. ORM Models → Schemas 변환
# ===========================================================================


class TestORMToSchemaConversion:
    """ORM 모델 데이터를 Pydantic 스키마로 변환하는 연동 검증."""

    async def test_experiment_orm_to_dict(self, async_session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Experiment ORM 인스턴스의 필드가 dict로 올바르게 변환된다."""
        experiment = Experiment(
            name="테스트 실험",
            description="통합 테스트용 실험",
            status="created",
        )
        async with async_session_factory() as session:
            session.add(experiment)
            await session.commit()
            await session.refresh(experiment)

        # ORM → dict 변환
        exp_dict = {
            "id": str(experiment.id),
            "name": experiment.name,
            "description": experiment.description,
            "status": experiment.status,
        }
        assert exp_dict["name"] == "테스트 실험"
        assert exp_dict["status"] == "created"
        # UUID 형식 검증
        UUID(exp_dict["id"])

    async def test_llm_cost_record_orm_fields(self, async_session_factory: async_sessionmaker[AsyncSession]) -> None:
        """LLMCostRecord ORM 인스턴스의 필드가 올바르게 저장/조회된다."""
        record = LLMCostRecord(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            estimated_cost_usd=0.0075,
            pipeline_run_id=None,
        )
        async with async_session_factory() as session:
            session.add(record)
            await session.commit()
            await session.refresh(record)

        assert record.module == "m1"
        assert record.model == "gpt-4o"
        assert record.input_tokens == 1000
        assert record.estimated_cost_usd == 0.0075
        assert record.id is not None

    async def test_experiment_and_cost_record_share_base(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """Experiment와 LLMCostRecord가 동일 DB에 공존하며 독립적으로 동작한다."""
        exp = Experiment(name="공존 테스트", status="created")
        cost = LLMCostRecord(
            module="m2",
            operation="evaluate",
            provider="anthropic",
            model="claude-3-haiku",
            input_tokens=200,
            output_tokens=100,
            estimated_cost_usd=0.0007,
        )

        async with async_session_factory() as session:
            session.add(exp)
            session.add(cost)
            await session.commit()

        # 각각 독립적인 테이블에 저장되었는지 검증
        async with async_session_factory() as session:
            exp_result = await session.execute(text("SELECT COUNT(*) FROM experiments"))
            assert exp_result.scalar() >= 1

            cost_result = await session.execute(text("SELECT COUNT(*) FROM llm_cost_tracking"))
            assert cost_result.scalar() >= 1


# ===========================================================================
# 6. LLMCostTracker → DB 세션 (track_call + check_budget 전체 흐름)
# ===========================================================================


class TestLLMCostTrackerDBIntegration:
    """LLMCostTracker가 session_factory를 받아 DB에 비용을 저장하고 조회하는 전체 흐름."""

    async def test_track_call_saves_to_db(self, async_session_factory: async_sessionmaker[AsyncSession]) -> None:
        """track_call이 DB에 LLMCostRecord를 실제로 저장한다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        record = await tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
        )

        assert record.module == "m1"
        assert record.estimated_cost_usd > 0

        # DB에서 직접 조회하여 저장 확인
        async with async_session_factory() as session:
            result = await session.execute(text("SELECT COUNT(*) FROM llm_cost_tracking WHERE module = 'm1'"))
            assert result.scalar() >= 1

    async def test_track_call_cost_estimation_accuracy(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """track_call의 비용 추정이 COST_PER_1K_TOKENS 테이블과 일치한다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        record = await tracker.track_call(
            module="m2",
            operation="evaluate",
            provider="openai",
            model="gpt-4o",
            input_tokens=2000,
            output_tokens=1000,
        )

        # gpt-4o: input=0.0025/1K, output=0.01/1K
        # 2000*0.0025/1000 + 1000*0.01/1000 = 0.005 + 0.01 = 0.015
        assert record.estimated_cost_usd == 0.015

    async def test_check_budget_passes_under_limit(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """check_budget이 비용 상한 미만일 때 True를 반환한다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        run_id = uuid4()

        await tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o-mini",
            input_tokens=100,
            output_tokens=50,
            pipeline_run_id=run_id,
        )

        result = await tracker.check_budget(pipeline_run_id=run_id, limit_usd=10.0)
        assert result is True

    async def test_check_budget_raises_on_limit_exceeded(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """check_budget이 비용 상한 이상일 때 CostLimitExceededError를 발생시킨다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        run_id = uuid4()

        # 비용을 의도적으로 높게 만들기 위해 대량 토큰 기록
        await tracker.track_call(
            module="m3",
            operation="optimize",
            provider="openai",
            model="gpt-4o",
            input_tokens=5_000_000,
            output_tokens=2_000_000,
            pipeline_run_id=run_id,
        )

        with pytest.raises(CostLimitExceededError) as exc_info:
            await tracker.check_budget(pipeline_run_id=run_id, limit_usd=1.0)
        assert "COST_LIMIT_EXCEEDED" in exc_info.value.error_code

    async def test_check_budget_multiple_records_cumulative(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """check_budget이 여러 기록의 누적 비용을 합산한다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        run_id = uuid4()

        # 3건의 비용 기록 추가
        for _ in range(3):
            await tracker.track_call(
                module="m1",
                operation="generate",
                provider="openai",
                model="gpt-4o",
                input_tokens=1000,
                output_tokens=500,
                pipeline_run_id=run_id,
            )

        # 각 기록의 비용: 0.0025 + 0.005 = 0.0075
        # 3건 합계: 0.0225
        # 상한 0.01이면 초과
        with pytest.raises(CostLimitExceededError):
            await tracker.check_budget(pipeline_run_id=run_id, limit_usd=0.01)

    async def test_check_budget_isolated_per_pipeline_run(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """check_budget이 pipeline_run_id별로 격리되어 누적된다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        run_a = uuid4()
        run_b = uuid4()

        # run_a에 대량 비용 기록
        await tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o",
            input_tokens=5_000_000,
            output_tokens=2_000_000,
            pipeline_run_id=run_a,
        )

        # run_b에는 소량 비용 기록
        await tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-4o-mini",
            input_tokens=100,
            output_tokens=50,
            pipeline_run_id=run_b,
        )

        # run_a는 상한 초과
        with pytest.raises(CostLimitExceededError):
            await tracker.check_budget(pipeline_run_id=run_a, limit_usd=1.0)

        # run_b는 상한 미만
        result = await tracker.check_budget(pipeline_run_id=run_b, limit_usd=1.0)
        assert result is True

    async def test_track_call_with_unknown_model_uses_default_cost(
        self, async_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        """등록되지 않은 모델명이 기본 비용으로 계산된다."""
        tracker = LLMCostTracker(session_factory=async_session_factory)
        record = await tracker.track_call(
            module="m1",
            operation="generate",
            provider="openai",
            model="gpt-5-unknown",
            input_tokens=1000,
            output_tokens=1000,
        )
        # _DEFAULT_COST: input=0.003/1K, output=0.015/1K
        # 1000*0.003/1000 + 1000*0.015/1000 = 0.003 + 0.015 = 0.018
        assert record.estimated_cost_usd == 0.018


# ===========================================================================
# 7. Performance middleware async/sync 연동
# ===========================================================================


class TestPerformanceMiddlewareIntegration:
    """measure_time과 measure_performance가 async/sync 함수에서 올바르게 동작하는지 검증."""

    async def test_measure_time_with_async_operation(self) -> None:
        """measure_time이 async 함수의 실행 시간을 올바르게 측정한다."""
        async with measure_time("async_test", category="system") as timer:
            await asyncio.sleep(0.01)

        assert isinstance(timer, TimerResult)
        assert timer.operation == "async_test"
        assert timer.category == "system"
        assert timer.elapsed >= 0.01

    async def test_measure_time_records_category(self) -> None:
        """measure_time이 llm 카테고리를 올바르게 기록한다."""
        async with measure_time("llm_call", category="llm") as timer:
            await asyncio.sleep(0.001)

        assert timer.category == "llm"
        assert timer.elapsed > 0

    async def test_measure_performance_async_decorator(self) -> None:
        """measure_performance 데코레이터가 async 함수에서 동작한다."""

        @measure_performance(operation="async_decorated", category="system")
        async def sample_async_func(x: int) -> int:
            await asyncio.sleep(0.001)
            return x * 2

        result = await sample_async_func(5)
        assert result == 10

    def test_measure_performance_sync_decorator(self) -> None:
        """measure_performance 데코레이터가 sync 함수에서 동작한다."""

        @measure_performance(operation="sync_decorated", category="system")
        def sample_sync_func(x: int) -> int:
            return x * 3

        result = sample_sync_func(4)
        assert result == 12

    async def test_measure_time_exception_still_records(self) -> None:
        """measure_time 내부에서 예외 발생 시에도 elapsed가 기록된다."""
        timer_ref = None
        with pytest.raises(ValueError, match="의도적 오류"):
            async with measure_time("error_test") as timer:
                timer_ref = timer
                raise ValueError("의도적 오류")

        assert timer_ref is not None
        assert timer_ref.elapsed >= 0

    async def test_measure_performance_preserves_function_name(self) -> None:
        """measure_performance가 원본 함수의 이름을 보존한다 (functools.wraps)."""

        @measure_performance(operation="name_test")
        async def my_named_function() -> str:
            return "ok"

        assert my_named_function.__name__ == "my_named_function"

    def test_measure_performance_sync_preserves_function_name(self) -> None:
        """measure_performance가 sync 함수의 이름도 보존한다."""

        @measure_performance(operation="sync_name_test")
        def my_sync_function() -> str:
            return "ok"

        assert my_sync_function.__name__ == "my_sync_function"


# ===========================================================================
# 8. DI 배선 통합 (dependencies.py 실제 객체 반환)
# ===========================================================================


class TestDIWiringIntegration:
    """app/dependencies.py의 DI 함수가 올바른 타입의 실제 객체를 반환하는지 검증."""

    def test_get_settings_returns_settings_instance(self) -> None:
        """get_settings()가 Settings 인스턴스를 반환한다."""
        settings = get_settings()
        assert isinstance(settings, Settings)

    def test_get_settings_singleton_cache(self) -> None:
        """get_settings()가 동일한 인스턴스를 반환한다 (lru_cache)."""
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

    def test_get_settings_has_required_fields(self) -> None:
        """get_settings()가 반환하는 Settings에 필수 필드가 있다."""
        settings = get_settings()
        assert hasattr(settings, "database_url")
        assert hasattr(settings, "redis_url")
        assert hasattr(settings, "s3_endpoint_url")
        assert hasattr(settings, "s3_access_key")
        assert hasattr(settings, "s3_secret_key")
        assert hasattr(settings, "log_level")
        assert hasattr(settings, "cors_origins")

    def test_get_db_session_dependency_is_async_generator(self) -> None:
        """get_db_session이 async generator 함수이다."""
        import inspect

        from app.dependencies import get_db_session

        assert inspect.isasyncgenfunction(get_db_session)

    def test_di_settings_matches_env_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """DI를 통해 제공되는 Settings 값이 환경 변수와 일치한다."""
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://di-test@host/db")
        monkeypatch.setenv("S3_ACCESS_KEY", "di-test-key")
        monkeypatch.setenv("S3_SECRET_KEY", "di-test-secret")
        monkeypatch.setenv("LOG_LEVEL", "ERROR")

        get_settings.cache_clear()
        settings = get_settings()

        assert settings.database_url == "postgresql+asyncpg://di-test@host/db"
        assert settings.s3_access_key.get_secret_value() == "di-test-key"
        assert settings.log_level == "ERROR"

    def test_create_app_registers_error_handlers(self, integration_app: FastAPI) -> None:
        """create_app이 에러 핸들러를 등록한다.

        ARFBaseError 핸들러가 등록되어 있으면
        예외가 올바른 HTTP 응답으로 변환된다.
        """

        @integration_app.get("/test/di-error-handler")
        async def raise_validation():
            raise ValidationError(
                message="DI 검증 오류",
                error_code="DI_VALIDATION_ERROR",
            )

        client = TestClient(integration_app, raise_server_exceptions=False)
        resp = client.get("/test/di-error-handler")
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "DI_VALIDATION_ERROR"


# ===========================================================================
# 9. 스키마 간 상호 참조 (TestCase ID → EvaluationResult.testcase_id)
# ===========================================================================


class TestSchemasCrossReference:
    """서로 다른 스키마 간의 ID 참조 관계가 일관성 있게 동작하는지 검증."""

    def test_evaluation_result_references_testcase_id(self) -> None:
        """EvaluationResult.testcase_id가 TestCase.id와 일치한다."""
        tc = _make_test_case()
        eval_result = _make_evaluation_result(testcase_id=tc.id)
        assert eval_result.testcase_id == tc.id

    def test_optimization_result_references_evaluation_id(self) -> None:
        """OptimizationResult.evaluation_id가 EvaluationResult.evaluation_id와 일치한다."""
        eval_result = _make_evaluation_result()
        opt_result = _make_optimization_result(evaluation_id=eval_result.evaluation_id)
        assert opt_result.evaluation_id == eval_result.evaluation_id

    def test_pipeline_config_references_experiment_id(self) -> None:
        """PipelineConfig.experiment_id가 유효한 UUID이다."""
        exp_id = uuid4()
        config = PipelineConfig(experiment_id=exp_id)
        assert config.experiment_id == exp_id

    def test_full_data_flow_chain(self) -> None:
        """M1 → M2 → M3 데이터 흐름의 ID 참조 체인이 일관성 있다.

        TestCase(id) → EvaluationResult(testcase_id) → OptimizationResult(evaluation_id)
        """
        # M1: 테스트 케이스 생성
        tc = _make_test_case()

        # M2: 평가 결과 (testcase_id 참조)
        eval_result = _make_evaluation_result(testcase_id=tc.id)

        # M3: 최적화 결과 (evaluation_id 참조)
        opt_result = _make_optimization_result(evaluation_id=eval_result.evaluation_id)

        # 참조 체인 일관성 검증
        assert eval_result.testcase_id == tc.id
        assert opt_result.evaluation_id == eval_result.evaluation_id

        # 각 ID가 유효한 UUID인지 검증
        assert isinstance(tc.id, UUID)
        assert isinstance(eval_result.evaluation_id, UUID)
        assert isinstance(opt_result.optimization_id, UUID)
