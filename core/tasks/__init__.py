"""Celery 작업 모듈.

celery_app 인스턴스를 외부로 노출하여 다른 모듈에서
`from core.tasks import celery_app` 형태로 사용할 수 있게 한다.
"""

from core.tasks.celery_app import celery_app

__all__ = ["celery_app"]
