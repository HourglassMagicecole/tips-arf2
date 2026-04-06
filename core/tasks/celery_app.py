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
from celery.signals import worker_process_init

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
    """Worker 프로세스 시작 시 RAGAS 모듈 + 공통 DI 의존성을 사전 초기화한다.

    매 task마다 소요되던 ~5초(RAGAS import 3초 + DI init 1.3초)를
    worker 시작 시 1회로 줄인다. task received 시점에는 캐시된 객체를 바로 사용.
    """
    # 1. RAGAS/AutoRAG 모듈 사전 import
    try:
        from core.adapters.ragas_adapter import RAGASAdapter

        adapter = RAGASAdapter()
        adapter._ensure_imports()
    except Exception:
        pass  # import 실패해도 worker는 정상 시작 — task 시점에 재시도됨

    # 2. 공통 DI 의존성 사전 초기화 (DB, S3, CostTracker)
    try:
        from core.tasks.worker_deps import preload_common_deps

        preload_common_deps()
    except Exception:
        pass  # 초기화 실패해도 worker는 정상 시작 — task 시점에 재생성됨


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
