"""Story 4.8 인수 테스트 -- DI 배선 검증.

DI 배선 검증:
    - TrialProgressEntry, OptimizationProgressResponse 스키마 import 가능 + 필드 검증
    - get_optimization_status 엔드포인트가 celery_app을 사용
    - M3 관련 의존성 배선 (get_m3_service, celery_app)
    - create_trial_progress_chart 함수 import 가능
    - ADR-003 import 제한 준수 (cross-module import 금지)
    - Celery 태스크 meta 키 호환성

TDD Red Phase: TrialProgressEntry, OptimizationProgressResponse, create_trial_progress_chart가
미구현이므로 ImportError로 실패.
AI-P2: Mock 미사용 (순수 import/구조 검증).
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# 스키마 DI 배선 검증: TrialProgressEntry
# ==============================================================================


@pytest.mark.acceptance
class TestDITrialProgressEntry:
    """DI: TrialProgressEntry 스키마 존재 및 필드 검증."""

    def test_importable(self):
        """[P0] TrialProgressEntry가 modules.m3.schemas에서 import 가능하다."""
        from modules.m3.schemas import TrialProgressEntry

        assert inspect.isclass(TrialProgressEntry)

    def test_has_trial_id_field(self):
        """[P0] TrialProgressEntry에 trial_id 필드가 있다."""
        from modules.m3.schemas import TrialProgressEntry

        fields = TrialProgressEntry.model_fields
        assert "trial_id" in fields

    def test_has_metrics_field(self):
        """[P0] TrialProgressEntry에 metrics 필드가 있다."""
        from modules.m3.schemas import TrialProgressEntry

        fields = TrialProgressEntry.model_fields
        assert "metrics" in fields

    def test_has_status_field(self):
        """[P0] TrialProgressEntry에 status 필드가 있다."""
        from modules.m3.schemas import TrialProgressEntry

        fields = TrialProgressEntry.model_fields
        assert "status" in fields

    def test_is_pydantic_base_model(self):
        """[P0] TrialProgressEntry는 pydantic BaseModel의 서브클래스이다."""
        from pydantic import BaseModel

        from modules.m3.schemas import TrialProgressEntry

        assert issubclass(TrialProgressEntry, BaseModel)


# ==============================================================================
# 스키마 DI 배선 검증: OptimizationProgressResponse
# ==============================================================================


@pytest.mark.acceptance
class TestDIOptimizationProgressResponse:
    """DI: OptimizationProgressResponse 스키마 존재 및 필드 검증."""

    def test_importable(self):
        """[P0] OptimizationProgressResponse가 modules.m3.schemas에서 import 가능하다."""
        from modules.m3.schemas import OptimizationProgressResponse

        assert inspect.isclass(OptimizationProgressResponse)

    def test_has_task_id_field(self):
        """[P0] OptimizationProgressResponse에 task_id 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "task_id" in fields

    def test_has_state_field(self):
        """[P0] OptimizationProgressResponse에 state 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "state" in fields

    def test_has_current_trial_field(self):
        """[P0] OptimizationProgressResponse에 current_trial 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "current_trial" in fields

    def test_has_total_trials_field(self):
        """[P0] OptimizationProgressResponse에 total_trials 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "total_trials" in fields

    def test_has_trial_metrics_field(self):
        """[P0] OptimizationProgressResponse에 trial_metrics 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "trial_metrics" in fields

    def test_has_optimization_run_id_field(self):
        """[P0] OptimizationProgressResponse에 optimization_run_id 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "optimization_run_id" in fields

    def test_has_step_field(self):
        """[P0] OptimizationProgressResponse에 step 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "step" in fields

    def test_has_result_field(self):
        """[P0] OptimizationProgressResponse에 result 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "result" in fields

    def test_has_error_field(self):
        """[P0] OptimizationProgressResponse에 error 필드가 있다."""
        from modules.m3.schemas import OptimizationProgressResponse

        fields = OptimizationProgressResponse.model_fields
        assert "error" in fields

    def test_is_pydantic_base_model(self):
        """[P0] OptimizationProgressResponse는 pydantic BaseModel의 서브클래스이다."""
        from pydantic import BaseModel

        from modules.m3.schemas import OptimizationProgressResponse

        assert issubclass(OptimizationProgressResponse, BaseModel)


# ==============================================================================
# API 엔드포인트 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIEndpoint:
    """DI: get_optimization_status 엔드포인트 배선."""

    def test_optimization_status_route_exists(self):
        """[P0] /optimization/task/{task_id}/status 라우트가 m3 라우터에 등록되어 있다."""
        from app.api.v1.m3 import router

        paths = [route.path for route in router.routes if hasattr(route, "path")]
        assert "/optimization/task/{task_id}/status" in paths

    def test_optimization_status_is_get(self):
        """[P0] /optimization/task/{task_id}/status는 GET 메서드이다."""
        from app.api.v1.m3 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == "/optimization/task/{task_id}/status":
                assert "GET" in route.methods
                break

    def test_get_optimization_status_function_exists(self):
        """[P0] app.api.v1.m3에 get_optimization_status 함수가 존재한다."""
        from app.api.v1 import m3

        assert hasattr(m3, "get_optimization_status")
        assert callable(m3.get_optimization_status)

    def test_celery_app_imported_in_m3_endpoint(self):
        """[P0] app.api.v1.m3에서 celery_app이 import되어 있다."""
        import app.api.v1.m3 as m3_module

        assert hasattr(m3_module, "celery_app")


# ==============================================================================
# 차트 함수 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIChartFunction:
    """DI: create_trial_progress_chart 함수 존재."""

    def test_function_importable(self):
        """[P0] create_trial_progress_chart가 frontend.components.charts에서 import 가능하다."""
        from frontend.components.charts import create_trial_progress_chart

        assert callable(create_trial_progress_chart)

    def test_function_accepts_list_param(self):
        """[P0] create_trial_progress_chart 시그니처에 trial_metrics 파라미터가 있다."""
        from frontend.components.charts import create_trial_progress_chart

        sig = inspect.signature(create_trial_progress_chart)
        params = list(sig.parameters.keys())
        assert "trial_metrics" in params


# ==============================================================================
# DI 배선 검증: get_m3_service
# ==============================================================================


@pytest.mark.acceptance
class TestDIM3ServiceDI:
    """DI: get_m3_service DI 함수 검증."""

    def test_get_m3_service_function_exists(self):
        """[P0] app.dependencies에 get_m3_service 함수가 존재한다."""
        from app.dependencies import get_m3_service

        assert callable(get_m3_service)

    def test_m3_service_has_run_optimization(self):
        """[P0] M3Service에 run_optimization 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "run_optimization")
        assert callable(M3Service.run_optimization)


# ==============================================================================
# ADR-003 import 제한 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIImportRestrictions:
    """DI: ADR-003 의존성 방향 검증."""

    def test_no_m1_import_in_m3_schemas(self):
        """[P0] modules/m3/schemas.py에서 modules/m1을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m1" not in content
        assert "import modules.m1" not in content

    def test_no_m2_import_in_m3_schemas(self):
        """[P0] modules/m3/schemas.py에서 modules/m2을 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "schemas.py"
        content = source_file.read_text()
        assert "from modules.m2" not in content
        assert "import modules.m2" not in content

    def test_no_direct_autorag_import_in_m3_tasks(self):
        """[P0] core/tasks/m3_tasks.py에서 autorag를 직접 import하지 않는다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert "import autorag" not in content
        assert "from autorag" not in content

    def test_no_m1_import_in_m3_tasks(self):
        """[P0] core/tasks/m3_tasks.py에서 modules/m1를 import하지 않는다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert "from modules.m1" not in content
        assert "import modules.m1" not in content

    def test_no_m2_import_in_m3_tasks(self):
        """[P0] core/tasks/m3_tasks.py에서 modules/m2를 import하지 않는다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert "from modules.m2" not in content
        assert "import modules.m2" not in content


# ==============================================================================
# Celery 태스크 메타 키 호환성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDICeleryMetaKeys:
    """DI: Celery 태스크 meta 키 존재 검증 (정적 분석)."""

    def test_m3_tasks_uses_update_state(self):
        """[P0] core/tasks/m3_tasks.py에서 update_state를 호출한다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert "update_state" in content

    def test_m3_tasks_has_progress_state(self):
        """[P0] core/tasks/m3_tasks.py에서 state='PROGRESS'를 사용한다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert '"PROGRESS"' in content or "'PROGRESS'" in content

    def test_m3_tasks_has_step_key(self):
        """[P0] core/tasks/m3_tasks.py의 meta에 'step' 키가 존재한다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert '"step"' in content or "'step'" in content

    def test_m3_tasks_has_optimization_run_id_key(self):
        """[P0] core/tasks/m3_tasks.py의 meta에 'optimization_run_id' 키가 존재한다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m3_tasks.py"
        content = source_file.read_text()
        assert '"optimization_run_id"' in content or "'optimization_run_id'" in content
