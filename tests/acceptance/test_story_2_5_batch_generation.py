"""Story 2.5 인수 테스트 — AC-1: 배치 스키마 + Celery 작업 + API 엔드포인트.

AC-1: 배치 생성 일괄 실행 및 비동기 처리

Tests verify:
  - 배치 요청/응답 스키마 유효성 검증 (BatchGenerationRequest 등)
  - Celery 작업 (m1.batch_generate) 등록, 큐 라우팅
  - 배치 API 엔드포인트 존재 확인 (POST /batch, GET /batch/{task_id}/progress)

Mock usage: 없음 (스키마/구조 검증만).
Internal modules: BatchItemRequest, BatchGenerationRequest 등 실제 객체 사용.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.schemas.test_case import TestType

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: 배치 요청/응답 스키마 유효성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1BatchSchemas:
    """AC-1: 배치 요청/응답 스키마 유효성 검증."""

    def test_batch_item_request_importable(self) -> None:
        """[P0] BatchItemRequest import 가능."""
        from modules.m1.schemas import BatchItemRequest

        assert BatchItemRequest is not None

    def test_batch_generation_request_importable(self) -> None:
        """[P0] BatchGenerationRequest import 가능."""
        from modules.m1.schemas import BatchGenerationRequest

        assert BatchGenerationRequest is not None

    def test_batch_generation_response_importable(self) -> None:
        """[P0] BatchGenerationResponse import 가능."""
        from modules.m1.schemas import BatchGenerationResponse

        assert BatchGenerationResponse is not None

    def test_batch_progress_response_importable(self) -> None:
        """[P0] BatchProgressResponse import 가능."""
        from modules.m1.schemas import BatchProgressResponse

        assert BatchProgressResponse is not None

    def test_batch_result_response_importable(self) -> None:
        """[P0] BatchResultResponse import 가능."""
        from modules.m1.schemas import BatchResultResponse

        assert BatchResultResponse is not None

    def test_batch_item_request_valid(self) -> None:
        """[P0] BatchItemRequest 정상 생성."""
        from modules.m1.schemas import BatchItemRequest

        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/seed1.txt",
        )
        assert item.num_questions == 10
        assert item.language == "ko"

    def test_batch_item_difficulty_distribution_sum_invalid(self) -> None:
        """[P0] difficulty_distribution 합계 != 1.0 → ValueError."""
        from modules.m1.schemas import BatchItemRequest

        with pytest.raises(ValidationError):
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/seed1.txt",
                difficulty_distribution={"easy": 0.3, "hard": 0.3},
            )

    def test_batch_item_difficulty_distribution_sum_valid(self) -> None:
        """[P0] difficulty_distribution 합계 == 1.0 → 정상."""
        from modules.m1.schemas import BatchItemRequest

        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/seed1.txt",
            difficulty_distribution={"easy": 0.5, "hard": 0.5},
        )
        assert item.difficulty_distribution is not None

    def test_batch_generation_request_empty_items_raises(self) -> None:
        """[P0] items 빈 리스트 → ValueError."""
        from modules.m1.schemas import BatchGenerationRequest

        with pytest.raises(ValidationError):
            BatchGenerationRequest(
                experiment_id=uuid4(),
                suite_name="Test Suite",
                items=[],
            )

    def test_batch_generation_request_items_over_20_raises(self) -> None:
        """[P0] items 20개 초과 → ValueError."""
        from modules.m1.schemas import BatchGenerationRequest, BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(21)
        ]
        with pytest.raises(ValidationError):
            BatchGenerationRequest(
                experiment_id=uuid4(),
                suite_name="Test Suite",
                items=items,
            )

    def test_batch_generation_request_valid(self) -> None:
        """[P0] 정상 배치 요청 생성."""
        from modules.m1.schemas import BatchGenerationRequest, BatchItemRequest

        items = [
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/seed1.txt",
            ),
        ]
        req = BatchGenerationRequest(
            experiment_id=uuid4(),
            suite_name="테스트 배치 Suite",
            items=items,
        )
        assert req.suite_name == "테스트 배치 Suite"
        assert len(req.items) == 1

    def test_batch_progress_response_percent_range(self) -> None:
        """[P0] progress_percent 범위 (0.0~100.0) 제약."""
        from modules.m1.schemas import BatchProgressResponse

        resp = BatchProgressResponse(
            task_id="abc",
            status="PROGRESS",
            completed_items=3,
            total_items=5,
            progress_percent=60.0,
        )
        assert resp.progress_percent == 60.0

        with pytest.raises(ValidationError):
            BatchProgressResponse(
                task_id="abc",
                status="PROGRESS",
                completed_items=3,
                total_items=5,
                progress_percent=101.0,
            )

        with pytest.raises(ValidationError):
            BatchProgressResponse(
                task_id="abc",
                status="PROGRESS",
                completed_items=3,
                total_items=5,
                progress_percent=-1.0,
            )

    def test_batch_result_response_valid(self) -> None:
        """[P0] BatchResultResponse 정상 생성."""
        from modules.m1.schemas import BatchResultResponse

        result = BatchResultResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_cases=15,
            generation_time_seconds=1.5,
            llm_time_seconds=0.8,
            estimated_cost_usd=0.15,
        )
        assert result.total_cases == 15


# ==============================================================================
# AC-1: Celery 작업 등록 및 라우팅
# ==============================================================================


@pytest.mark.acceptance
class TestAC1CeleryTask:
    """AC-1: Celery 배치 생성 작업."""

    def test_m1_tasks_file_exists(self) -> None:
        """[P0] core/tasks/m1_tasks.py 파일 존재."""
        assert (PROJECT_ROOT / "core" / "tasks" / "m1_tasks.py").exists()

    def test_m1_batch_generate_task_importable(self) -> None:
        """[P0] run_batch_generation 작업 import 가능."""
        from core.tasks.m1_tasks import run_batch_generation

        assert run_batch_generation is not None

    def test_m1_batch_generate_task_registered(self) -> None:
        """[P0] m1.batch_generate 작업이 celery_app에 등록."""
        from core.tasks.celery_app import celery_app

        assert "m1.batch_generate" in celery_app.tasks

    def test_m1_batch_generate_task_name(self) -> None:
        """[P0] 작업명이 m1.batch_generate이다."""
        from core.tasks.m1_tasks import run_batch_generation

        assert run_batch_generation.name == "m1.batch_generate"

    def test_m1_batch_generate_routes_to_generation_queue(self) -> None:
        """[P0] m1.batch_generate가 generation 큐에 라우팅."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes
        assert "m1.*" in routes
        assert routes["m1.*"]["queue"] == "generation"


# ==============================================================================
# AC-1: 배치 API 엔드포인트 존재 확인
# ==============================================================================


@pytest.mark.acceptance
class TestAC1BatchAPI:
    """AC-1: 배치 API 엔드포인트 존재 확인."""

    def test_batch_endpoint_exists_in_m1_router(self) -> None:
        """[P0] app/api/v1/m1.py에 POST /batch 엔드포인트 정의."""
        content = (PROJECT_ROOT / "app" / "api" / "v1" / "m1.py").read_text()
        assert "batch" in content

    def test_batch_progress_endpoint_exists(self) -> None:
        """[P0] app/api/v1/m1.py에 progress 엔드포인트 정의."""
        content = (PROJECT_ROOT / "app" / "api" / "v1" / "m1.py").read_text()
        assert "progress" in content
