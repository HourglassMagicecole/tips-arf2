"""성능 계측 유틸리티 단위 테스트.

measure_time 컨텍스트 매니저와 measure_performance 데코레이터를 검증한다.

Mock 허용 범위:
- structlog 로거: 허용 (로그 출력 검증용)
- time.perf_counter: 허용 (시간 제어용)
"""

from unittest.mock import patch

import pytest

from core.middleware.performance import (
    TimerResult,
    measure_performance,
    measure_time,
)


class TestTimerResult:
    """TimerResult 데이터 클래스 검증."""

    def test_timer_result_has_operation(self) -> None:
        """TimerResult에 operation 속성이 있는지 검증."""
        timer = TimerResult(operation="test_op", category="system")
        assert timer.operation == "test_op"

    def test_timer_result_has_category(self) -> None:
        """TimerResult에 category 속성이 있는지 검증."""
        timer = TimerResult(operation="test_op", category="llm")
        assert timer.category == "llm"

    def test_timer_result_elapsed_default_zero(self) -> None:
        """TimerResult의 elapsed 기본값이 0.0인지 검증."""
        timer = TimerResult(operation="test_op", category="system")
        assert timer.elapsed == 0.0


class TestMeasureTime:
    """measure_time 비동기 컨텍스트 매니저 테스트."""

    @pytest.mark.asyncio
    async def test_elapsed_is_positive(self) -> None:
        """경과 시간이 양수인지 검증."""
        async with measure_time("test_op") as timer:
            pass  # 최소 실행 시간
        assert timer.elapsed > 0

    @pytest.mark.asyncio
    async def test_elapsed_attribute_exists(self) -> None:
        """timer.elapsed 속성이 존재하는지 검증."""
        async with measure_time("test_op") as timer:
            pass
        assert hasattr(timer, "elapsed")

    @pytest.mark.asyncio
    async def test_logs_performance_measurement_event(self) -> None:
        """structlog performance_measurement 이벤트가 출력되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("test_op") as _timer:
                pass
            mock_logger.info.assert_called_once()
            call_args = mock_logger.info.call_args
            assert call_args[0][0] == "performance_measurement"

    @pytest.mark.asyncio
    async def test_log_contains_operation_field(self) -> None:
        """로그에 operation 필드가 포함되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("my_operation") as _timer:
                pass
            call_kwargs = mock_logger.info.call_args[1]
            assert call_kwargs["operation"] == "my_operation"

    @pytest.mark.asyncio
    async def test_log_contains_elapsed_seconds_field(self) -> None:
        """로그에 elapsed_seconds 필드가 포함되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("test_op") as _timer:
                pass
            call_kwargs = mock_logger.info.call_args[1]
            assert "elapsed_seconds" in call_kwargs
            assert isinstance(call_kwargs["elapsed_seconds"], float)

    @pytest.mark.asyncio
    async def test_log_contains_category_field(self) -> None:
        """로그에 category 필드가 포함되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("test_op", category="llm") as _timer:
                pass
            call_kwargs = mock_logger.info.call_args[1]
            assert call_kwargs["category"] == "llm"

    @pytest.mark.asyncio
    async def test_default_category_is_system(self) -> None:
        """category 기본값이 'system'인지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("test_op") as _timer:
                pass
            call_kwargs = mock_logger.info.call_args[1]
            assert call_kwargs["category"] == "system"

    @pytest.mark.asyncio
    async def test_category_llm_recorded_correctly(self) -> None:
        """category 'llm' 지정 시 올바르게 기록되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:
            async with measure_time("llm_call", category="llm") as _timer:
                pass
            call_kwargs = mock_logger.info.call_args[1]
            assert call_kwargs["category"] == "llm"


class TestMeasurePerformanceDecorator:
    """measure_performance 데코레이터 테스트."""

    def test_sync_function_returns_correct_value(self) -> None:
        """동기 함수에 적용 시 반환값이 변경되지 않는지 검증."""

        @measure_performance(operation="sync_op", category="system")
        def sync_func() -> str:
            return "sync_result"

        result = sync_func()
        assert result == "sync_result"

    @pytest.mark.asyncio
    async def test_async_function_returns_correct_value(self) -> None:
        """비동기 함수에 적용 시 반환값이 변경되지 않는지 검증."""

        @measure_performance(operation="async_op", category="system")
        async def async_func() -> str:
            return "async_result"

        result = await async_func()
        assert result == "async_result"

    def test_sync_function_logs_event(self) -> None:
        """동기 함수 적용 시 structlog 이벤트가 출력되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:

            @measure_performance(operation="sync_op", category="system")
            def sync_func() -> str:
                return "result"

            sync_func()
            mock_logger.info.assert_called_once()
            call_args = mock_logger.info.call_args
            assert call_args[0][0] == "performance_measurement"

    @pytest.mark.asyncio
    async def test_async_function_logs_event(self) -> None:
        """비동기 함수 적용 시 structlog 이벤트가 출력되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:

            @measure_performance(operation="async_op", category="llm")
            async def async_func() -> str:
                return "result"

            await async_func()
            mock_logger.info.assert_called_once()
            call_kwargs = mock_logger.info.call_args[1]
            assert call_kwargs["category"] == "llm"

    def test_sync_exception_still_logs(self) -> None:
        """동기 함수에서 예외 발생 시에도 시간 측정이 기록되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:

            @measure_performance(operation="failing_op", category="system")
            def failing_func() -> None:
                raise ValueError("test error")

            with pytest.raises(ValueError, match="test error"):
                failing_func()

            mock_logger.info.assert_called_once()

    @pytest.mark.asyncio
    async def test_async_exception_still_logs(self) -> None:
        """비동기 함수에서 예외 발생 시에도 시간 측정이 기록되는지 검증."""
        with patch("core.middleware.performance.logger") as mock_logger:

            @measure_performance(operation="failing_async_op", category="system")
            async def failing_async_func() -> None:
                raise ValueError("async test error")

            with pytest.raises(ValueError, match="async test error"):
                await failing_async_func()

            mock_logger.info.assert_called_once()

    def test_decorator_preserves_function_name(self) -> None:
        """데코레이터가 원래 함수명을 보존하는지 검증."""

        @measure_performance(operation="op", category="system")
        def my_function() -> None:
            pass

        assert my_function.__name__ == "my_function"

    @pytest.mark.asyncio
    async def test_decorator_preserves_async_function_name(self) -> None:
        """데코레이터가 비동기 함수명을 보존하는지 검증."""

        @measure_performance(operation="op", category="system")
        async def my_async_function() -> None:
            pass

        assert my_async_function.__name__ == "my_async_function"
