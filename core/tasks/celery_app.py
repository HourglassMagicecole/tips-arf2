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

import os
from urllib.parse import urlparse, urlunparse

from celery import Celery
from celery.signals import task_postrun, worker_process_init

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
from core.tasks.timing import register_runtime_signals  # noqa: E402

register_runtime_signals()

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
    },
)


# ==============================================================================
# Worker 프로세스 시작 시 무거운 모듈 사전 import
# ==============================================================================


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
    "m1.generate": lambda r: f"system: {r.get('generation_time_seconds', 0) * 1000:.0f}ms",
    "m1.benchmark": lambda r: f"system: {r.get('system_time_seconds', 0) * 1000:.0f}ms",
    "m2.evaluate": lambda r: f"system: {r.get('evaluation_result', {}).get('system_time_ms', 0):.0f}ms",
    "m3.run_combination": _m3_combo_summary,
    "m3.finalize_optimization": lambda r: f"system: {r.get('system_elapsed_seconds', 0) * 1000:.0f}ms",
}


@task_postrun.connect
def _log_task_separator(sender=None, retval=None, state=None, **kwargs):
    """Task 실행 완전 종료 후 구분선 + 시스템 처리 시간 출력."""
    if state != "SUCCESS":
        return
    task_name = getattr(sender, "name", "")
    extractor = _TASK_SYSTEM_TIME_KEYS.get(task_name)
    if extractor and isinstance(retval, dict):
        summary = extractor(retval)
        print(f"\n──── ✅ {task_name} 완료 ({summary}) ────────────────────────────\n\n")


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
