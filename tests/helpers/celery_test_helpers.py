"""Celery 작업 테스트 공유 헬퍼.

asyncio.run Mock 생성 유틸리티를 제공한다.
Celery Worker는 동기 환경에서 asyncio.run()으로 비동기 코드를 실행하므로,
테스트에서 asyncio.run을 Mock할 때 코루틴 close()를 통해 RuntimeWarning을 방지해야 한다.
"""


def make_mock_asyncio_run(return_value):
    """asyncio.run Mock 생성 — 코루틴을 close()하여 RuntimeWarning 방지.

    asyncio.run 자체를 Mock하면 _async_run_* 코루틴이 await되지 않아
    'coroutine was never awaited' RuntimeWarning이 발생한다.
    이 헬퍼는 코루틴을 받으면 close() 후 반환값을 리턴한다.
    """

    def mock_run(coro, *args, **kwargs):
        if hasattr(coro, "close"):
            coro.close()
        return return_value

    return mock_run


def make_mock_asyncio_run_error(error):
    """asyncio.run Mock 생성 (에러 발생) — 코루틴을 close()하여 RuntimeWarning 방지."""

    def mock_run(coro, *args, **kwargs):
        if hasattr(coro, "close"):
            coro.close()
        raise error

    return mock_run
