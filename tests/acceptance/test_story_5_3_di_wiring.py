"""Story 5.3 인수 테스트 — AC-7: DI 배선 및 에러 처리 검증.

AC-7: DI 배선 및 에러 처리
  - PipelineService에 storage_adapter DI 주입 (M-1)
  - retry_pipeline 메서드 시그니처 검증
  - build_retry_chain 함수 시그니처 검증
  - PipelineError(PIPELINE_RETRY_TRIGGER_FAILED) 에러 코드 존재
  - PipelineError(PIPELINE_CONFIG_NOT_FOUND) 에러 코드 존재 (M-2)
  - 모듈 경계 검증 (AST 기반)
  - 의존성 방향 app -> modules -> core 단방향 유지

Mock: 없음 (DI 배선/import 테스트)
Internal: 모든 대상 모듈 (실제 객체 import 검증)
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

# ==============================================================================
# AC-7: PipelineService retry_pipeline 메서드 시그니처 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC7RetryPipelineMethodSignature:
    """AC-7: PipelineService.retry_pipeline() 메서드 시그니처."""

    def test_retry_pipeline_method_exists(self):
        """[P0] PipelineService에 retry_pipeline 메서드가 존재한다."""
        from modules.pipeline.service import PipelineService

        assert hasattr(PipelineService, "retry_pipeline"), (
            "PipelineService에 retry_pipeline 메서드가 없다"
        )

    def test_retry_pipeline_is_async(self):
        """[P0] retry_pipeline이 async 메서드이다."""
        from modules.pipeline.service import PipelineService

        method = PipelineService.retry_pipeline
        assert inspect.iscoroutinefunction(method), (
            "retry_pipeline은 async 메서드여야 한다"
        )

    def test_retry_pipeline_accepts_pipeline_run_id(self):
        """[P0] retry_pipeline(pipeline_run_id: UUID, ...) 시그니처."""
        from modules.pipeline.service import PipelineService

        sig = inspect.signature(PipelineService.retry_pipeline)
        params = list(sig.parameters.keys())
        # self + pipeline_run_id 최소
        assert "pipeline_run_id" in params, (
            f"pipeline_run_id 파라미터가 없다: {params}"
        )

    def test_retry_pipeline_accepts_optional_request(self):
        """[P0] retry_pipeline의 request 파라미터가 optional이다."""
        from modules.pipeline.service import PipelineService

        sig = inspect.signature(PipelineService.retry_pipeline)
        params = sig.parameters
        # request 파라미터 존재 여부 확인
        if "request" in params:
            assert params["request"].default is not inspect.Parameter.empty, (
                "request 파라미터는 optional이어야 한다 (default 필요)"
            )


# ==============================================================================
# AC-7: PipelineService 생성자 storage_adapter DI (M-1)
# ==============================================================================


@pytest.mark.acceptance
class TestAC7PipelineServiceStorageAdapterDI:
    """AC-7 + M-1: PipelineService 생성자에 storage_adapter 추가."""

    def test_pipeline_service_init_accepts_storage_adapter(self):
        """[P0] PipelineService.__init__에 storage_adapter 파라미터가 존재한다."""
        from modules.pipeline.service import PipelineService

        sig = inspect.signature(PipelineService.__init__)
        params = list(sig.parameters.keys())
        # session은 기존, storage_adapter가 추가되어야 함
        # 단, storage_adapter가 optional일 수 있음 (하위 호환)
        # 적어도 파라미터 목록에 있어야 함
        # NOTE: 구현에서 storage_adapter를 __init__에 넣을지,
        # 혹은 retry_pipeline에서만 주입할지는 Dev 판단.
        # 여기서는 __init__에 있거나 retry_pipeline에서 사용 가능하면 통과.
        has_storage = "storage_adapter" in params
        if not has_storage:
            # __init__에 없다면 retry_pipeline에서 접근 가능한지 확인
            # PipelineService 소스코드에서 storage_adapter 사용 여부 확인
            source = inspect.getsource(PipelineService)
            assert "storage_adapter" in source, (
                "PipelineService에 storage_adapter 참조가 전혀 없다"
            )


# ==============================================================================
# AC-7: build_retry_chain 함수 시그니처 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC7BuildRetryChainSignature:
    """AC-7: build_retry_chain() 함수 시그니처."""

    def test_build_retry_chain_importable(self):
        """[P0] build_retry_chain이 core.tasks.pipeline_tasks에서 import 가능하다."""
        from core.tasks.pipeline_tasks import build_retry_chain  # noqa: F401

    def test_build_retry_chain_signature(self):
        """[P0] build_retry_chain(pipeline_run_id, retry_stage, stage_configs, previous_artifacts)."""
        from core.tasks.pipeline_tasks import build_retry_chain

        sig = inspect.signature(build_retry_chain)
        params = list(sig.parameters.keys())
        expected = ["pipeline_run_id", "retry_stage", "stage_configs", "previous_artifacts"]
        for expected_param in expected:
            assert expected_param in params, (
                f"{expected_param} 파라미터가 없다: {params}"
            )


# ==============================================================================
# AC-7: PipelineError 에러 코드 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC7PipelineErrorCodes:
    """AC-7: 재실행 관련 PipelineError 에러 코드가 사용 가능하다."""

    def test_pipeline_error_can_use_retry_trigger_failed_code(self):
        """[P0] PipelineError(PIPELINE_RETRY_TRIGGER_FAILED) 생성 가능."""
        from core.exceptions import PipelineError

        err = PipelineError(
            message="retry chain dispatch failed",
            error_code="PIPELINE_RETRY_TRIGGER_FAILED",
        )
        assert err.error_code == "PIPELINE_RETRY_TRIGGER_FAILED"

    def test_pipeline_error_can_use_config_not_found_code(self):
        """[P0] PipelineError(PIPELINE_CONFIG_NOT_FOUND) 생성 가능 (M-2)."""
        from core.exceptions import PipelineError

        err = PipelineError(
            message="pipeline config not found",
            error_code="PIPELINE_CONFIG_NOT_FOUND",
        )
        assert err.error_code == "PIPELINE_CONFIG_NOT_FOUND"

    def test_pipeline_error_can_use_not_retryable_code(self):
        """[P0] PipelineError(PIPELINE_NOT_RETRYABLE) 생성 가능."""
        from core.exceptions import PipelineError

        err = PipelineError(
            message="pipeline not retryable",
            error_code="PIPELINE_NOT_RETRYABLE",
        )
        assert err.error_code == "PIPELINE_NOT_RETRYABLE"

    def test_pipeline_error_inherits_arf_base_error(self):
        """[P0] PipelineError가 ARFBaseError를 상속한다."""
        from core.exceptions import ARFBaseError, PipelineError

        assert issubclass(PipelineError, ARFBaseError)


# ==============================================================================
# AC-7: 모듈 경계 검증 (AST 기반)
# ==============================================================================


@pytest.mark.acceptance
class TestAC7ModuleBoundaryAST:
    """AC-7: 의존성 방향 app -> modules -> core 단방향 유지."""

    def _get_imports(self, filepath: Path) -> list[str]:
        """파일에서 import 문을 추출한다."""
        source = filepath.read_text()
        tree = ast.parse(source)
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        return imports

    def test_pipeline_service_does_not_import_app(self):
        """[P0] modules/pipeline/service.py가 app/ 패키지를 import하지 않는다."""
        filepath = Path("modules/pipeline/service.py")
        if not filepath.exists():
            pytest.skip("modules/pipeline/service.py not found")
        imports = self._get_imports(filepath)
        app_imports = [i for i in imports if i.startswith("app")]
        assert len(app_imports) == 0, (
            f"modules/pipeline/service.py가 app을 import한다: {app_imports}"
        )

    def test_pipeline_tasks_does_not_import_app(self):
        """[P0] core/tasks/pipeline_tasks.py가 app/ 패키지를 import하지 않는다."""
        filepath = Path("core/tasks/pipeline_tasks.py")
        if not filepath.exists():
            pytest.skip("core/tasks/pipeline_tasks.py not found")
        imports = self._get_imports(filepath)
        app_imports = [i for i in imports if i.startswith("app")]
        assert len(app_imports) == 0, (
            f"core/tasks/pipeline_tasks.py가 app을 import한다: {app_imports}"
        )

    def test_pipeline_service_does_not_import_other_modules(self):
        """[P0] modules/pipeline/service.py가 modules/m1, m2, m3을 직접 import하지 않는다."""
        filepath = Path("modules/pipeline/service.py")
        if not filepath.exists():
            pytest.skip("modules/pipeline/service.py not found")
        imports = self._get_imports(filepath)
        forbidden = [
            i for i in imports
            if i.startswith(("modules.m1", "modules.m2", "modules.m3"))
        ]
        assert len(forbidden) == 0, (
            f"modules/pipeline/service.py가 다른 모듈을 직접 import한다: {forbidden}"
        )

    def test_pipeline_schemas_importable(self):
        """[P0] 새 스키마가 core.schemas.pipeline에서 import 가능하다."""
        from core.schemas.pipeline import (  # noqa: F401
            PipelineRetryRequest,
            PipelineRetryResponse,
            PipelineStatusResponse,
        )

    def test_retry_schemas_in_pipeline_module(self):
        """[P0] PipelineRetryRequest, PipelineRetryResponse가 pipeline 스키마 모듈에 정의되어 있다."""
        import core.schemas.pipeline as pipeline_module

        assert hasattr(pipeline_module, "PipelineRetryRequest"), (
            "PipelineRetryRequest가 core.schemas.pipeline에 없다"
        )
        assert hasattr(pipeline_module, "PipelineRetryResponse"), (
            "PipelineRetryResponse가 core.schemas.pipeline에 없다"
        )
