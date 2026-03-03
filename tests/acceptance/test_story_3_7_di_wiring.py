"""Story 3.7 인수 테스트 — DI 배선 검증.

DI 배선 검증:
    - run_evaluation 함수가 core/tasks/m2_tasks.py에 존재
    - run_redteam 함수가 core/tasks/m2_tasks.py에 존재
    - 두 작업 모두 async가 아닌 sync (Celery Worker 환경)
    - GET /api/v1/m2/tasks/{task_id}/status 라우트 등록
    - POST /api/v1/m2/evaluate/async 라우트 등록
    - POST /api/v1/m2/redteam/async 라우트 등록
    - core/tasks/m2_tasks.py에서 modules/m3/ import 금지 (ADR-003)
    - app/api/v1/m2.py에서 modules/m3/ import 금지

스키마 검증:
    - TaskStatusResponse Pydantic 모델 존재 및 필드 검증
    - AsyncTaskSubmitResponse Pydantic 모델 존재 및 필드 검증
    - AsyncEvaluationRequest Pydantic 모델 존재 및 필드 검증
    - AsyncRedTeamRequest Pydantic 모델 존재 및 필드 검증
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Celery 작업 DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDICeleryTasksWiring:
    """DI: m2_tasks 모듈의 작업 함수 존재 및 속성 검증."""

    def test_m2_tasks_module_exists(self):
        """[P0] core/tasks/m2_tasks.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "core" / "tasks" / "m2_tasks.py").exists()

    def test_run_evaluation_importable(self):
        """[P0] run_evaluation이 core.tasks.m2_tasks에서 import 가능하다."""
        from core.tasks.m2_tasks import run_evaluation

        assert run_evaluation is not None

    def test_run_redteam_importable(self):
        """[P0] run_redteam이 core.tasks.m2_tasks에서 import 가능하다."""
        from core.tasks.m2_tasks import run_redteam

        assert run_redteam is not None

    def test_run_evaluation_is_sync(self):
        """[P0] run_evaluation은 async가 아닌 sync 함수이다 (Celery Worker 환경)."""
        from core.tasks.m2_tasks import run_evaluation

        # Celery task의 run 메서드 또는 __wrapped__를 확인
        # bind=True task의 경우 .run이 원래 함수
        if hasattr(run_evaluation, "run"):
            assert not inspect.iscoroutinefunction(run_evaluation.run)
        else:
            assert not inspect.iscoroutinefunction(run_evaluation)

    def test_run_redteam_is_sync(self):
        """[P0] run_redteam은 async가 아닌 sync 함수이다 (Celery Worker 환경)."""
        from core.tasks.m2_tasks import run_redteam

        if hasattr(run_redteam, "run"):
            assert not inspect.iscoroutinefunction(run_redteam.run)
        else:
            assert not inspect.iscoroutinefunction(run_redteam)

    def test_init_worker_deps_importable(self):
        """[AI-T1] init_m2_worker_deps 헬퍼가 import 가능하다."""
        from core.tasks.worker_deps import init_m2_worker_deps

        assert callable(init_m2_worker_deps)


# ==============================================================================
# API 라우트 DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIRoutesWiring:
    """DI: 비동기 API 라우트 등록 검증."""

    def test_task_status_route_exists(self):
        """[P0] GET /tasks/{task_id}/status 라우트가 m2 라우터에 등록되어 있다."""
        from app.api.v1.m2 import router

        route_paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                route_paths.append(route.path)

        assert "/tasks/{task_id}/status" in route_paths

    def test_evaluate_async_route_exists(self):
        """[P0] POST /evaluate/async 라우트가 m2 라우터에 등록되어 있다."""
        from app.api.v1.m2 import router

        route_paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                route_paths.append(route.path)

        assert "/evaluate/async" in route_paths

    def test_redteam_async_route_exists(self):
        """[P0] POST /redteam/async 라우트가 m2 라우터에 등록되어 있다."""
        from app.api.v1.m2 import router

        route_paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                route_paths.append(route.path)

        assert "/redteam/async" in route_paths

    def test_task_status_is_get_method(self):
        """[P0] /tasks/{task_id}/status는 GET 메서드이다."""
        from app.api.v1.m2 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == "/tasks/{task_id}/status":
                assert "GET" in route.methods
                return
        pytest.fail("Route /tasks/{task_id}/status not found")

    def test_evaluate_async_is_post_method(self):
        """[P0] /evaluate/async는 POST 메서드이다."""
        from app.api.v1.m2 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == "/evaluate/async":
                assert "POST" in route.methods
                return
        pytest.fail("Route /evaluate/async not found")

    def test_redteam_async_is_post_method(self):
        """[P0] /redteam/async는 POST 메서드이다."""
        from app.api.v1.m2 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == "/redteam/async":
                assert "POST" in route.methods
                return
        pytest.fail("Route /redteam/async not found")

    def test_m2_router_registered_in_v1(self):
        """[P0] m2_router가 v1_router에 /m2 prefix로 include되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "router.py"
        content = source_file.read_text()
        active_lines = [
            line
            for line in content.splitlines()
            if "m2" in line.lower() and "include_router" in line and not line.strip().startswith("#")
        ]
        assert len(active_lines) > 0, "app/api/router.py must include m2_router"


# ==============================================================================
# ADR-003 import 금지 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDIImportRestrictions:
    """DI: ADR-003 의존성 방향 준수 — cross-module import 금지."""

    def test_no_m3_import_in_m2_tasks(self):
        """[P0] core/tasks/m2_tasks.py에서 modules/m3/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m2_tasks.py"
        content = source_file.read_text()
        assert "modules.m3" not in content, "core/tasks/m2_tasks.py must NOT import modules/m3 (ADR-003)"
        assert "from modules.m3" not in content, "core/tasks/m2_tasks.py must NOT import from modules/m3"

    def test_no_m3_import_in_m2_api(self):
        """[P0] app/api/v1/m2.py에서 modules/m3/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m2.py"
        content = source_file.read_text()
        assert "modules.m3" not in content, "app/api/v1/m2.py must NOT import modules/m3 (ADR-003)"
        assert "from modules.m3" not in content, "app/api/v1/m2.py must NOT import from modules/m3"

    def test_no_m1_import_in_m2_tasks(self):
        """[P0] core/tasks/m2_tasks.py에서 modules/m1/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "core" / "tasks" / "m2_tasks.py"
        content = source_file.read_text()
        assert "modules.m1" not in content, "core/tasks/m2_tasks.py must NOT import modules/m1"
        assert "from modules.m1" not in content, "core/tasks/m2_tasks.py must NOT import from modules/m1"


# ==============================================================================
# 스키마 DI 배선 검증
# ==============================================================================


@pytest.mark.acceptance
class TestDISchemasWiring:
    """DI: Story 3.7에서 추가되는 스키마 존재 및 필드 검증."""

    def test_task_status_response_importable(self):
        """[P0] TaskStatusResponse가 import 가능하다."""
        from modules.m2.schemas import TaskStatusResponse

        assert inspect.isclass(TaskStatusResponse)

    def test_task_status_response_fields(self):
        """[P0] TaskStatusResponse에 task_id, state, progress, result, error 필드가 있다."""
        from modules.m2.schemas import TaskStatusResponse

        fields = TaskStatusResponse.model_fields
        assert "task_id" in fields
        assert "state" in fields
        assert "progress" in fields
        assert "result" in fields
        assert "error" in fields

    def test_async_task_submit_response_importable(self):
        """[P0] AsyncTaskSubmitResponse가 import 가능하다."""
        from modules.m2.schemas import AsyncTaskSubmitResponse

        assert inspect.isclass(AsyncTaskSubmitResponse)

    def test_async_task_submit_response_fields(self):
        """[P0] AsyncTaskSubmitResponse에 task_id, evaluation_run_id 필드가 있다."""
        from modules.m2.schemas import AsyncTaskSubmitResponse

        fields = AsyncTaskSubmitResponse.model_fields
        assert "task_id" in fields
        assert "evaluation_run_id" in fields

    def test_async_evaluation_request_importable(self):
        """[P0] AsyncEvaluationRequest가 import 가능하다."""
        from modules.m2.schemas import AsyncEvaluationRequest

        assert inspect.isclass(AsyncEvaluationRequest)

    def test_async_evaluation_request_has_experiment_id(self):
        """[P0] AsyncEvaluationRequest에 experiment_id 필드가 있다."""
        from modules.m2.schemas import AsyncEvaluationRequest

        fields = AsyncEvaluationRequest.model_fields
        assert "experiment_id" in fields

    def test_async_evaluation_request_has_suite_id(self):
        """[P0] AsyncEvaluationRequest에 suite_id 필드가 있다."""
        from modules.m2.schemas import AsyncEvaluationRequest

        fields = AsyncEvaluationRequest.model_fields
        assert "suite_id" in fields

    def test_async_evaluation_request_has_metric_names(self):
        """[P0] AsyncEvaluationRequest에 metric_names 필드가 있다."""
        from modules.m2.schemas import AsyncEvaluationRequest

        fields = AsyncEvaluationRequest.model_fields
        assert "metric_names" in fields

    def test_async_redteam_request_importable(self):
        """[P0] AsyncRedTeamRequest가 import 가능하다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        assert inspect.isclass(AsyncRedTeamRequest)

    def test_async_redteam_request_has_experiment_id(self):
        """[P0] AsyncRedTeamRequest에 experiment_id 필드가 있다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        fields = AsyncRedTeamRequest.model_fields
        assert "experiment_id" in fields

    def test_async_redteam_request_has_suite_id(self):
        """[P0] AsyncRedTeamRequest에 suite_id 필드가 있다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        fields = AsyncRedTeamRequest.model_fields
        assert "suite_id" in fields

    def test_async_redteam_request_has_categories(self):
        """[P0] AsyncRedTeamRequest에 categories 필드가 있다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        fields = AsyncRedTeamRequest.model_fields
        assert "categories" in fields

    def test_async_redteam_request_has_target_url(self):
        """[P0] AsyncRedTeamRequest에 target_url 필드가 있다."""
        from modules.m2.schemas import AsyncRedTeamRequest

        fields = AsyncRedTeamRequest.model_fields
        assert "target_url" in fields
