"""Celery task runtime 측정 공통 헬퍼.

change_20260814_elapsed: 화면과 DB에 기록하는 시간의 정의를
    "태스크 런타임 - LLM 시간" → "태스크 런타임 전체(Task received ~ Task succeeded)"
로 바꿨다. 이전에는 LLM 대기 시간을 빼서 프레임워크 오버헤드만 재고 있었는데,
사용자가 체감하는 시간은 전체 소요 시간이라 정의를 일치시킨다.
그에 따라 뺄셈 헬퍼(compute_system_time)는 제거했다 — 이제 호출자는
get_task_runtime_seconds()가 준 값을 그대로 쓴다.
필드 이름(system_time_ms, generation_time_seconds 등)은 기존 데이터·API 호환을
위해 유지한다.

hotfix_20260415_system_time: M1/M2/M3 task에서 DB에 저장하는 값이
Celery가 로그에 찍는 'succeeded in Xs' 값과 어긋나는 문제를 해결하기 위해 도입.

hotfix_20260415_m3_duration (round 2): 측정 시작점을 task_prerun → task_received로
확장. Celery가 broker에서 task를 수신한 시점부터 측정해, worker cold-start
(process fork, AutoRAG import 등)까지 포함된 구간을 기록하려는 의도였다.
task_prerun은 task_received가 발화하지 않는 환경(동기 Task.apply(), 일부 단위
테스트)을 위한 fallback으로 유지된다.

주의 — prefork 풀에서 task_received는 시작점이 되지 못한다:
    _task_starts는 프로세스 로컬 dict이고, task_received는 MainProcess에서,
    task 본문은 자식 프로세스에서 실행된다. 자식이 재사용되는 설정
    (--max-tasks-per-child > 1, 예: worker-eval)에서는 자식이 MainProcess의
    기록을 볼 수 없어 실질 시작점은 task_prerun이다.
    --max-tasks-per-child=1(예: M3용 worker)은 매 task마다 fork되므로 부모의
    dict가 복사되어 task_received가 시작점이 된다.
    실측상 task_received ~ task_prerun 간격은 약 1ms 수준이다.
    단, 풀이 교체용 자식을 미리 fork해 두면 다음 task의 received가 fork 뒤에 와서
    dict 복사에 안 실린다. 그래서 get_task_runtime_seconds는 request_dict에 실어
    보낸 received 시각(RECEIVED_AT_KEY)을 먼저 본다 (2026-09-02).

hotfix_20260811_system_time_finalize: task 본문에서 get_task_runtime_seconds()로
측정하면 Celery가 결과를 backend에 저장하는 시간(mark_as_done)이 빠져
'succeeded in Xs' 로그보다 10~20ms 작게 나온다. 정확한 값이 필요한 task는
task_postrun 시점에 pop_finalized_runtime_seconds()로 재계산한다
(core/tasks/celery_app.py의 _finalize_system_time 참조).

구조:
    - register_runtime_signals(): task_received/task_prerun/task_postrun signal에
      핸들러를 1회만 연결. Celery 앱 부팅 시 (core/tasks/celery_app.py) 호출.
    - _on_task_received: request.id → 시작 시점(monotonic) 기록 (주 시작점).
    - _on_task_prerun: task_id → 시작 시점(monotonic) 기록 (fallback, setdefault).
      task_received가 이미 기록했으면 덮어쓰지 않는다.
    - _on_task_postrun: task_id → 최종 runtime(seconds) 저장 + start dict 정리.
    - get_task_runtime_seconds(task_id): task 본문 내부에서 "지금까지 경과된" runtime 조회.
      received(또는 prerun) 이후 ~ postrun 이전 시점 호출용. task 반환값 직전에
      호출하면 Celery가 보고하는 'Task received ~ succeeded' 구간과 ±수ms 내로 일치.
      runtime이 None이면(signal 미발화 환경) 호출자가 자체 fallback을 쓴다.

Thread-safety:
    - worker_max_tasks_per_child=1 설정에서도 Redis publish/ack는 별도 thread에서
      signal을 발화할 수 있으므로 dict 접근은 Lock으로 보호.

메모리 누수 방지:
    - _on_task_postrun에서 _task_starts를 정리한다.
    - _task_runtimes는 pop_finalized_runtime_seconds() 호출 시 정리된다.
      task 본문 내부에서는 get_task_runtime_seconds()만 사용하므로, 본문 내 경로에서는
      _task_runtimes를 참조하지 않아도 누수가 없다.
      finalized runtime은 "task_postrun 이후 조회" 용도의 보조 API이다.
"""

from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_task_starts: dict[str, float] = {}
_task_runtimes: dict[str, float] = {}

# task_received 시각을 자식 프로세스로 옮기기 위해 request_dict에 심는 키.
# Celery 예약 키와 충돌하지 않도록 접두사를 붙인다.
RECEIVED_AT_KEY = "__arf_received_monotonic"

# signal을 한 번만 연결하기 위한 flag (idempotent register).
_signals_registered = False


def reset_runtime_state() -> None:
    """테스트/디버그용 내부 상태 초기화. 프로덕션 코드에서 호출 금지."""
    with _lock:
        _task_starts.clear()
        _task_runtimes.clear()


def _on_task_received(sender=None, request=None, **_kwargs) -> None:
    """task_received signal 핸들러: worker가 broker에서 task를 수신한 시점 기록.

    이 signal은 MainProcess에서 발화하고 task 본문은 자식 프로세스에서 실행되므로,
    프로세스 로컬 dict(_task_starts)만으로는 자식이 이 시각을 볼 수 없다.
    그래서 request_dict에도 함께 심는다 — celery/worker/request.py의
    execute_using_pool이 _request_dict를 그대로 자식에 전달하고,
    task_received는 그 dispatch보다 먼저 발화하므로 값이 실린다
    (celery/worker/strategy.py: signals.task_received.send → 이후 pool dispatch).

    time.monotonic()은 CLOCK_MONOTONIC(시스템 전역)이라 부모/자식 프로세스에서
    같은 기준으로 비교할 수 있다.

    retry(request_dict['retries'] > 0)면 유지(setdefault) — 최초 received 시점이 보존된다.
    첫 전달이면 덮어쓴다 — Celery의 self.replace(chain)은 체인 마지막 task에 원래
    request id를 물려주는데, 부모 프로세스의 _task_starts에는 원래 task의 received
    기록이 남아 있어(postrun은 자식에서만 발화) setdefault로는 그 옛 시각을 물려받는다.
    실측: m3.finalize_llm이 'succeeded in 1709s'로 찍힘 (판 시작 시각 기준).
    """
    task_id = getattr(request, "id", None) if request is not None else None
    if not task_id:
        return
    now = time.monotonic()
    request_dict = getattr(request, "request_dict", None)
    is_retry = isinstance(request_dict, dict) and bool(request_dict.get("retries"))
    with _lock:
        if is_retry:
            _task_starts.setdefault(task_id, now)
        else:
            _task_starts[task_id] = now

    # prefork 자식 프로세스로 전달 (실패해도 _task_starts fallback이 동작)
    if isinstance(request_dict, dict):
        request_dict.setdefault(RECEIVED_AT_KEY, now)


def _on_task_prerun(task_id: str | None = None, **_kwargs) -> None:
    """task_prerun signal 핸들러: task_id → 시작 시점 기록 (fallback).

    task_received가 이미 시작 시점을 기록했다면 setdefault로 인해 덮어쓰지 않는다.
    동기 Task.apply() 실행이나 task_received signal이 발화하지 않는 일부 테스트
    환경에서 시작 시점을 확보하기 위한 fallback 경로.
    """
    if not task_id:
        return
    with _lock:
        _task_starts.setdefault(task_id, time.monotonic())


def _resolve_start(task_id: str, task=None) -> float | None:
    """task 시작 시각(monotonic)을 구한다. request에 실린 received 시각을 우선한다.

    prefork 자식 프로세스에서는 _task_starts에 task_received 기록이 없고
    task_prerun 기록만 있으므로, request_dict로 전달된 received 시각을 먼저 본다.
    """
    received_at = None
    if task is not None:
        try:
            received_at = task.request.get(RECEIVED_AT_KEY)
        except Exception:
            received_at = None

    with _lock:
        local_start = _task_starts.pop(task_id, None)

    if isinstance(received_at, (int, float)):
        return float(received_at)
    return local_start


def _on_task_postrun(task_id: str | None = None, task=None, **_kwargs) -> None:
    """task_postrun signal 핸들러: runtime 확정 + start dict 정리."""
    if not task_id:
        return
    now = time.monotonic()
    start = _resolve_start(task_id, task)
    if start is not None:
        with _lock:
            _task_runtimes[task_id] = now - start


def get_task_runtime_seconds(task_id: str | None) -> float | None:
    """task 본문 내부에서 "시작(received 또는 prerun) 이후 현재까지"를 조회한다.

    주의: 이 값은 Celery의 'succeeded in Xs'보다 작다. Celery는 결과를 backend에
    저장(mark_as_done)한 뒤에 runtime을 확정하는데, task 본문에서는 그 시점에
    도달할 수 없기 때문이다. 실측 차이는 결과 payload 크기에 비례해 10~20ms.
    로그와 정확히 맞춰야 한다면 task_postrun에서
    pop_finalized_runtime_seconds()를 사용하라.

    signal이 발화하지 않은 환경(동기 실행, 테스트의 일부 Mock 시나리오)에서는
    None을 반환한다. 호출자는 이 경우 fallback 측정을 사용해야 한다.

    Args:
        task_id: Celery task request id.

    Returns:
        경과 시간(초) 또는 None (signal 미발화 시).
    """
    if not task_id:
        return None
    start = _received_at_from_current_request(task_id)
    if start is None:
        with _lock:
            start = _task_starts.get(task_id)
    if start is None:
        return None
    return time.monotonic() - start


def _received_at_from_current_request(task_id: str) -> float | None:
    """현재 실행 중인 task의 request에 실린 received 시각을 읽는다.

    _task_starts는 프로세스 로컬이라 자식 프로세스에서는 fork 시점의 스냅샷이다.
    prefork 풀은 교체용 자식을 이전 task 직후에 미리 fork하므로, 다음 task의
    received가 그 뒤에 오면 자식은 그 기록을 못 보고(같은 id가 재사용되면 옛 기록을
    본다 — chain replace). request_dict는 메시지마다 새로 만들어져 dispatch 때 자식으로
    전달되므로 이쪽이 항상 이번 전달의 received 시각이다.
    """
    try:
        from celery import current_task

        request = getattr(current_task, "request", None) if current_task else None
        if request is None or getattr(request, "id", None) != task_id:
            return None
        received_at = request.get(RECEIVED_AT_KEY)
    except Exception:
        return None
    return float(received_at) if isinstance(received_at, (int, float)) else None


def get_finalized_runtime_seconds(task_id: str) -> float | None:
    """task_postrun 이후 확정된 runtime을 조회 (삭제하지 않음).

    주로 테스트/검증용. 프로덕션 호출 경로에서는 get_task_runtime_seconds를 사용하라.
    """
    with _lock:
        return _task_runtimes.get(task_id)


def pop_finalized_runtime_seconds(task_id: str) -> float | None:
    """확정 runtime을 조회하고 dict에서 제거한다 (메모리 누수 방지)."""
    with _lock:
        return _task_runtimes.pop(task_id, None)


def register_runtime_signals() -> None:
    """task_received / task_prerun / task_postrun signal에 핸들러를 연결한다 (idempotent).

    Celery 앱 부팅 시 1회 호출하면 된다. 이미 연결된 경우 중복 연결하지 않는다.
    task_received가 주 시작점이며, task_prerun은 received가 발화하지 않는
    환경을 위한 fallback(setdefault 기반)으로 함께 연결된다.
    """
    global _signals_registered
    if _signals_registered:
        return

    # Celery 5.x signal. import를 모듈 최상위가 아닌 함수 내에서 수행해
    # 테스트 환경에서의 import 순서 민감도를 줄인다.
    from celery.signals import task_postrun, task_prerun, task_received

    task_received.connect(_on_task_received, weak=False)
    task_prerun.connect(_on_task_prerun, weak=False)
    task_postrun.connect(_on_task_postrun, weak=False)

    _signals_registered = True
