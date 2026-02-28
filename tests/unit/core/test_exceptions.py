"""core/exceptions.py 단위 테스트.

ARFBaseError 최상위 예외와 모듈별/인프라 예외 클래스 계층을 검증한다.
TDD RED 단계: 이 테스트는 구현 전에 작성되어 실패해야 한다.
"""

import pytest


class TestARFBaseError:
    """ARFBaseError 최상위 예외 클래스 테스트."""

    def test_inherits_from_exception(self) -> None:
        """ARFBaseError는 Exception을 상속한다."""
        from core.exceptions import ARFBaseError

        assert issubclass(ARFBaseError, Exception)

    def test_fields_stored_correctly(self) -> None:
        """message, error_code, details 필드가 올바르게 저장된다."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(
            message="test error",
            error_code="TEST_ERROR",
            details={"key": "value"},
        )
        assert exc.message == "test error"
        assert exc.error_code == "TEST_ERROR"
        assert exc.details == {"key": "value"}

    def test_details_defaults_to_empty_dict(self) -> None:
        """details를 전달하지 않으면 빈 dict가 기본값이다."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="test", error_code="TEST")
        assert exc.details == {}
        assert isinstance(exc.details, dict)

    def test_details_none_becomes_empty_dict(self) -> None:
        """details=None을 명시적으로 전달하면 빈 dict로 변환된다."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="test", error_code="TEST", details=None)
        assert exc.details == {}

    def test_str_equals_message(self) -> None:
        """str(exc)는 message와 동일하다."""
        from core.exceptions import ARFBaseError

        exc = ARFBaseError(message="something went wrong", error_code="ERR")
        assert str(exc) == "something went wrong"

    def test_can_be_raised_and_caught(self) -> None:
        """ARFBaseError를 raise하고 except로 잡을 수 있다."""
        from core.exceptions import ARFBaseError

        with pytest.raises(ARFBaseError) as exc_info:
            raise ARFBaseError(message="raised", error_code="RAISED")
        assert exc_info.value.message == "raised"


class TestModuleExceptions:
    """모듈별 예외 6개 테스트."""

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
    def test_is_arfbaseerror_subclass(self, exc_name: str) -> None:
        """모듈별 예외는 ARFBaseError의 하위 클래스이다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        assert issubclass(exc_cls, exc_module.ARFBaseError)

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
    def test_instance_isinstance_of_arfbaseerror(self, exc_name: str) -> None:
        """모듈별 예외 인스턴스는 ARFBaseError의 isinstance이다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(message="test", error_code="TEST")
        assert isinstance(exc, exc_module.ARFBaseError)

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
    def test_inherits_fields(self, exc_name: str) -> None:
        """모듈별 예외는 message, error_code, details 필드를 상속한다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(
            message="module error",
            error_code="MOD_ERR",
            details={"step": "test"},
        )
        assert exc.message == "module error"
        assert exc.error_code == "MOD_ERR"
        assert exc.details == {"step": "test"}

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
    def test_not_external_service_error_subclass(self, exc_name: str) -> None:
        """모듈별 예외는 ExternalServiceError의 하위 클래스가 아니다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        assert not issubclass(exc_cls, exc_module.ExternalServiceError)


class TestInfraExceptions:
    """인프라 예외 6개 테스트."""

    @pytest.mark.parametrize(
        "exc_name",
        [
            "StorageError",
            "ExternalServiceError",
            "PromptfooExecutionError",
            "PromptfooTimeoutError",
            "LLMAPIError",
            "CostLimitExceededError",
        ],
    )
    def test_is_arfbaseerror_subclass(self, exc_name: str) -> None:
        """인프라 예외는 ARFBaseError의 하위 클래스이다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        assert issubclass(exc_cls, exc_module.ARFBaseError)

    @pytest.mark.parametrize(
        "exc_name",
        [
            "StorageError",
            "ExternalServiceError",
            "PromptfooExecutionError",
            "PromptfooTimeoutError",
            "LLMAPIError",
            "CostLimitExceededError",
        ],
    )
    def test_instance_isinstance_of_arfbaseerror(self, exc_name: str) -> None:
        """인프라 예외 인스턴스는 ARFBaseError의 isinstance이다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(message="test", error_code="TEST")
        assert isinstance(exc, exc_module.ARFBaseError)


class TestTwoLevelInheritance:
    """ExternalServiceError 2단계 상속 테스트."""

    @pytest.mark.parametrize(
        "exc_name",
        [
            "PromptfooExecutionError",
            "PromptfooTimeoutError",
            "LLMAPIError",
        ],
    )
    def test_is_external_service_error_subclass(self, exc_name: str) -> None:
        """PromptfooExecutionError, PromptfooTimeoutError, LLMAPIError는 ExternalServiceError 하위이다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        assert issubclass(exc_cls, exc_module.ExternalServiceError)

    @pytest.mark.parametrize(
        "exc_name",
        [
            "PromptfooExecutionError",
            "PromptfooTimeoutError",
            "LLMAPIError",
        ],
    )
    def test_instance_isinstance_of_external_service_error(self, exc_name: str) -> None:
        """2단계 상속 인스턴스도 ExternalServiceError isinstance 체크를 통과한다."""
        import core.exceptions as exc_module

        exc_cls = getattr(exc_module, exc_name)
        exc = exc_cls(message="test", error_code="TEST")
        assert isinstance(exc, exc_module.ExternalServiceError)


class TestCostLimitExceededErrorInheritance:
    """CostLimitExceededError는 ExternalServiceError가 아님을 검증."""

    def test_not_external_service_error(self) -> None:
        """CostLimitExceededError는 ExternalServiceError의 하위 클래스가 아니다."""
        from core.exceptions import CostLimitExceededError, ExternalServiceError

        assert not issubclass(CostLimitExceededError, ExternalServiceError)

    def test_instance_not_external_service_error(self) -> None:
        """CostLimitExceededError 인스턴스는 ExternalServiceError isinstance가 아니다."""
        from core.exceptions import CostLimitExceededError, ExternalServiceError

        exc = CostLimitExceededError(message="cost", error_code="COST")
        assert not isinstance(exc, ExternalServiceError)

    def test_is_direct_arfbaseerror_subclass(self) -> None:
        """CostLimitExceededError는 ARFBaseError를 직접 상속한다."""
        from core.exceptions import ARFBaseError, CostLimitExceededError

        assert issubclass(CostLimitExceededError, ARFBaseError)
        assert CostLimitExceededError.__bases__ == (ARFBaseError,)


class TestExceptCatchAll:
    """except ARFBaseError로 모든 예외를 잡을 수 있는지 테스트."""

    def test_all_12_exceptions_caught_by_arfbaseerror(self) -> None:
        """12개 예외 클래스 모두 except ARFBaseError로 잡힌다."""
        from core.exceptions import (
            ARFBaseError,
            CostLimitExceededError,
            DataGenerationError,
            EvaluationError,
            ExternalServiceError,
            LLMAPIError,
            OptimizationError,
            PipelineError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            RedTeamError,
            StorageError,
            ValidationError,
        )

        all_classes = [
            DataGenerationError,
            ValidationError,
            EvaluationError,
            RedTeamError,
            OptimizationError,
            PipelineError,
            StorageError,
            ExternalServiceError,
            PromptfooExecutionError,
            PromptfooTimeoutError,
            LLMAPIError,
            CostLimitExceededError,
        ]
        for exc_cls in all_classes:
            caught = False
            try:
                raise exc_cls(message="test", error_code="TEST")
            except ARFBaseError:
                caught = True
            assert caught, f"{exc_cls.__name__}이 ARFBaseError로 잡히지 않았다"
