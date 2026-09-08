"""Celery 인스턴스 및 비동기 작업 큐 설정.

tips-arf2 프로젝트의 비동기 작업 처리를 위한 Celery 인스턴스를 정의한다.
4개 큐(default, generation, evaluation, optimization)로 작업을 분리하고,
장기 실행 작업에 대한 time_limit 어노테이션을 설정한다.

데이터 전달 규칙 (fatal_implications #4):
    - Celery 작업 인자로 대용량 데이터를 직접 전달하지 않는다.
    - S3 파일 경로(artifact_path)만 전달하고, Worker가 S3에서 직접 읽는다.
    - 향후 구현되는 m1_tasks.py, m2_tasks.py, m3_tasks.py에서 이 규칙을 따라야 한다.

설계 결정:
    - os.getenv 사용: Celery Worker는 FastAPI와 독립 프로세스로 실행되므로,
      Pydantic Settings 대신 os.getenv로 Redis URL을 가져온다.
    - broker/backend DB 분리: broker는 DB 0, result_backend는 DB 1 사용.
"""

import logging
import os
import sys
from urllib.parse import urlparse, urlunparse

from celery import Celery
from celery.signals import task_postrun, worker_init, worker_process_init

# Redis URL: Worker 독립 프로세스 특성상 os.getenv 사용 (Settings 미사용)
_redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")

# broker: DB 0 (작업 메시지 큐), backend: DB 1 (작업 결과 저장)
# urllib.parse로 path(DB 번호)만 교체하여 쿼리 파라미터를 보존한다.
_parsed = urlparse(_redis_url)
_result_backend_url = urlunparse(_parsed._replace(path="/1"))


def _build_m3_optimize_annotations() -> dict[str, str | int]:
    """m3.optimize task annotation을 환경변수 기반으로 구성한다."""
    annotations: dict[str, str | int] = {
        "time_limit": 86400,
        "soft_time_limit": 72000,
    }
    rate_limit = os.getenv("M3_OPTIMIZATION_RATE_LIMIT", "").strip()
    if rate_limit:
        annotations["rate_limit"] = rate_limit
    return annotations


celery_app = Celery(
    "tips_arf2",
    broker=_redis_url,
    backend=_result_backend_url,
)

# hotfix_20260415_system_time: task_prerun/task_postrun signal 기반 runtime 측정 헬퍼 등록.
# M1/M2/M3 task에서 system_time 계산 시 Celery runtime 기준과 ±1ms 내로 일치시키기 위함.
from core.tasks.timing import get_task_runtime_seconds, register_runtime_signals  # noqa: E402

register_runtime_signals()


class _ReceivedRuntimeFilter(logging.Filter):
    """Celery 'Task … succeeded in Xs' 로그의 X를 received 기준 runtime으로 교체한다.

    Celery는 자식 프로세스에서 task 본문이 시작된 시각부터 재므로, 부모의 received
    타임스탬프와 succeeded 타임스탬프 차이보다 fork·import 시간만큼 작게 찍힌다
    (--max-tasks-per-child=1 환경에서 0.5~3초). UI·DB의 duration_seconds는 received
    기준이라, 로그 숫자도 같은 기준으로 맞춘다. 로그 시점에 timing의 start 기록을
    읽을 수 있으므로 값은 로그 타임스탬프 차이와 수 ms 안에서 같다.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, dict) and "runtime" in args and "id" in args:
            runtime = get_task_runtime_seconds(args["id"])
            if runtime is not None:
                args["runtime"] = round(runtime, 3)
        return True


logging.getLogger("celery.app.trace").addFilter(_ReceivedRuntimeFilter())

celery_app.conf.update(
    # 기본 큐: task_routes에 매칭되지 않는 태스크 처리
    task_default_queue="default",
    # JSON 직렬화
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    # 작업 추적 및 안전성
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    # 자식 준비 제한. 기본 4초인데 worker-eval 자식은 시작 때 preload_worker_deps가 RAGAS·AutoRAG를
    # import하느라 한가할 때도 ~5초 걸린다(09-07 실측). 넘기면 celery가 SIGKILL하고 새 자식이 또 죽는
    # 반복("Timed out waiting for UP message")이 부하가 빠질 때까지 이어졌다. 여유 있게 60초
    worker_proc_alive_timeout=60.0,
    # OOM 방지: worker별 --max-tasks-per-child CLI 옵션으로 제어
    # worker-eval(M2): 100 (커넥션 재사용), worker(M1/M3): 1 (OOM 방지)
    # 4개 큐 라우팅 (ADR-006)
    task_routes={
        "m1.*": {"queue": "generation"},
        "m2.*": {"queue": "evaluation"},
        "m3.*": {"queue": "optimization"},
        "pipeline.*": {"queue": "default"},
    },
    # 장기 실행 작업 제한 어노테이션
    task_annotations={
        "m3.optimize": _build_m3_optimize_annotations(),
        "m3.run_combination": {
            "time_limit": 43200,
            "soft_time_limit": 36000,
        },
        "m3.finalize_optimization": {
            "time_limit": 86400,
            "soft_time_limit": 72000,
        },
        "m2.redteam": {
            "time_limit": 7200,
            "soft_time_limit": 6000,
        },
        # 500건 채점은 건당 채점 LLM 1~2회(6~13초 실측)라 시간 단위다. 나누지 않는다 --
        # 나누면 머리·꼬리가 배치 수만큼 늘어 속도 지표가 배치 분할의 결과가 된다.
        # 한도는 promptfoo 시절(청크 수만큼 케이스가 불어 100건에 5.5시간) 기준으로 잡은
        # 값이다. 건별 저장이라 여기서 끊겨도 그때까지의 결과는 남는다.
        "m2.kolas_score": {
            "time_limit": 25200,
            "soft_time_limit": 23400,
        },
    },
)


# ==============================================================================
# Worker 프로세스 시작 시 무거운 모듈 사전 import
# ==============================================================================


def _init_worker_logging() -> None:
    """Worker 프로세스에 파일 로깅을 부착한다.

    change_20260818_worker_logging: setup_logging() 호출부가 app/main.py 하나뿐이라
    Celery worker의 structlog 이벤트가 logs/app.log에 전혀 남지 않았다.
    KOLAS 규격이 "서버로그 기준 소요시간 측정"을 요구하므로 worker에서도 파일 로그가
    필요하다.

    clear_existing=False, console=False로 부르는 이유:
        Celery가 이미 루트 로거에 콘솔 핸들러를 붙여둔 상태다. 기본값으로 부르면
        handlers.clear()가 그걸 지워 "Task ... succeeded in Xs" 같은 Celery 로그가
        사라진다. 파일 핸들러만 얹어 콘솔 출력은 Celery 형식 그대로 둔다.

    실패해도 worker는 정상 기동한다 — 로깅 때문에 태스크 처리가 막히면 안 된다.
    """
    try:
        from core.logging import setup_logging

        setup_logging(
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            clear_existing=False,
            console=False,
        )
    except Exception:
        pass


@worker_init.connect
def init_main_process_logging(**kwargs):
    """MainProcess(태스크 수신·라우팅) 로깅 초기화."""
    _init_worker_logging()


@worker_process_init.connect
def init_child_process_logging(**kwargs):
    """자식 프로세스(태스크 본문 실행) 로깅 초기화.

    prefork 풀에서 태스크 본문은 자식에서 돌아가므로, 측정 로그는 이쪽에서 남는다.
    preload_worker_deps보다 먼저 연결해 사전 초기화 과정의 로그도 파일에 남긴다.
    """
    _init_worker_logging()


@worker_process_init.connect
def preload_worker_deps(**kwargs):
    """Worker 프로세스 시작 시 사전 초기화.

    WORKER_EVAL=1 (worker-eval): RAGAS import + DI 캐시 + DB 워밍업
    그 외 (worker-heavy): 모두 건너뜀 (max-tasks-per-child=1이라 효과 없고, OOM 방지)
    """
    is_eval_worker = os.getenv("WORKER_EVAL", "") == "1"
    if not is_eval_worker:
        return  # heavy worker는 사전 초기화 생략 — 메모리 절약

    # 1. RAGAS/AutoRAG 모듈 사전 import
    try:
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        adapter._ensure_imports()
    except Exception:
        pass  # import 실패해도 worker는 정상 시작 — task 시점에 재시도됨

    # 2. 공통 DI 의존성 사전 초기화 + DB 워밍업
    try:
        from core.tasks.worker_deps import preload_common_deps

        preload_common_deps(warmup_db=True)
    except Exception:
        pass  # 초기화 실패해도 worker는 정상 시작 — task 시점에 재생성됨


# ==============================================================================
# Task 완료 후 구분선 로그 (Task succeeded 로그 이후 출력)
# ==============================================================================


def _m3_combo_summary(r: dict) -> str:
    """m3.run_combination 결과 요약 문자열 생성."""
    if r.get("error"):
        return "FAILED"
    elapsed = r.get("task_elapsed_seconds", 0)
    return f"total: {elapsed:.1f}s"


_TASK_SYSTEM_TIME_KEYS = {
    # m1.generate만 LLM 제외값이 주 지표(기술목표 1-1)이므로 두 값을 함께 찍는다.
    "m1.generate": lambda r: (
        f"LLM 제외: {r.get('generation_time_seconds', 0) * 1000:.0f}ms"
        f" / 총 소요: {(r.get('total_time_seconds') or r.get('generation_time_seconds', 0)) * 1000:.0f}ms"
        f" (LLM {r.get('llm_time_seconds', 0) * 1000:.0f}ms)"
    ),
    "m1.benchmark": lambda r: f"총 소요: {r.get('system_time_seconds', 0) * 1000:.0f}ms",
    "m2.evaluate": lambda r: f"총 소요: {r.get('evaluation_result', {}).get('system_time_ms', 0):.0f}ms",
    "m3.run_combination": _m3_combo_summary,
    "m3.finalize_optimization": lambda r: f"총 소요: {r.get('system_elapsed_seconds', 0) * 1000:.0f}ms",
}


# ==============================================================================
# postrun 시점 system_time 확정 (hotfix_20260811_system_time_finalize)
#
# task 본문에서 계산한 system_time은 Celery가 결과를 backend에 저장하는 시간
# (mark_as_done)을 포함하지 못해 'succeeded in Xs' 로그보다 10~20ms 작았다.
# Celery는 mark_as_done 이후에 runtime을 확정하므로, 그 값을 task 반환값 안에
# 담는 것은 원리적으로 불가능하다(자기 자신의 저장 시간을 포함하는 값).
#
# 따라서 task_postrun 시점에 확정 runtime으로 다시 계산하고, backend에 저장된
# 결과를 덮어써 UI가 읽는 값과 로그를 일치시킨다.
#
# 실행 순서: register_runtime_signals()가 이 모듈 상단(:55)에서 먼저 호출되므로
# timing._on_task_postrun이 이 핸들러보다 먼저 실행되어 확정값을 기록한다.
# ==============================================================================


def _apply_m1_generate(r: dict, elapsed_sec: float) -> None:
    """확정 runtime을 M1 생성 결과에 반영한다.

    change_20260818_llm_excluded: generation_time_seconds는 "LLM 호출시간 제외"
    기준(기술목표 1-1)이므로 확정 runtime에서 순수 LLM 구간을 뺀다.
    체감 전체 시간은 total_time_seconds로 남긴다.
    m1_tasks._async_run_generate의 계산과 같은 식이어야 한다 — 이쪽이 나중에
    실행되어 task 본문의 값을 덮어쓰고, backend 결과까지 교체하기 때문이다.
    """
    r["total_time_seconds"] = round(elapsed_sec, 3)
    llm_sec = r.get("llm_time_seconds") or 0.0
    r["generation_time_seconds"] = round(max(elapsed_sec - llm_sec, 0.0), 3)


def _apply_m2_evaluate(r: dict, elapsed_sec: float) -> None:
    result = r.get("evaluation_result")
    if isinstance(result, dict):
        result["system_time_ms"] = elapsed_sec * 1000


def _apply_m1_benchmark(r: dict, elapsed_sec: float) -> None:
    r["system_time_seconds"] = round(elapsed_sec, 3)


def _apply_m3_finalize(r: dict, elapsed_sec: float) -> None:
    r["system_elapsed_seconds"] = round(elapsed_sec, 2)


# task 이름 → 확정 runtime(초)을 retval에 반영하는 함수
_TASK_TIMING_FINALIZERS = {
    "m1.generate": _apply_m1_generate,
    "m2.evaluate": _apply_m2_evaluate,
    "m1.benchmark": _apply_m1_benchmark,
    "m3.finalize_optimization": _apply_m3_finalize,
}


def _finalize_system_time(sender, task_id: str | None, retval: dict) -> None:
    """확정 runtime을 retval에 반영하고 backend 결과를 갱신한다.

    반영 방식은 task별 finalizer(_TASK_TIMING_FINALIZERS)가 정한다.
    m1.generate는 LLM 구간을 뺀 값을, 나머지는 런타임 전체를 기록한다
    (각 _apply_* 함수 참조).

    signal이 발화하지 않은 환경에서는 runtime이 None이므로 task 본문에서
    계산한 값을 그대로 둔다 (fallback).
    """
    task_name = getattr(sender, "name", "")
    apply_elapsed = _TASK_TIMING_FINALIZERS.get(task_name)
    if apply_elapsed is None or task_id is None:
        return

    from core.tasks.timing import pop_finalized_runtime_seconds

    runtime_s = pop_finalized_runtime_seconds(task_id)
    if runtime_s is None:
        return

    try:
        apply_elapsed(retval, runtime_s)
    except Exception:
        return  # retval 구조가 예상과 다르면 갱신하지 않는다

    _overwrite_backend_result(sender, task_id, retval)


def _overwrite_backend_result(sender, task_id: str, retval: dict) -> None:
    """backend에 저장된 task 결과를 교체한다. UI는 이 값을 폴링으로 읽는다.

    store_result()를 쓸 수 없는 이유:
        celery/backends/base.py의 _store_result는 대상 task가 이미 SUCCESS면
        갱신을 무시하고 조용히 반환한다(예외도 없다). 유실된 task가 성공 결과를
        덮어쓰는 사고를 막기 위한 방어 로직이다. 여기서는 같은 task가 자신의
        결과를 갱신하는 것이라 그 시나리오에 해당하지 않으므로, meta를 읽어
        result만 교체한 뒤 저수준 set()으로 다시 쓴다.

    실패해도 무시한다 — 구분선 로그는 갱신된 값으로 출력되고,
    backend에는 task 본문이 계산한 값이 남는다.
    """
    import contextlib

    with contextlib.suppress(Exception):
        backend = sender.backend
        # KV 계열 backend(Redis 등)만 지원. 그 외에는 갱신하지 않는다.
        if not hasattr(backend, "set") or not hasattr(backend, "get_key_for_task"):
            return
        meta = backend.get_task_meta(task_id, cache=False)
        if not isinstance(meta, dict) or meta.get("status") != "SUCCESS":
            return
        meta["result"] = retval
        backend.set(backend.get_key_for_task(task_id), backend.encode(meta))


@task_postrun.connect
def _log_task_separator(sender=None, task_id=None, retval=None, state=None, **kwargs):
    """Task 실행 완전 종료 후 system_time 확정 + 구분선 로그 출력."""
    if state != "SUCCESS":
        return
    task_name = getattr(sender, "name", "")
    if isinstance(retval, dict):
        _finalize_system_time(sender, task_id, retval)
    extractor = _TASK_SYSTEM_TIME_KEYS.get(task_name)
    if extractor and isinstance(retval, dict):
        summary = extractor(retval)
        print(f"\n──── ✅ {task_name} 완료 ({summary}) ────────────────────────────\n\n")
    elif task_name.startswith(("m1.", "m3.")):
        # 'Task succeeded' 뒤 빈 줄 하나 — 다음 task와 눈으로 구분 (09-07 사용자 요청).
        # print()는 celery의 stdout 프록시가 줄바꿈을 떼고 빈 내용은 버려서 안 보인다 → 원래 stderr에 직접 쓴다
        sys.__stderr__.write("\n")
        sys.__stderr__.flush()


# ==============================================================================
# 더미 태스크: 라우팅 검증용 (향후 실제 작업으로 대체)
# ==============================================================================


@celery_app.task(name="health.ping")
def ping() -> str:
    """Worker 기동 확인용 더미 태스크."""
    return "pong"


@celery_app.task(name="m1.dummy")
def m1_dummy() -> dict:
    """M1 합성데이터 생성 큐 라우팅 검증용 더미 태스크."""
    return {"task": "m1.dummy", "queue": "generation"}


@celery_app.task(name="m2.dummy")
def m2_dummy() -> dict:
    """M2 테스트 자동화 큐 라우팅 검증용 더미 태스크."""
    return {"task": "m2.dummy", "queue": "evaluation"}


@celery_app.task(name="m3.dummy")
def m3_dummy() -> dict:
    """M3 LLM/RAG 최적화 큐 라우팅 검증용 더미 태스크."""
    return {"task": "m3.dummy", "queue": "optimization"}


@celery_app.task(name="pipeline.dummy")
def pipeline_dummy() -> dict:
    """파이프라인 큐 라우팅 검증용 더미 태스크."""
    return {"task": "pipeline.dummy", "queue": "default"}
