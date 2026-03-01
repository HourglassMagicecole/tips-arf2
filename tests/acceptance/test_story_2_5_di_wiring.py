"""Story 2.5 인수 테스트 — DI 배선 검증.

Story 2.5 관련 DI 배선이 올바르게 동작하는지 확인한다.

Tests verify:
  - TestSuiteRecord가 core.models에서 export되는지
  - m1_tasks가 core.tasks에서 import되는지
  - 기존 get_m1_service 관련 DI가 정상 동작하는지
  - 배치 스키마가 modules.m1.schemas에서 export되는지
  - API 엔드포인트에서 배치 관련 import가 존재하는지

Mock usage: 없음 (import 검증만 수행).
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# DI 배선: TestSuiteRecord ORM 모델 export
# ==============================================================================


@pytest.mark.acceptance
class TestDITestSuiteRecordExport:
    """DI: TestSuiteRecord가 core.models 패키지에서 export된다."""

    def test_importable_from_core_models(self) -> None:
        """[P0] core.models에서 TestSuiteRecord import 가능."""
        from core.models import TestSuiteRecord

        assert inspect.isclass(TestSuiteRecord)

    def test_importable_from_test_suite_module(self) -> None:
        """[P0] core.models.test_suite에서 직접 import 가능."""
        from core.models.test_suite import TestSuiteRecord

        assert inspect.isclass(TestSuiteRecord)

    def test_in_models_all(self) -> None:
        """[P0] core/models/__init__.py의 __all__에 포함."""
        import core.models

        assert "TestSuiteRecord" in core.models.__all__


# ==============================================================================
# DI 배선: m1_tasks Celery 작업 모듈
# ==============================================================================


@pytest.mark.acceptance
class TestDIM1TasksExport:
    """DI: m1_tasks가 core.tasks 패키지에서 접근 가능하다."""

    def test_m1_tasks_file_exists(self) -> None:
        """[P0] core/tasks/m1_tasks.py 파일 존재."""
        assert (PROJECT_ROOT / "core" / "tasks" / "m1_tasks.py").exists()

    def test_m1_tasks_importable(self) -> None:
        """[P0] core.tasks.m1_tasks 모듈 import 가능."""
        import core.tasks.m1_tasks  # noqa: F401

        assert True

    def test_run_batch_generation_importable(self) -> None:
        """[P0] run_batch_generation 작업 import 가능."""
        from core.tasks.m1_tasks import run_batch_generation

        assert run_batch_generation is not None

    def test_tasks_init_imports_m1_tasks(self) -> None:
        """[P0] core/tasks/__init__.py에서 m1_tasks가 접근 가능."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "__init__.py"
        content = source_file.read_text()
        assert "m1_tasks" in content, "core/tasks/__init__.py must reference m1_tasks"


# ==============================================================================
# DI 배선: 배치 스키마 export
# ==============================================================================


@pytest.mark.acceptance
class TestDIBatchSchemasExport:
    """DI: 배치 관련 스키마가 modules.m1.schemas에서 export된다."""

    def test_batch_item_request_importable(self) -> None:
        """[P0] BatchItemRequest import 가능."""
        from modules.m1.schemas import BatchItemRequest

        assert inspect.isclass(BatchItemRequest)

    def test_batch_generation_request_importable(self) -> None:
        """[P0] BatchGenerationRequest import 가능."""
        from modules.m1.schemas import BatchGenerationRequest

        assert inspect.isclass(BatchGenerationRequest)

    def test_batch_generation_response_importable(self) -> None:
        """[P0] BatchGenerationResponse import 가능."""
        from modules.m1.schemas import BatchGenerationResponse

        assert inspect.isclass(BatchGenerationResponse)

    def test_batch_progress_response_importable(self) -> None:
        """[P0] BatchProgressResponse import 가능."""
        from modules.m1.schemas import BatchProgressResponse

        assert inspect.isclass(BatchProgressResponse)

    def test_batch_result_response_importable(self) -> None:
        """[P0] BatchResultResponse import 가능."""
        from modules.m1.schemas import BatchResultResponse

        assert inspect.isclass(BatchResultResponse)

    def test_schemas_file_contains_batch_classes(self) -> None:
        """[P0] modules/m1/schemas.py에 배치 관련 클래스가 정의되어 있다."""
        source_file = PROJECT_ROOT / "modules" / "m1" / "schemas.py"
        content = source_file.read_text()
        assert "BatchItemRequest" in content
        assert "BatchGenerationRequest" in content
        assert "BatchGenerationResponse" in content
        assert "BatchProgressResponse" in content
        assert "BatchResultResponse" in content


# ==============================================================================
# DI 배선: M1Service.process_batch 접근성
# ==============================================================================


@pytest.mark.acceptance
class TestDIM1ServiceBatchMethod:
    """DI: M1Service에 process_batch 메서드가 존재하고 접근 가능하다."""

    def test_process_batch_exists(self) -> None:
        """[P0] M1Service.process_batch 메서드 존재."""
        from modules.m1.service import M1Service

        assert hasattr(M1Service, "process_batch")

    def test_process_batch_is_async(self) -> None:
        """[P0] process_batch는 async 함수이다."""
        from modules.m1.service import M1Service

        assert inspect.iscoroutinefunction(M1Service.process_batch)

    def test_process_batch_signature(self) -> None:
        """[P0] process_batch 시그니처에 필수 파라미터가 있다."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.process_batch)
        params = list(sig.parameters.keys())
        # self 제외 파라미터에 experiment_id, suite_name, items가 포함
        assert "experiment_id" in params
        assert "suite_name" in params
        assert "items" in params


# ==============================================================================
# DI 배선: API 엔드포인트 배치 관련 import
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIBatchEndpoint:
    """DI: app/api/v1/m1.py에 배치 관련 import와 엔드포인트가 있다."""

    def test_api_file_imports_batch_schemas(self) -> None:
        """[P0] app/api/v1/m1.py에 배치 스키마 import가 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "BatchGenerationRequest" in content or "batch" in content

    def test_api_file_imports_celery_task(self) -> None:
        """[P0] app/api/v1/m1.py에 Celery 작업 관련 import가 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert (
            "run_batch_generation" in content or "m1_tasks" in content or "AsyncResult" in content
        ), "m1.py must import Celery task or AsyncResult"

    def test_api_file_has_batch_post_endpoint(self) -> None:
        """[P0] app/api/v1/m1.py에 POST /batch 엔드포인트가 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "post" in content.lower() and "batch" in content.lower()

    def test_api_file_has_progress_get_endpoint(self) -> None:
        """[P0] app/api/v1/m1.py에 GET /batch/{task_id}/progress가 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m1.py"
        content = source_file.read_text()
        assert "progress" in content


# ==============================================================================
# DI 배선: 기존 DI 함수 정상 동작 확인
# ==============================================================================


@pytest.mark.acceptance
class TestDIExistingFunctions:
    """DI: 기존 DI 함수들이 Story 2.5 추가 후에도 정상 동작한다."""

    def test_get_settings_importable(self) -> None:
        """[P0] get_settings import 가능."""
        from app.dependencies import get_settings

        assert callable(get_settings)

    def test_get_storage_adapter_importable(self) -> None:
        """[P0] get_storage_adapter import 가능."""
        from app.dependencies import get_storage_adapter

        assert callable(get_storage_adapter)

    def test_get_autorag_adapter_importable(self) -> None:
        """[P0] get_autorag_adapter import 가능."""
        from app.dependencies import get_autorag_adapter

        assert callable(get_autorag_adapter)

    def test_get_cost_tracker_importable(self) -> None:
        """[P0] get_cost_tracker import 가능."""
        from app.dependencies import get_cost_tracker

        assert callable(get_cost_tracker)

    def test_get_db_session_importable(self) -> None:
        """[P0] get_db_session import 가능."""
        from app.dependencies import get_db_session

        assert callable(get_db_session)
