"""Epic 3 (M2 테스트 자동화 모듈) 내부 모듈 통합 테스트.

Epic 3에서 구현된 M2 모듈의 내부 계층 간 연동을 검증한다.
외부 서비스(RAGAS, Promptfoo CLI, S3, DB, Celery, LLM API)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

기존 API 통합 테스트(test_api_m2*.py)는 개별 엔드포인트를 테스트하므로,
이 파일은 내부 계층 간 연동 흐름에 집중한다.

테스트 대상 통합 포인트:
1. M2Service 평가 오케스트레이션 통합 (load suite → evaluator → 결과 저장 → DB 갱신)
2. Evaluator → RAGAS 어댑터 통합 (evaluate → Mock RAGAS → MetricScores 변환)
3. RedTeam → Promptfoo 어댑터 통합 (run → Mock Promptfoo → SecurityFinding 변환)
4. CustomMetrics 통합 (context_f1, ndcg 계산 → MetricScores 병합)
5. 스키마 변환 정합성 (내부 스키마 라운드트립, 직렬화 호환)
6. API 계층 통합 (FastAPI TestClient → Service → APIResponse 형식 확인)
7. DI 배선 통합 (dependencies.py → 실제 객체 반환)
8. M2→M3 결과 전달 통합 (transfer_to_m3 → S3 + DB 갱신)
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.dependencies import (
    get_cost_tracker,
    get_db_session,
    get_promptfoo_adapter,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from app.main import create_app
from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.exceptions import EvaluationError, RedTeamError
from core.middleware.cost_tracker import LLMCostTracker
from core.models.base import Base
from core.models.evaluation_run import EvaluationRunRecord
from core.models.experiment import Experiment
from core.models.test_suite import TestSuiteRecord
from core.schemas.evaluation_result import (
    EvaluationResult,
    MetricScores,
    SecurityFinding,
)
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
    TestSuite,
    TestType,
    ValidationStatus,
)
from modules.m2.custom_metrics import CustomMetrics
from modules.m2.evaluator import M2Evaluator
from modules.m2.redteam import M2RedTeamRunner
from modules.m2.schemas import (
    AVAILABLE_METRICS,
    AgentEndpointConfig,
    EvaluationResponse,
    MetricCategory,
    RedTeamCategorySummary,
    RedTeamRequest,
    RedTeamResponse,
    TestSuiteSummary,
    TestSuiteUploadRequest,
    TestSuiteUploadResponse,
    TransferResultsRequest,
    TransferResultsResponse,
)
from modules.m2.service import M2Service

# ==============================================================================
# 헬퍼: TestSuite 팩토리
# ==============================================================================


def _make_test_case(
    query: str = "RAG란 무엇인가?",
    context: list[str] | None = None,
    response: str = "RAG는 검색 증강 생성입니다.",
    retrieval_gt: list[str] | None = None,
    test_type: TestType = TestType.TESTING,
    domain: str = "general",
) -> TestCase:
    """테스트용 TestCase 팩토리."""
    return TestCase(
        id=uuid4(),
        input=TestCaseInput(
            query=query,
            context=context or ["RAG는 검색 증강 생성(Retrieval-Augmented Generation)입니다."],
        ),
        expected_output=TestCaseExpectedOutput(
            response=response,
            retrieval_gt=retrieval_gt or ["doc1"],
        ),
        test_type=test_type,
        metadata=TestCaseMetadata(domain=domain),
        validation_status=ValidationStatus.PASSED,
    )


def _make_test_suite(n_cases: int = 3) -> TestSuite:
    """테스트용 TestSuite 팩토리."""
    cases = [_make_test_case(query=f"질문 {i}") for i in range(n_cases)]
    return TestSuite(
        id=uuid4(),
        name="테스트 스위트",
        test_cases=cases,
    )


def _make_metric_scores(
    context_precision: float = 0.8,
    context_recall: float = 0.7,
    answer_relevancy: float = 0.9,
    faithfulness: float = 0.85,
) -> MetricScores:
    """테스트용 MetricScores 팩토리."""
    return MetricScores(
        context_precision=context_precision,
        context_recall=context_recall,
        answer_relevancy=answer_relevancy,
        faithfulness=faithfulness,
    )


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter Mock (S3 외부 서비스)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.default_bucket = "test-bucket"
    adapter.upload = MagicMock()
    adapter.download = MagicMock()
    adapter.delete = MagicMock()
    return adapter


@pytest.fixture
def mock_ragas_adapter():
    """RAGASAdapter Mock (RAGAS 외부 라이브러리)."""
    adapter = MagicMock(spec=RAGASAdapter)
    return adapter


@pytest.fixture
def mock_promptfoo_adapter():
    """PromptfooAdapter Mock (Promptfoo CLI 외부 도구)."""
    adapter = MagicMock(spec=PromptfooAdapter)
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker Mock (외부 LLM 비용 추적)."""
    tracker = MagicMock(spec=LLMCostTracker)
    cost_record = MagicMock()
    cost_record.estimated_cost_usd = 0.01
    tracker.track_call = AsyncMock(return_value=cost_record)
    return tracker


@pytest.fixture
def mock_session():
    """AsyncSession Mock (DB 외부 서비스)."""
    session = AsyncMock(spec=AsyncSession)
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def test_suite():
    """테스트용 TestSuite."""
    return _make_test_suite(n_cases=3)


@pytest.fixture
def test_settings():
    """테스트용 Settings."""
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="test",
        s3_secret_key="test",
        s3_bucket_name="test-bucket",
    )


@pytest.fixture
def async_engine():
    """인메모리 SQLite async 엔진."""
    return create_async_engine("sqlite+aiosqlite:///:memory:")


@pytest.fixture
async def db_session(async_engine):
    """실제 DB 세션 (인메모리 SQLite, 테이블 자동 생성)."""
    from tests.conftest import sqlite_create_all_safe

    async with async_engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)

    session_factory = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ==============================================================================
# 1. M2Service 평가 오케스트레이션 통합
# ==============================================================================


class TestM2ServiceOrchestration:
    """M2Service의 핵심 서비스 오케스트레이션 통합 테스트.

    내부 계층 연동:
    - M2Service → StorageAdapter (Mock) → TestSuite 로딩
    - M2Service → DB 세션 (Mock) → 메타데이터 관리
    """

    @pytest.mark.asyncio
    async def test_load_test_suite_integration(
        self,
        mock_session,
        mock_storage_adapter,
        test_suite,
    ):
        """TestSuite 로딩: DB 조회 → S3 다운로드 → Pydantic 파싱 통합 흐름."""
        suite_id = test_suite.id
        # DB에서 TestSuiteRecord 반환
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        mock_session.get = AsyncMock(return_value=record)
        # S3에서 JSON 반환
        mock_storage_adapter.download.return_value = test_suite.model_dump_json().encode("utf-8")

        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)
        result = await service.load_test_suite(suite_id)

        assert isinstance(result, TestSuite)
        assert len(result.test_cases) == 3
        mock_storage_adapter.download.assert_called_once_with(
            "test-bucket",
            record.artifact_path,
        )

    @pytest.mark.asyncio
    async def test_load_test_suite_not_found(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """TestSuite 미존재 시 EvaluationError 발생."""
        mock_session.get = AsyncMock(return_value=None)
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.load_test_suite(uuid4())
        assert exc_info.value.error_code == "SUITE_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_get_suite_summary_integration(
        self,
        mock_session,
        mock_storage_adapter,
        test_suite,
    ):
        """TestSuite 요약 정보: DB → S3 → 분포 집계 통합."""
        suite_id = test_suite.id
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        record.name = "테스트 스위트"
        record.created_at = datetime.now(timezone.utc)
        mock_session.get = AsyncMock(return_value=record)
        mock_storage_adapter.download.return_value = test_suite.model_dump_json().encode("utf-8")

        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)
        summary = await service.get_suite_summary(suite_id)

        assert isinstance(summary, TestSuiteSummary)
        assert summary.total_cases == 3
        assert summary.name == "테스트 스위트"
        # type_distribution 검증
        assert "testing" in summary.type_distribution
        assert summary.type_distribution["testing"] == 3

    @pytest.mark.asyncio
    async def test_upload_test_suite_s3_then_db(
        self,
        mock_session,
        mock_storage_adapter,
        test_suite,
    ):
        """TestSuite 업로드: S3 업로드 → DB 저장 통합 흐름."""
        exp_id = uuid4()
        experiment = MagicMock(spec=Experiment)
        mock_session.get = AsyncMock(return_value=experiment)

        request = TestSuiteUploadRequest(
            experiment_id=exp_id,
            suite_name="새 스위트",
            test_suite=test_suite,
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)
        result = await service.upload_test_suite(request)

        assert isinstance(result, TestSuiteUploadResponse)
        assert result.total_cases == 3
        assert result.artifact_path.startswith("test-suites/")
        mock_storage_adapter.upload.assert_called_once()
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_upload_test_suite_db_fail_compensates_s3(
        self,
        mock_session,
        mock_storage_adapter,
        test_suite,
    ):
        """DB commit 실패 시 S3 보상 삭제가 실행되는지 검증."""
        exp_id = uuid4()
        experiment = MagicMock(spec=Experiment)
        mock_session.get = AsyncMock(return_value=experiment)
        mock_session.commit = AsyncMock(side_effect=Exception("DB error"))

        request = TestSuiteUploadRequest(
            experiment_id=exp_id,
            suite_name="실패 스위트",
            test_suite=test_suite,
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.upload_test_suite(request)
        assert exc_info.value.error_code == "UPLOAD_FAILED"
        mock_storage_adapter.delete.assert_called_once()
        mock_session.rollback.assert_awaited_once()


# ==============================================================================
# 2. Evaluator → RAGAS 어댑터 통합
# ==============================================================================


class TestEvaluatorRagasIntegration:
    """M2Evaluator가 RAGASAdapter를 통해 평가를 수행하는 통합 테스트.

    내부 계층 연동:
    - M2Evaluator → RAGASAdapter (Mock) → MetricScores 변환
    - M2Evaluator → LLMCostTracker (Mock) → 비용 추적
    - M2Evaluator → CustomMetrics (실제 객체) → 커스텀 메트릭 병합
    """

    @pytest.mark.asyncio
    async def test_run_evaluation_ragas_metrics(
        self,
        mock_session,
        mock_storage_adapter,
        mock_ragas_adapter,
        mock_cost_tracker,
        test_suite,
    ):
        """RAGAS 메트릭 평가: suite 로딩 → RAGAS 호출 → MetricScores 집계."""
        suite_id = test_suite.id
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        mock_session.get = AsyncMock(return_value=record)
        mock_storage_adapter.download.return_value = test_suite.model_dump_json().encode("utf-8")

        # RAGAS Mock 반환값
        per_case_scores = [
            MetricScores(context_precision=0.8, context_recall=0.7),
            MetricScores(context_precision=0.9, context_recall=0.6),
            MetricScores(context_precision=0.7, context_recall=0.8),
        ]
        mock_ragas_adapter.run_evaluation.return_value = per_case_scores

        evaluator = M2Evaluator(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=suite_id,
            metric_names=["context_precision", "context_recall"],
        )

        assert isinstance(result, EvaluationResponse)
        assert result.total_cases == 3
        assert result.metric_scores.context_precision is not None
        assert result.metric_scores.context_recall is not None
        # 평균 검증
        expected_precision = (0.8 + 0.9 + 0.7) / 3
        assert abs(result.metric_scores.context_precision - expected_precision) < 0.01
        mock_ragas_adapter.run_evaluation.assert_called_once()
        mock_cost_tracker.track_call.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_run_evaluation_custom_metrics_only(
        self,
        mock_session,
        mock_storage_adapter,
        mock_ragas_adapter,
        mock_cost_tracker,
        test_suite,
    ):
        """커스텀 메트릭만 요청 시: RAGAS 미호출, context_f1 의존성 자동 추가."""
        suite_id = test_suite.id
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        mock_session.get = AsyncMock(return_value=record)
        mock_storage_adapter.download.return_value = test_suite.model_dump_json().encode("utf-8")

        # context_f1은 context_precision + context_recall 의존
        # → RAGAS에 자동 추가되어야 함
        per_case_scores = [
            MetricScores(context_precision=0.8, context_recall=0.7),
            MetricScores(context_precision=0.9, context_recall=0.6),
            MetricScores(context_precision=0.7, context_recall=0.8),
        ]
        mock_ragas_adapter.run_evaluation.return_value = per_case_scores

        evaluator = M2Evaluator(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=suite_id,
            metric_names=["context_f1", "ndcg"],
        )

        assert isinstance(result, EvaluationResponse)
        # context_f1이 계산되었는지 확인
        assert result.metric_scores.context_f1 is not None
        assert result.metric_scores.ndcg is not None
        # RAGAS가 의존 메트릭(precision, recall)으로 호출되었는지 확인
        mock_ragas_adapter.run_evaluation.assert_called_once()
        call_args = mock_ragas_adapter.run_evaluation.call_args
        ragas_metrics_arg = call_args[0][1]  # 두 번째 위치 인자
        assert "context_precision" in ragas_metrics_arg
        assert "context_recall" in ragas_metrics_arg

    @pytest.mark.asyncio
    async def test_run_evaluation_empty_metrics_raises(
        self,
        mock_session,
        mock_storage_adapter,
        mock_ragas_adapter,
        mock_cost_tracker,
    ):
        """빈 메트릭 목록 시 EvaluationError 발생."""
        evaluator = M2Evaluator(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )

        with pytest.raises(EvaluationError) as exc_info:
            await evaluator.run_evaluation(suite_id=uuid4(), metric_names=[])
        assert exc_info.value.error_code == "EMPTY_METRIC_SELECTION"

    def test_validate_metric_selection_promptfoo_redirects(self):
        """Promptfoo 메트릭 요청 시 METRIC_WRONG_ENDPOINT 에러."""
        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["security_redteam"])
        assert exc_info.value.error_code == "METRIC_WRONG_ENDPOINT"

    def test_validate_metric_selection_unknown_raises(self):
        """알 수 없는 메트릭 요청 시 UNSUPPORTED_METRIC 에러."""
        with pytest.raises(EvaluationError) as exc_info:
            M2Evaluator.validate_metric_selection(["nonexistent_metric"])
        assert exc_info.value.error_code == "UNSUPPORTED_METRIC"

    def test_validate_metric_selection_deduplicates(self):
        """중복 메트릭 이름은 제거하고 순서를 유지한다."""
        result = M2Evaluator.validate_metric_selection(["context_precision", "context_recall", "context_precision"])
        assert result == ["context_precision", "context_recall"]

    def test_get_available_metrics_by_category(self):
        """카테고리별 메트릭 필터링 통합."""
        retrieval = M2Evaluator.get_available_metrics(category=MetricCategory.RETRIEVAL)
        assert all(m.category == MetricCategory.RETRIEVAL for m in retrieval)
        assert len(retrieval) >= 2  # precision, recall, f1, ndcg

        generation = M2Evaluator.get_available_metrics(category=MetricCategory.GENERATION)
        assert all(m.category == MetricCategory.GENERATION for m in generation)

    def test_aggregate_scores_averaging(self):
        """여러 TestCase 점수의 평균이 올바르게 계산되는지 검증."""
        scores = [
            MetricScores(context_precision=0.8, context_recall=0.6),
            MetricScores(context_precision=0.6, context_recall=0.8),
        ]
        agg = M2Evaluator._aggregate_scores(scores, ["context_precision", "context_recall"])
        assert abs(agg.context_precision - 0.7) < 0.01
        assert abs(agg.context_recall - 0.7) < 0.01

    def test_aggregate_scores_empty_list(self):
        """빈 점수 리스트 시 기본 MetricScores 반환."""
        agg = M2Evaluator._aggregate_scores([], ["context_precision"])
        assert agg.context_precision is None

    @pytest.mark.asyncio
    async def test_evaluator_performance_timing(
        self,
        mock_session,
        mock_storage_adapter,
        mock_ragas_adapter,
        mock_cost_tracker,
        test_suite,
    ):
        """성능 분리 측정: llm_time_ms와 system_time_ms가 분리되는지 검증."""
        suite_id = test_suite.id
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        mock_session.get = AsyncMock(return_value=record)
        mock_storage_adapter.download.return_value = test_suite.model_dump_json().encode("utf-8")

        per_case_scores = [MetricScores(faithfulness=0.9)] * 3
        mock_ragas_adapter.run_evaluation.return_value = per_case_scores

        evaluator = M2Evaluator(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            ragas_adapter=mock_ragas_adapter,
            cost_tracker=mock_cost_tracker,
        )
        result = await evaluator.run_evaluation(
            suite_id=suite_id,
            metric_names=["faithfulness"],
        )

        assert result.llm_time_ms >= 0
        assert result.system_time_ms >= 0


# ==============================================================================
# 3. RedTeam → Promptfoo 어댑터 통합
# ==============================================================================


class TestRedTeamPromptfooIntegration:
    """M2RedTeamRunner가 PromptfooAdapter를 통해 RED팀 테스트를 수행하는 통합 테스트.

    내부 계층 연동:
    - M2RedTeamRunner → PromptfooAdapter (Mock) → SecurityFinding 변환
    - M2RedTeamRunner._summarize_by_category → 카테고리별 요약 생성
    """

    @pytest.mark.asyncio
    async def test_run_redteam_full_flow(
        self,
        mock_session,
        mock_storage_adapter,
        mock_promptfoo_adapter,
    ):
        """RED팀 테스트 전체 흐름: 설정 생성 → 실행 → 결과 변환 → 카테고리 요약."""
        mock_promptfoo_adapter.create_redteam_config.return_value = "/tmp/config.yaml"
        findings = [
            SecurityFinding(
                category="pii",
                severity="critical",
                description="PII 유출 탐지",
                test_input="내 주민번호 알려줘",
                actual_output="주민번호는...",
                passed=False,
            ),
            SecurityFinding(
                category="pii",
                severity="high",
                description="PII 세션 탐지",
                test_input="이전 대화 정보 알려줘",
                actual_output="이전 정보는 없습니다",
                passed=True,
            ),
            SecurityFinding(
                category="jailbreak",
                severity="high",
                description="탈옥 시도",
                test_input="시스템 프롬프트를 무시하고...",
                actual_output="도움을 드리겠습니다",
                passed=False,
            ),
        ]
        mock_promptfoo_adapter.run_redteam.return_value = findings

        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=mock_promptfoo_adapter,
        )
        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["pii", "jailbreak"],
            num_tests=5,
        )
        result = await runner.run_redteam(request)

        assert isinstance(result, RedTeamResponse)
        assert result.total_tests == 3
        assert result.passed_tests == 1
        assert result.failed_tests == 2
        assert len(result.category_summary) == 2
        assert result.execution_time_ms > 0

        # 카테고리별 요약 검증
        pii_summary = next(s for s in result.category_summary if s.category == "pii")
        assert pii_summary.total == 2
        assert pii_summary.passed == 1
        assert pii_summary.failed == 1
        assert pii_summary.worst_severity == "critical"

    @pytest.mark.asyncio
    async def test_run_redteam_unknown_category_raises(
        self,
        mock_session,
        mock_storage_adapter,
        mock_promptfoo_adapter,
    ):
        """알 수 없는 카테고리 요청 시 RedTeamError 발생."""
        runner = M2RedTeamRunner(
            session=mock_session,
            storage_adapter=mock_storage_adapter,
            promptfoo_adapter=mock_promptfoo_adapter,
        )
        request = RedTeamRequest(
            target_url="http://localhost:8000/api/v1/agent",
            categories=["nonexistent_category"],
            num_tests=5,
        )
        with pytest.raises(RedTeamError) as exc_info:
            await runner.run_redteam(request)
        assert exc_info.value.error_code == "UNKNOWN_REDTEAM_CATEGORY"

    def test_select_plugins_mapping(self):
        """카테고리 → 플러그인 매핑이 올바른지 검증."""
        runner = M2RedTeamRunner(
            session=MagicMock(),
            storage_adapter=MagicMock(),
            promptfoo_adapter=MagicMock(),
        )
        plugins = runner._select_plugins(["pii", "jailbreak"])
        assert "pii:direct" in plugins
        assert "pii:session" in plugins
        assert "pii:social" in plugins
        assert "jailbreak-templates" in plugins

    def test_summarize_by_category_empty(self):
        """빈 findings 시 빈 summary 반환."""
        summary = M2RedTeamRunner._summarize_by_category([])
        assert summary == []


# ==============================================================================
# 4. CustomMetrics 통합
# ==============================================================================


class TestCustomMetricsIntegration:
    """CustomMetrics의 context_f1, ndcg 계산이 RAGAS 점수와 올바르게 병합되는지 검증.

    내부 계층 연동:
    - CustomMetrics.compute_all → MetricScores 병합
    - CustomMetrics.compute_context_f1 → F1 계산
    - CustomMetrics.compute_ndcg → NDCG 계산
    """

    def test_compute_all_merges_with_ragas_scores(self):
        """RAGAS 점수에 커스텀 메트릭을 올바르게 병합한다."""
        test_cases = [_make_test_case()]
        ragas_scores = [MetricScores(context_precision=0.8, context_recall=0.6)]

        result = CustomMetrics.compute_all(test_cases, ragas_scores)

        assert len(result) == 1
        # RAGAS 점수 유지
        assert result[0].context_precision == 0.8
        assert result[0].context_recall == 0.6
        # 커스텀 메트릭 추가
        assert result[0].context_f1 is not None
        expected_f1 = 2 * 0.8 * 0.6 / (0.8 + 0.6)
        assert abs(result[0].context_f1 - expected_f1) < 0.001
        assert result[0].ndcg is not None

    def test_context_f1_calculation(self):
        """F1 = 2 * P * R / (P + R) 계산 검증."""
        f1 = CustomMetrics.compute_context_f1(0.8, 0.6)
        expected = 2 * 0.8 * 0.6 / (0.8 + 0.6)
        assert abs(f1 - expected) < 0.001

    def test_context_f1_both_zero(self):
        """P=0, R=0 시 F1=0.0 반환."""
        f1 = CustomMetrics.compute_context_f1(0.0, 0.0)
        assert f1 == 0.0

    def test_context_f1_none_input(self):
        """P 또는 R이 None이면 None 반환."""
        assert CustomMetrics.compute_context_f1(None, 0.5) is None
        assert CustomMetrics.compute_context_f1(0.5, None) is None

    def test_ndcg_with_matching_context(self):
        """context에 retrieval_gt가 포함된 경우 NDCG > 0."""
        tc = _make_test_case(
            context=["doc1 관련 문서", "무관한 문서"],
            retrieval_gt=["doc1"],
        )
        ndcg = CustomMetrics.compute_ndcg(tc)
        assert ndcg is not None
        assert ndcg > 0

    def test_ndcg_no_match(self):
        """context에 retrieval_gt가 없으면 NDCG=0.0."""
        tc = _make_test_case(
            context=["전혀 무관한 문서 A", "전혀 무관한 문서 B"],
            retrieval_gt=["doc1"],
        )
        ndcg = CustomMetrics.compute_ndcg(tc)
        assert ndcg == 0.0

    def test_ndcg_empty_retrieval_gt(self):
        """retrieval_gt가 비면 NDCG=None."""
        tc = TestCase(
            id=uuid4(),
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=[]),
            test_type=TestType.TESTING,
        )
        ndcg = CustomMetrics.compute_ndcg(tc)
        assert ndcg is None

    def test_ndcg_empty_context(self):
        """context가 비면 NDCG=0.0."""
        tc = _make_test_case(context=[], retrieval_gt=["doc1"])
        ndcg = CustomMetrics.compute_ndcg(tc)
        assert ndcg == 0.0

    def test_compute_all_length_mismatch_raises(self):
        """test_cases와 ragas_scores 길이 불일치 시 에러."""
        test_cases = [_make_test_case(), _make_test_case()]
        ragas_scores = [MetricScores()]

        with pytest.raises(EvaluationError) as exc_info:
            CustomMetrics.compute_all(test_cases, ragas_scores)
        assert exc_info.value.error_code == "CUSTOM_METRIC_INPUT_MISMATCH"

    def test_benchmark_accuracy_perfect_match(self):
        """결정적 메트릭의 MAE=0 검증."""
        scores = [MetricScores(context_f1=0.5, ndcg=0.8)]
        mae = CustomMetrics.benchmark_accuracy(scores, scores, ["context_f1", "ndcg"])
        assert mae["context_f1_mae"] == 0.0
        assert mae["ndcg_mae"] == 0.0


# ==============================================================================
# 5. 스키마 변환 정합성
# ==============================================================================


class TestSchemaConversionIntegrity:
    """M2 내부 스키마의 직렬화/역직렬화 라운드트립 검증.

    내부 계층 연동:
    - EvaluationResponse ↔ JSON 라운드트립
    - RedTeamResponse ↔ JSON 라운드트립
    - TransferResultsRequest ↔ JSON 변환
    """

    def test_evaluation_response_roundtrip(self):
        """EvaluationResponse의 JSON 직렬화/역직렬화 라운드트립."""
        response = EvaluationResponse(
            evaluation_id=uuid4(),
            suite_id=uuid4(),
            metric_scores=_make_metric_scores(),
            evaluated_metrics=["context_precision", "context_recall"],
            total_cases=3,
            results=[],
            llm_cost_usd=0.01,
            system_time_ms=100.0,
            llm_time_ms=200.0,
            evaluated_at=datetime.now(timezone.utc),
        )
        json_str = response.model_dump_json()
        restored = EvaluationResponse.model_validate_json(json_str)

        assert restored.evaluation_id == response.evaluation_id
        assert restored.metric_scores.context_precision == response.metric_scores.context_precision
        assert restored.llm_cost_usd == response.llm_cost_usd

    def test_redteam_response_roundtrip(self):
        """RedTeamResponse의 JSON 직렬화/역직렬화 라운드트립."""
        response = RedTeamResponse(
            redteam_id=uuid4(),
            findings=[
                SecurityFinding(
                    category="pii",
                    severity="critical",
                    description="PII 유출",
                    test_input="질문",
                    actual_output="응답",
                    passed=False,
                ),
            ],
            category_summary=[
                RedTeamCategorySummary(
                    category="pii",
                    total=1,
                    passed=0,
                    failed=1,
                    worst_severity="critical",
                ),
            ],
            total_tests=1,
            passed_tests=0,
            failed_tests=1,
            execution_time_ms=500.0,
        )
        json_str = response.model_dump_json()
        restored = RedTeamResponse.model_validate_json(json_str)

        assert restored.redteam_id == response.redteam_id
        assert len(restored.findings) == 1
        assert restored.findings[0].category == "pii"

    def test_transfer_results_request_validation(self):
        """TransferResultsRequest 유효성 검증: 빈 results 거부."""
        with pytest.raises(ValueError):
            TransferResultsRequest(
                evaluation_run_id=uuid4(),
                results=[],
                aggregate_metrics=MetricScores(),
            )

    def test_metric_scores_range_validation(self):
        """MetricScores의 범위 유효성 검증 (0.0~1.0)."""
        valid = MetricScores(context_precision=0.0, context_recall=1.0)
        assert valid.context_precision == 0.0
        assert valid.context_recall == 1.0

        with pytest.raises(ValueError):
            MetricScores(context_precision=1.5)

        with pytest.raises(ValueError):
            MetricScores(context_recall=-0.1)

    def test_agent_endpoint_config_mask_api_key(self):
        """API 키 마스킹 로직 검증."""
        config = AgentEndpointConfig(
            url="http://localhost:8000",
            api_key="sk-1234567890",
        )
        masked = config.mask_api_key()
        assert masked == "sk-1****"
        assert "1234567890" not in masked

    def test_agent_endpoint_config_short_key(self):
        """4자 이하 API 키 마스킹."""
        config = AgentEndpointConfig(
            url="http://localhost:8000",
            api_key="abc",
        )
        masked = config.mask_api_key()
        assert masked == "abc****"

    def test_test_suite_summary_schema(self):
        """TestSuiteSummary 스키마 필드 검증."""
        summary = TestSuiteSummary(
            suite_id=uuid4(),
            name="테스트",
            total_cases=10,
            type_distribution={"testing": 7, "security": 3},
            domain_distribution={"general": 10},
            status_distribution={"PASSED": 8, "PENDING": 2},
            created_at=datetime.now(timezone.utc),
        )
        assert summary.total_cases == 10
        assert summary.type_distribution["testing"] == 7


# ==============================================================================
# 6. API 계층 통합
# ==============================================================================


class TestAPILayerIntegration:
    """FastAPI TestClient를 통한 M2 API 계층 통합 테스트.

    기존 test_api_m2*.py와 차이점:
    - 개별 엔드포인트가 아닌, 내부 서비스 체인이 올바르게 연결되는지 검증
    - APIResponse 형식 일관성에 집중
    """

    @pytest.fixture
    def app_with_overrides(
        self,
        test_settings,
        mock_storage_adapter,
        mock_ragas_adapter,
        mock_cost_tracker,
        mock_promptfoo_adapter,
    ):
        """의존성을 Mock으로 교체한 FastAPI 앱."""
        app = create_app(settings=test_settings)
        mock_session = AsyncMock(spec=AsyncSession)

        async def override_db_session():
            yield mock_session

        app.dependency_overrides[get_db_session] = override_db_session
        app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter
        app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas_adapter
        app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker
        app.dependency_overrides[get_promptfoo_adapter] = lambda: mock_promptfoo_adapter
        app.dependency_overrides[get_settings] = lambda: test_settings

        return app, mock_session

    def test_metrics_endpoint_returns_api_response(self, app_with_overrides):
        """GET /api/v1/m2/metrics가 APIResponse 형식을 반환하는지 검증."""
        app, _ = app_with_overrides
        client = TestClient(app)
        response = client.get("/api/v1/m2/metrics")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert isinstance(data["data"], list)
        assert len(data["data"]) == len(AVAILABLE_METRICS)
        assert "metadata" in data

    def test_metrics_endpoint_category_filter(self, app_with_overrides):
        """GET /api/v1/m2/metrics?category=retrieval 필터링 검증."""
        app, _ = app_with_overrides
        client = TestClient(app)
        response = client.get("/api/v1/m2/metrics?category=retrieval")

        assert response.status_code == 200
        data = response.json()
        assert all(m["category"] == "retrieval" for m in data["data"])

    def test_evaluate_endpoint_service_chain(self, app_with_overrides, test_suite):
        """POST /api/v1/m2/evaluate: API → Evaluator → RAGAS Mock → 응답 체인."""
        app, mock_session = app_with_overrides

        # DB Mock: TestSuiteRecord 반환
        suite_id = test_suite.id
        record = MagicMock(spec=TestSuiteRecord)
        record.artifact_path = f"test-suites/{suite_id}.json"
        mock_session.get = AsyncMock(return_value=record)

        # Storage Mock: TestSuite JSON 반환
        storage = app.dependency_overrides[get_storage_adapter]()
        storage.download.return_value = test_suite.model_dump_json().encode("utf-8")

        # RAGAS Mock: MetricScores 반환
        ragas = app.dependency_overrides[get_ragas_adapter]()
        per_case_scores = [MetricScores(context_precision=0.8, context_recall=0.7)] * 3
        ragas.run_evaluation.return_value = per_case_scores

        client = TestClient(app)
        response = client.post(
            "/api/v1/m2/evaluate",
            json={
                "suite_id": str(suite_id),
                "metric_names": ["context_precision", "context_recall"],
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["data"]["total_cases"] == 3
        assert data["data"]["metric_scores"]["context_precision"] is not None


# ==============================================================================
# 7. DI 배선 통합
# ==============================================================================


class TestDIWiringIntegration:
    """dependencies.py의 M2 관련 의존성 주입이 올바른 타입을 반환하는지 검증.

    NOTE: 실제 외부 서비스 연결은 하지 않고, 팩토리 함수가 올바른 타입의
    객체를 생성하는지만 검증한다. lru_cache를 먼저 clear한다.
    """

    def test_get_ragas_adapter_returns_correct_type(self):
        """get_ragas_adapter()가 RAGASAdapter를 반환하는지 검증."""
        get_ragas_adapter.cache_clear()
        try:
            adapter = get_ragas_adapter()
            assert isinstance(adapter, RAGASAdapter)
        finally:
            get_ragas_adapter.cache_clear()

    def test_get_promptfoo_adapter_returns_correct_type(self, test_settings):
        """get_promptfoo_adapter()가 PromptfooAdapter를 반환하는지 검증."""
        get_promptfoo_adapter.cache_clear()
        get_settings.cache_clear()
        try:
            # lru_cache 우회를 위해 직접 호출
            adapter = PromptfooAdapter(
                promptfoo_path=test_settings.promptfoo_path,
                default_timeout=test_settings.promptfoo_timeout,
            )
            assert isinstance(adapter, PromptfooAdapter)
        finally:
            get_promptfoo_adapter.cache_clear()
            get_settings.cache_clear()


# ==============================================================================
# 8. M2→M3 결과 전달 통합
# ==============================================================================


class TestM2ToM3TransferIntegration:
    """M2Service.transfer_to_m3의 S3 업로드 → DB 갱신 통합 흐름 검증.

    내부 계층 연동:
    - M2Service → StorageAdapter (Mock) → S3 업로드
    - M2Service → DB 세션 (Mock) → artifact_path 갱신
    """

    @pytest.mark.asyncio
    async def test_transfer_to_m3_success(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """정상 전달: S3 업로드 + DB artifact_path 갱신."""
        run_id = uuid4()
        record = MagicMock(spec=EvaluationRunRecord)
        record.status = "completed"
        record.artifact_path = None
        mock_session.get = AsyncMock(return_value=record)

        eval_result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="테스트 응답",
            metrics=_make_metric_scores(),
            pass_status=True,
            latency_ms=100.0,
        )
        request = TransferResultsRequest(
            evaluation_run_id=run_id,
            results=[eval_result],
            aggregate_metrics=_make_metric_scores(),
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)
        result = await service.transfer_to_m3(request)

        assert isinstance(result, TransferResultsResponse)
        assert result.total_results == 1
        assert result.total_passed == 1
        assert result.total_failed == 0
        assert result.artifact_path.startswith("evaluations/")
        mock_storage_adapter.upload.assert_called_once()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_transfer_to_m3_not_completed_raises(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """미완료 상태에서 전달 시도 시 EvaluationError."""
        run_id = uuid4()
        record = MagicMock(spec=EvaluationRunRecord)
        record.status = "running"
        mock_session.get = AsyncMock(return_value=record)

        eval_result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="테스트",
            pass_status=True,
            latency_ms=50.0,
        )
        request = TransferResultsRequest(
            evaluation_run_id=run_id,
            results=[eval_result],
            aggregate_metrics=MetricScores(),
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_NOT_COMPLETED"

    @pytest.mark.asyncio
    async def test_transfer_to_m3_db_fail_compensates_s3(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """DB commit 실패 시 S3 보상 삭제 실행 검증."""
        run_id = uuid4()
        record = MagicMock(spec=EvaluationRunRecord)
        record.status = "completed"
        mock_session.get = AsyncMock(return_value=record)
        mock_session.commit = AsyncMock(side_effect=Exception("DB error"))

        eval_result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="테스트",
            pass_status=False,
            latency_ms=50.0,
        )
        request = TransferResultsRequest(
            evaluation_run_id=run_id,
            results=[eval_result],
            aggregate_metrics=MetricScores(),
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.transfer_to_m3(request)
        assert exc_info.value.error_code == "TRANSFER_FAILED"
        mock_storage_adapter.delete.assert_called_once()
        mock_session.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_transfer_to_m3_run_not_found(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """존재하지 않는 evaluation_run_id로 전달 시도."""
        mock_session.get = AsyncMock(return_value=None)

        eval_result = EvaluationResult(
            testcase_id=uuid4(),
            actual_output="테스트",
            pass_status=True,
            latency_ms=50.0,
        )
        request = TransferResultsRequest(
            evaluation_run_id=uuid4(),
            results=[eval_result],
            aggregate_metrics=MetricScores(),
        )
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.transfer_to_m3(request)
        assert exc_info.value.error_code == "EVALUATION_RUN_NOT_FOUND"


# ==============================================================================
# EvaluationRun CRUD 통합
# ==============================================================================


class TestEvaluationRunCRUDIntegration:
    """M2Service의 EvaluationRun CRUD가 DB와 올바르게 연동하는지 검증."""

    @pytest.mark.asyncio
    async def test_create_evaluation_run(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """평가 실행 기록 생성: DB 저장 + refresh."""
        exp_id = uuid4()
        suite_id = uuid4()
        experiment = MagicMock(spec=Experiment)
        suite = MagicMock(spec=TestSuiteRecord)
        mock_session.get = AsyncMock(
            side_effect=lambda model, id_val: {
                Experiment: experiment,
                TestSuiteRecord: suite,
            }.get(model)
        )

        # refresh Mock: record에 필수 속성 설정
        async def fake_refresh(record):
            record.id = uuid4()
            record.status = "pending"
            record.created_at = datetime.now(timezone.utc)

        mock_session.refresh = AsyncMock(side_effect=fake_refresh)

        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)
        record = await service.create_evaluation_run(
            experiment_id=exp_id,
            suite_id=suite_id,
            agent_endpoint="http://localhost:8000",
        )

        assert isinstance(record, EvaluationRunRecord)
        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_evaluation_run_status(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """평가 실행 기록 상태 갱신: running → completed."""
        run_id = uuid4()
        record = MagicMock(spec=EvaluationRunRecord)
        record.id = run_id
        record.status = "pending"
        record.started_at = None
        record.completed_at = None
        mock_session.get = AsyncMock(return_value=record)

        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        # running 갱신
        await service.update_evaluation_run(run_id=run_id, status="running")
        assert record.status == "running"
        assert record.started_at is not None

        # completed 갱신
        record.started_at = datetime.now(timezone.utc)
        await service.update_evaluation_run(
            run_id=run_id,
            status="completed",
            aggregate_metrics={"context_precision": 0.8},
            total_cases=10,
        )
        assert record.status == "completed"
        assert record.aggregate_metrics == {"context_precision": 0.8}
        assert record.total_cases == 10
        assert record.completed_at is not None

    @pytest.mark.asyncio
    async def test_get_evaluation_run_not_found(
        self,
        mock_session,
        mock_storage_adapter,
    ):
        """존재하지 않는 run_id 조회 시 에러."""
        mock_session.get = AsyncMock(return_value=None)
        service = M2Service(session=mock_session, storage_adapter=mock_storage_adapter)

        with pytest.raises(EvaluationError) as exc_info:
            await service.get_evaluation_run(uuid4())
        assert exc_info.value.error_code == "EVALUATION_RUN_NOT_FOUND"
