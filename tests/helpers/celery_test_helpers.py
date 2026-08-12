"""Celery 작업 테스트 공유 헬퍼.

Celery Worker는 동기 환경이므로 비동기 코드를 두 가지 방식으로 실행한다.
테스트에서 Mock할 대상이 다르므로 헬퍼도 두 종류를 제공한다.

1) asyncio.run() 방식 — m2.redteam, m1.batch_generate, m3.* 등
   → `core.tasks.<module>.asyncio`를 patch하고 make_mock_asyncio_run* 사용.

2) worker 공유 이벤트 루프 방식 — m2.evaluate, m1.generate, m1.benchmark 등
   asyncio.run()은 새 루프를 만들어 worker 공유 루프에 묶인 asyncpg 커넥션과
   충돌하므로(hotfix_20260811_on_failure_loop), 이 task들은
   get_worker_event_loop().run_until_complete()를 사용한다.
   → `core.tasks.worker_deps.get_worker_event_loop`를 patch하고
      make_mock_worker_loop* 사용. asyncio를 patch해도 효과가 없다.

두 경우 모두 코루틴이 await되지 않아 'coroutine was never awaited'
RuntimeWarning이 발생하므로, 전달받은 코루틴을 close()한다.
"""

from unittest.mock import MagicMock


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


def make_mock_worker_loop(return_value):
    """get_worker_event_loop()가 반환할 이벤트 루프 Mock 생성.

    run_until_complete()가 코루틴을 실제로 실행하지 않고 return_value를 돌려준다.

    Usage:
        @patch("core.tasks.worker_deps.get_worker_event_loop")
        def test_x(self, mock_get_loop):
            mock_get_loop.return_value = make_mock_worker_loop({"status": "completed"})
    """
    loop = MagicMock()
    loop.run_until_complete.side_effect = make_mock_asyncio_run(return_value)
    return loop


def make_mock_worker_loop_error(error):
    """get_worker_event_loop()가 반환할 이벤트 루프 Mock 생성 (에러 발생).

    run_until_complete()가 코루틴을 실행하지 않고 error를 raise한다.
    """
    loop = MagicMock()
    loop.run_until_complete.side_effect = make_mock_asyncio_run_error(error)
    return loop
