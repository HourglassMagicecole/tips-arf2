"""app/error_handlers.py 단위 테스트.

_get_status_code 함수의 예외 클래스별 HTTP 상태 코드 매핑을 검증한다.
TDD RED 단계: 이 테스트는 구현 전에 작성되어 실패해야 한다.
"""

import pytest


class TestGetStatusCode:
    """_get_status_code 함수 테스트."""

    def test_cost_limit_exceeded_returns_429(self) -> None:
        """CostLimitExceededError → 429."""
        from app.error_handlers import _get_status_code
        from core.exceptions import CostLimitExceededError

        exc = CostLimitExceededError(message="over", error_code="COST")
        assert _get_status_code(exc) == 429

    def test_storage_error_returns_502(self) -> None:
        """StorageError → 502."""
        from app.error_handlers import _get_status_code
        from core.exceptions import StorageError

        exc = StorageError(message="s3 down", error_code="STORAGE")
        assert _get_status_code(exc) == 502

    def test_external_service_error_returns_502(self) -> None:
        """ExternalServiceError → 502."""
        from app.error_handlers import _get_status_code
        from core.exceptions import ExternalServiceError

        exc = ExternalServiceError(message="ext", error_code="EXT")
        assert _get_status_code(exc) == 502

    @pytest.mark.parametrize(
        "exc_name",
        [
            "PromptfooExecutionError",
            "PromptfooTimeoutError",
            "LLMAPIError",
        ],
    )
    def test_external_service_subtypes_return_502(self, exc_name: str) -> None:
        """ExternalServiceError 하위 타입(PromptfooExecutionError 등) → 502."""
        import core.exceptions as exc_module
        from app.error_handlers import _get_status_code

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(message="test", error_code="TEST")
        assert _get_status_code(exc) == 502

    @pytest.mark.parametrize(
        "exc_name",
        [
            "DataGenerationError",
            "ValidationError",
            "EvaluationError",
            "RedTeamError",
            "OptimizationError",
            "PipelineError",
        ],
    )
    def test_module_exceptions_return_400(self, exc_name: str) -> None:
        """모듈별 예외(DataGenerationError 등) → 400."""
        import core.exceptions as exc_module
        from app.error_handlers import _get_status_code

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(message="test", error_code="TEST")
        assert _get_status_code(exc) == 400

    def test_arfbaseerror_returns_400(self) -> None:
        """ARFBaseError 직접 인스턴스 → 400 (기본값)."""
        from app.error_handlers import _get_status_code
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="base", error_code="BASE")
        assert _get_status_code(exc) == 400


class TestRegisterErrorHandlersImportable:
    """register_error_handlers 임포트 가능 여부 테스트."""

    def test_importable(self) -> None:
        """register_error_handlers가 임포트 가능하다."""
        from app.error_handlers import register_error_handlers

        assert callable(register_error_handlers)
