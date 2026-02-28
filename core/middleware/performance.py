"""성능 계측 유틸리티.

LLM API 호출 시간과 시스템 처리 시간을 분리 측정하기 위한
컨텍스트 매니저(measure_time)와 데코레이터(measure_performance)를 제공한다.

사용법 (컨텍스트 매니저):
    async with measure_time("operation_name", category="system") as timer:
        await some_operation()
    print(f"Elapsed: {timer.elapsed}s")

사용법 (데코레이터):
    @measure_performance(operation="process_data", category="system")
    async def process_data():
        ...

    @measure_performance(operation="compute", category="system")
    def compute():
        ...
"""

import asyncio
import functools
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class TimerResult:
    """성능 계측 결과.

    Attributes:
        operation: 계측 대상 작업명.
        category: 계측 카테고리 (system 또는 llm).
        elapsed: 경과 시간 (초).
    """

    operation: str
    category: str
    elapsed: float = field(default=0.0)


@asynccontextmanager
async def measure_time(operation: str, category: str = "system"):
    """비동기 컨텍스트 매니저로 실행 시간을 측정한다.

    블록 종료 시 경과 시간이 timer.elapsed에 기록되고,
    structlog으로 performance_measurement 이벤트가 출력된다.

    Args:
        operation: 계측 대상 작업명.
        category: 계측 카테고리 (system 또는 llm). 기본값 "system".

    Yields:
        TimerResult 인스턴스 (elapsed 속성으로 경과 시간 접근).
    """
    timer = TimerResult(operation=operation, category=category)
    start = time.perf_counter()
    try:
        yield timer
    finally:
        timer.elapsed = time.perf_counter() - start
        logger.info(
            "performance_measurement",
            operation=operation,
            elapsed_seconds=round(timer.elapsed, 4),
            category=category,
        )


def measure_performance(
    operation: str, category: str = "system"
) -> Any:
    """함수 실행 시간을 자동 측정하는 데코레이터.

    동기 함수와 비동기 함수 모두 지원한다.
    category 파라미터로 "system" 또는 "llm"을 구분하여
    NFR 성능 기준 측정에 활용한다.

    Args:
        operation: 계측 대상 작업명.
        category: 계측 카테고리 (system 또는 llm). 기본값 "system".

    Returns:
        데코레이터 함수.
    """

    def decorator(func: Any) -> Any:
        if asyncio.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                async with measure_time(operation, category):
                    return await func(*args, **kwargs)

            return async_wrapper
        else:

            @functools.wraps(func)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                start = time.perf_counter()
                try:
                    result = func(*args, **kwargs)
                    return result
                finally:
                    elapsed = time.perf_counter() - start
                    logger.info(
                        "performance_measurement",
                        operation=operation,
                        elapsed_seconds=round(elapsed, 4),
                        category=category,
                    )

            return sync_wrapper

    return decorator
