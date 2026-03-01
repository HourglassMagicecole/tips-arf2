"""Celery 작업 모듈.

celery_app 인스턴스를 외부로 노출하여 다른 모듈에서
`from core.tasks import celery_app` 형태로 사용할 수 있게 한다.

m1_tasks를 import하여 Celery autodiscover 없이도
작업이 등록되도록 한다.
"""

from core.tasks.celery_app import celery_app
from core.tasks.m1_tasks import run_batch_generation  # noqa: F401

__all__ = ["celery_app", "run_batch_generation"]
