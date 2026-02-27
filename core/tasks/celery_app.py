"""Celery 인스턴스 정의.

Story 1.7에서 본격 구현 (큐 라우팅, 직렬화, 재시도 설정).
현재는 docker compose up 시 Worker 기동 확인용 최소 설정만 제공.
"""

import os

from celery import Celery

celery_app = Celery(
    "tips_arf2",
    broker=os.getenv("REDIS_URL", "redis://redis:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://redis:6379/0"),
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
)


@celery_app.task(name="health.ping")
def ping() -> str:
    """Worker 기동 확인용 더미 태스크."""
    return "pong"
