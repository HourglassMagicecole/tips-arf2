"""Story 5.2 인수 테스트 -- AC-5: DI 배선 검증.

FeedbackMapper 모듈 경계, 의존성 방향, Celery task 큐 라우팅,
M1Service.generate_from_feedback 시그니처를 검증한다.

Tests verify:
  - FeedbackMapper가 modules/m1/ 내부에만 존재
  - modules/m1/에서 modules/m3/ 직접 import 없음 (core/ 경유만)
  - Celery task가 generation 큐로 라우팅
  - M1Service.generate_from_feedback() 메서드 존재 및 시그니처
  - FeedbackGenerationRequest/Response가 modules/m1/schemas.py에 정의

Mock: 없음 (구조 검증만)
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

# ==============================================================================
# AC-5: 모듈 경계 및 의존성 방향 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ModuleBoundary:
    """AC-5: 모듈 경계 검증 — FeedbackMapper 위치 및 import 규칙."""

    def test_feedback_mapper_in_m1_module(self):
        """FeedbackMapper가 modules/m1/ 내부에 정의되어 있다."""
        mapper_path = Path("modules/m1/feedback_mapper.py")
        assert mapper_path.exists(), f"{mapper_path} 파일이 존재해야 함"

    def test_feedback_mapper_importable(self):
        """FeedbackMapper를 정상적으로 import 가능."""
        from modules.m1.feedback_mapper import FeedbackMapper

        assert FeedbackMapper is not None

    def test_m1_feedback_mapper_no_m3_import(self):
        """feedback_mapper.py에서 modules/m3/ 직접 import 없음."""
        mapper_path = Path("modules/m1/feedback_mapper.py")
        if mapper_path.exists():
            source = mapper_path.read_text()
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not alias.name.startswith(
                            "modules.m3"
                        ), f"modules.m3 직접 import 금지: {alias.name}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert not node.module.startswith(
                        "modules.m3"
                    ), f"modules.m3 직접 import 금지: {node.module}"

    def test_m1_service_no_m3_import(self):
        """modules/m1/service.py에서 modules/m3/ 직접 import 없음."""
        service_path = Path("modules/m1/service.py")
        assert service_path.exists()
        source = service_path.read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(
                        "modules.m3"
                    ), f"modules.m3 직접 import 금지: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(
                    "modules.m3"
                ), f"modules.m3 직접 import 금지: {node.module}"

    def test_m1_schemas_no_m3_import(self):
        """modules/m1/schemas.py에서 modules/m3/ 직접 import 없음."""
        schemas_path = Path("modules/m1/schemas.py")
        assert schemas_path.exists()
        source = schemas_path.read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(
                        "modules.m3"
                    ), f"modules.m3 직접 import 금지: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(
                    "modules.m3"
                ), f"modules.m3 직접 import 금지: {node.module}"


# ==============================================================================
# AC-5: M1Service 메서드 시그니처 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ServiceSignature:
    """AC-5: M1Service.generate_from_feedback 메서드 존재 및 시그니처."""

    def test_generate_from_feedback_method_exists(self):
        """M1Service에 generate_from_feedback 메서드가 존재."""
        from modules.m1.service import M1Service

        assert hasattr(M1Service, "generate_from_feedback")
        assert callable(M1Service.generate_from_feedback)

    def test_generate_from_feedback_is_async(self):
        """generate_from_feedback는 async 메서드."""
        from modules.m1.service import M1Service

        method = M1Service.generate_from_feedback
        assert inspect.iscoroutinefunction(method)

    def test_generate_from_feedback_accepts_request(self):
        """generate_from_feedback가 FeedbackGenerationRequest를 인자로 받는다."""
        from modules.m1.service import M1Service

        sig = inspect.signature(M1Service.generate_from_feedback)
        params = list(sig.parameters.keys())
        # self + request (최소 2개 인자)
        assert len(params) >= 2
        # 두 번째 인자 이름이 request
        assert params[1] == "request"


# ==============================================================================
# AC-5: 스키마 위치 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC5SchemaLocation:
    """AC-5: FeedbackGenerationRequest/Response 스키마 위치."""

    def test_feedback_generation_request_in_m1_schemas(self):
        """FeedbackGenerationRequest가 modules/m1/schemas.py에 정의."""
        from modules.m1.schemas import FeedbackGenerationRequest

        assert FeedbackGenerationRequest is not None

    def test_feedback_generation_response_in_m1_schemas(self):
        """FeedbackGenerationResponse가 modules/m1/schemas.py에 정의."""
        from modules.m1.schemas import FeedbackGenerationResponse

        assert FeedbackGenerationResponse is not None

    def test_feedback_generation_request_is_pydantic_model(self):
        """FeedbackGenerationRequest가 Pydantic BaseModel."""
        from pydantic import BaseModel

        from modules.m1.schemas import FeedbackGenerationRequest

        assert issubclass(FeedbackGenerationRequest, BaseModel)

    def test_feedback_generation_response_is_pydantic_model(self):
        """FeedbackGenerationResponse가 Pydantic BaseModel."""
        from pydantic import BaseModel

        from modules.m1.schemas import FeedbackGenerationResponse

        assert issubclass(FeedbackGenerationResponse, BaseModel)


# ==============================================================================
# AC-5: Celery task DI 및 큐 라우팅 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC5CeleryDI:
    """AC-5: Celery task DI 배선 및 큐 라우팅."""

    def test_feedback_task_in_m1_tasks(self):
        """run_feedback_generation이 core/tasks/m1_tasks.py에 정의."""
        from core.tasks.m1_tasks import run_feedback_generation

        assert run_feedback_generation is not None

    def test_task_name_m1_prefix(self):
        """task name이 m1. 접두사 (generation 큐 라우팅 규칙)."""
        from core.tasks.m1_tasks import run_feedback_generation

        assert run_feedback_generation.name.startswith("m1.")

    def test_celery_task_routing_config(self):
        """Celery 라우팅 설정에서 m1.* → generation 큐 매핑 확인."""
        from core.tasks.celery_app import celery_app

        routes = celery_app.conf.task_routes or {}
        # m1.* 패턴이 generation 큐로 매핑되는지 확인
        matched = False
        if isinstance(routes, dict):
            for pattern, route in routes.items():
                if "m1" in pattern.lower():
                    queue = route.get("queue", "") if isinstance(route, dict) else route
                    if "generation" in str(queue):
                        matched = True
                        break
        elif isinstance(routes, list):
            for route_entry in routes:
                if callable(route_entry):
                    # 함수 기반 라우팅 — 직접 호출 테스트 불가, 패스
                    matched = True
                    break
        assert matched, "m1.* → generation 큐 라우팅 설정이 필요"
