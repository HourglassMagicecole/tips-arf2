"""Story 5.2 통합 테스트 — 피드백 루프 전체 체인 검증.

Task 7: M3 → M1 피드백 루프의 내부 모듈 간 연동을 검증한다.
외부 서비스(StorageAdapter, AutoRAGAdapter, LLMCostTracker)만 Mock하고,
내부 모듈 간은 실제 객체를 사용한다.

테스트 대상 통합 포인트:
1. FeedbackMapper — WeakPoint/SuggestedTestCase → GenerationRequest 변환
2. M1Service.generate_from_feedback — 매핑 + autorag 호출 + S3 저장 + DB 기록
3. Celery task 인자 전달 — S3 경로만 전달 (대용량 데이터 직접 전달 금지)
4. M3Service.transfer_feedback → Celery task 트리거 (에러 격리)
5. API 계층 통합 — POST /transfer/feedback 확장 필드 처리

Mock: StorageAdapter, AutoRAGAdapter, LLMCostTracker (외부 서비스)
Internal: FeedbackMapper, M1Service, M3Service, M3Analyzer (실제 객체)
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, create_autospec, patch
from uuid import uuid4

import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError, OptimizationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestCaseMetadata,
)
from modules.m1.feedback_mapper import FeedbackMapper
from modules.m1.schemas import FeedbackGenerationRequest, FeedbackGenerationResponse, GenerationResponse
from modules.m1.service import M1Service
from modules.m3.analyzer import M3Analyzer
from modules.m3.schemas import TransferFeedbackRequest, TransferFeedbackResponse
from modules.m3.service import M3Service

# ==============================================================================
# Helpers
# ==============================================================================


def _make_test_case() -> TestCase:
    """테스트용 유효한 TestCase 생성."""
    return TestCase(
        id=uuid4(),
        input=TestCaseInput(query="test question", context=["ctx1"]),
        expected_output=TestCaseExpectedOutput(response="expected answer"),
        metadata=TestCaseMetadata(),
    )


def _make_weak_points() -> list[WeakPoint]:
    """테스트용 WeakPoint 리스트."""
    return [
        WeakPoint(
            area="retrieval",
            metric_name="context_precision",
            current_score=0.45,
            target_score=0.7,
            description="Below threshold",
        ),
    ]


def _make_suggestions() -> list[SuggestedTestCase]:
    """테스트용 SuggestedTestCase 리스트."""
    return [
        SuggestedTestCase(
            test_type="generation_optimization",
            focus_area="generation",
            description="Improve generation quality",
            priority="medium",
        ),
    ]


# ==============================================================================
# Fixtures
# ==============================================================================


def _make_gen_response(test_cases: list[TestCase] | None = None) -> GenerationResponse:
    """헬퍼: generate_test_cases의 반환값인 GenerationResponse를 생성."""
    cases = test_cases if test_cases is not None else []
    return GenerationResponse(
        test_cases=cases,
        total_generated=len(cases),
        generation_time_seconds=0.1,
        llm_time_seconds=0.05,
        estimated_cost_usd=0.01,
    )


@pytest.fixture
def mock_autorag():
    """AutoRAGAdapter mock (autospec=True)."""
    adapter = create_autospec(AutoRAGAdapter, instance=True)
    return adapter


@pytest.fixture
def mock_storage():
    """StorageAdapter mock (autospec=True)."""
    adapter = create_autospec(StorageAdapter, instance=True)
    adapter.upload = MagicMock()
    adapter.download = MagicMock(return_value=b"{}")
    adapter.default_bucket = "test-bucket"
    return adapter


@pytest.fixture
def mock_cost_tracker():
    """LLMCostTracker mock (autospec=True)."""
    tracker = create_autospec(LLMCostTracker, instance=True)
    tracker.track_call = AsyncMock(return_value=MagicMock(estimated_cost_usd=0.01))
    return tracker


@pytest.fixture
def mock_session():
    """AsyncSession mock."""
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def m1_service(mock_session, mock_autorag, mock_cost_tracker, mock_storage):
    """M1Service with mocked external deps."""
    return M1Service(
        session=mock_session,
        autorag_adapter=mock_autorag,
        cost_tracker=mock_cost_tracker,
        storage_adapter=mock_storage,
    )


@pytest.fixture
def m3_service(mock_autorag, mock_storage):
    """M3Service with mocked external deps and real analyzer."""
    analyzer = M3Analyzer(threshold=0.7)
    return M3Service(
        autorag_adapter=mock_autorag,
        storage_adapter=mock_storage,
        analyzer=analyzer,
    )


# ==============================================================================
# 1. FeedbackMapper → M1Service 연동 (매핑 + 생성)
# ==============================================================================


class TestFeedbackMapperToServiceIntegration:
    """FeedbackMapper → M1Service.generate_from_feedback 연동."""

    @pytest.mark.asyncio
    async def test_mapper_output_flows_to_service(self, m1_service):
        """FeedbackMapper가 생성한 GenerationRequest가 M1Service에서 정상 처리된다."""
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))

        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=_make_weak_points(),
            suggested_testcases=_make_suggestions(),
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        result = await m1_service.generate_from_feedback(request)

        assert isinstance(result, FeedbackGenerationResponse)
        assert result.total_generated > 0
        assert len(result.generation_sources) > 0

    @pytest.mark.asyncio
    async def test_mapper_dedup_reduces_generate_calls(self, m1_service):
        """같은 area의 WeakPoint + SuggestedTestCase → 중복 제거 후 단일 호출."""
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))

        # retrieval area 중복: weak_point(retrieval) + suggestion(retrieval)
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[
                WeakPoint(
                    area="retrieval",
                    metric_name="ctx_prec",
                    current_score=0.4,
                    target_score=0.7,
                    description="t",
                ),
            ],
            suggested_testcases=[
                SuggestedTestCase(
                    test_type="retrieval_optimization",
                    focus_area="retrieval",
                    description="t",
                    priority="medium",
                ),
            ],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        await m1_service.generate_from_feedback(request)

        # FeedbackMapper.map_all이 중복을 제거하므로
        # retrieval 1회만 호출되어야 함
        mapper = FeedbackMapper()
        gen_requests = mapper.map_all(request)
        # retrieval domain이 하나로 합쳐져야 함
        domains = [r.domain for r in gen_requests]
        assert domains.count("retrieval") == 1

        # generate_test_cases 호출 횟수 == gen_requests 수
        assert m1_service.generate_test_cases.call_count == len(gen_requests)


# ==============================================================================
# 2. M1Service 전체 체인 (생성 + S3 저장 + DB 기록)
# ==============================================================================


class TestM1ServiceFeedbackFullChain:
    """M1Service.generate_from_feedback 전체 체인."""

    @pytest.mark.asyncio
    async def test_s3_and_db_both_called(self, m1_service, mock_storage, mock_session):
        """생성 결과가 S3에 저장되고 DB에 기록된다."""
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))

        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=_make_weak_points(),
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        result = await m1_service.generate_from_feedback(request)

        # S3 upload 호출 확인
        mock_storage.upload.assert_called_once()
        # DB add + commit 호출 확인
        mock_session.add.assert_called()
        mock_session.commit.assert_called()
        # artifact_path 존재
        assert len(result.artifact_path) > 0

    @pytest.mark.asyncio
    async def test_generate_test_cases_called_for_each_request(self, m1_service):
        """generate_test_cases가 각 GenerationRequest마다 호출된다."""
        m1_service.generate_test_cases = AsyncMock(return_value=_make_gen_response([_make_test_case()]))

        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=_make_weak_points(),
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        await m1_service.generate_from_feedback(request)

        # generate_test_cases 호출 확인 (비용 추적은 내부에서 수행)
        m1_service.generate_test_cases.assert_called()

    @pytest.mark.asyncio
    async def test_empty_input_still_completes(self, m1_service, mock_storage):
        """빈 입력도 에러 없이 완료된다."""
        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        result = await m1_service.generate_from_feedback(request)

        assert isinstance(result, FeedbackGenerationResponse)
        assert result.total_generated == 0


# ==============================================================================
# 3. Celery task 인자 전달 규칙 (S3 경로만 전달)
# ==============================================================================


class TestCeleryTaskArguments:
    """Celery task가 S3 경로만 인자로 받는지 검증."""

    def test_task_signature_only_accepts_paths(self):
        """run_feedback_generation 인자가 모두 str/int 스칼라 (대용량 데이터 아님)."""
        import inspect

        from core.tasks.m1_tasks import run_feedback_generation

        sig = inspect.signature(run_feedback_generation)
        params = list(sig.parameters.keys())

        # self (bind=True) 제외
        arg_params = [p for p in params if p != "self"]

        for param_name in arg_params:
            param = sig.parameters[param_name]
            annotation = param.annotation
            # str, int 또는 inspect.Parameter.empty만 허용
            if annotation is not inspect.Parameter.empty:
                assert annotation in (str, int), (
                    f"Celery task 인자 {param_name}의 타입이 {annotation}입니다. "
                    "S3 경로(str) 또는 설정값(int)만 허용됩니다."
                )


# ==============================================================================
# 4. M3Service → Celery task 트리거 에러 격리
# ==============================================================================


class TestM3ServiceTaskTriggerIsolation:
    """M3Service.transfer_feedback → Celery task 트리거 에러 격리."""

    @pytest.mark.asyncio
    async def test_feedback_saved_when_task_trigger_fails(self, m3_service, mock_storage):
        """Celery task 트리거 실패 시에도 피드백 저장은 성공."""
        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=_make_weak_points(),
            suggested_testcases=_make_suggestions(),
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
        )

        # Celery 태스크 발행 실패를 시뮬레이션. 실제 delay()를 막지 않으면 이 테스트가
        # 공유 브로커(REDIS_URL)에 진짜 메시지를 보내고, 워커가 S3에 없는 feedback/<uuid>.json을
        # 찾다 실패한다 -- 2026-08-28 worker-eval 로그의 FEEDBACK_DATA_NOT_FOUND가 이것이었다
        with patch(
            "core.tasks.m1_tasks.run_feedback_generation.delay",
            side_effect=RuntimeError("broker down"),
        ):
            result = await m3_service.transfer_feedback(request)

        # 피드백 저장은 성공하고, 태스크 id만 비어 있다
        assert isinstance(result, TransferFeedbackResponse)
        assert result.generation_task_id is None
        mock_storage.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_s3_error_still_raises(self, m3_service, mock_storage):
        """S3 저장 실패는 격리 대상이 아니라 에러를 발생시킨다."""
        mock_storage.upload.side_effect = RuntimeError("S3 connection failed")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )

        with pytest.raises(OptimizationError):
            await m3_service.transfer_feedback(request)


# ==============================================================================
# 5. API 확장 필드 통합 (endpoint → service → response)
# ==============================================================================


class TestAPIExtensionIntegration:
    """POST /transfer/feedback 확장 필드 통합 테스트."""

    def test_extended_request_accepted_by_endpoint(self, client):
        """확장 필드가 포함된 요청이 정상 수락된다."""
        with patch("modules.m3.service.M3Service") as mock_cls:
            mock_svc = AsyncMock()
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=1,
                total_suggestions=1,
                generation_task_id="test-task-id",
            )
            mock_svc.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_cls.return_value = mock_svc

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [
                        {
                            "area": "retrieval",
                            "metric_name": "test",
                            "current_score": 0.5,
                            "target_score": 0.8,
                            "description": "test",
                        }
                    ],
                    "suggested_testcases": [],
                    "experiment_id": str(uuid4()),
                    "template_id": str(uuid4()),
                    "seed_data_path": "datasets/test/corpus.json",
                },
            )

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert data["data"]["generation_task_id"] == "test-task-id"

    def test_backward_compatible_request(self, client):
        """확장 필드 없이도 기존 API 동작 유지."""
        with patch("modules.m3.service.M3Service") as mock_cls:
            mock_svc = AsyncMock()
            mock_response = TransferFeedbackResponse(
                feedback_id=uuid4(),
                artifact_path="feedback/test.json",
                total_weak_points=0,
                total_suggestions=0,
            )
            mock_svc.transfer_feedback = AsyncMock(return_value=mock_response)
            mock_cls.return_value = mock_svc

            response = client.post(
                "/api/v1/transfer/feedback",
                json={
                    "optimization_run_id": str(uuid4()),
                    "weak_points": [],
                    "suggested_testcases": [],
                },
            )

            assert response.status_code == 200


# ==============================================================================
# 6. 에러 전파 통합 (M1 → M3 방향)
# ==============================================================================


class TestErrorPropagationIntegration:
    """에러가 올바르게 전파되는지 통합 검증."""

    @pytest.mark.asyncio
    async def test_generate_failure_propagates_as_domain_error(self, m1_service):
        """generate_test_cases 실패 → DataGenerationError 전파."""
        m1_service.generate_test_cases = AsyncMock(
            side_effect=DataGenerationError(
                message="AutoRAG connection failed",
                error_code="GENERATION_FAILED",
                details={},
            )
        )

        request = FeedbackGenerationRequest(
            optimization_run_id=uuid4(),
            weak_points=_make_weak_points(),
            suggested_testcases=[],
            experiment_id=uuid4(),
            template_id=uuid4(),
            seed_data_path="datasets/test/corpus.json",
            base_num_questions=10,
        )

        with pytest.raises(DataGenerationError) as exc_info:
            await m1_service.generate_from_feedback(request)
        assert exc_info.value.error_code in ("GENERATION_FAILED", "FEEDBACK_GENERATION_FAILED")

    @pytest.mark.asyncio
    async def test_m3_storage_failure_propagates_as_optimization_error(self, m3_service, mock_storage):
        """M3 S3 실패 → OptimizationError(M3_TRANSFER_FEEDBACK_FAILED)."""
        mock_storage.upload.side_effect = Exception("S3 down")

        request = TransferFeedbackRequest(
            optimization_run_id=uuid4(),
            weak_points=[],
            suggested_testcases=[],
        )

        with pytest.raises(OptimizationError) as exc_info:
            await m3_service.transfer_feedback(request)
        assert exc_info.value.error_code == "M3_TRANSFER_FEEDBACK_FAILED"
