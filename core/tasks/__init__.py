"""Celery 작업 모듈.

celery_app 인스턴스를 외부로 노출하여 다른 모듈에서
`from core.tasks import celery_app` 형태로 사용할 수 있게 한다.

각 task 모듈을 import하여 Celery autodiscover 없이도
작업이 등록되도록 한다.
"""

from core.tasks.celery_app import celery_app
from core.tasks.kolas_tasks import kolas_collect, kolas_score  # noqa: F401
from core.tasks.m1_tasks import run_batch_generation  # noqa: F401
from core.tasks.m2_tasks import run_evaluation, run_redteam  # noqa: F401
from core.tasks.m3_tasks import run_optimization  # noqa: F401
from core.tasks.pipeline_tasks import pipeline_finalize, pipeline_run_m1, pipeline_run_m2, pipeline_run_m3  # noqa: F401

__all__ = [
    "celery_app",
    "kolas_collect",
    "kolas_score",
    "run_batch_generation",
    "run_evaluation",
    "run_redteam",
    "run_optimization",
    "pipeline_run_m1",
    "pipeline_run_m2",
    "pipeline_run_m3",
    "pipeline_finalize",
]
