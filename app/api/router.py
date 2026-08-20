"""API v1 라우터 통합.

각 모듈별 서브 라우터를 v1 라우터에 포함한다.
"""

from fastapi import APIRouter

from app.api.v1.experiments import router as experiments_router
from app.api.v1.kolas import router as kolas_router
from app.api.v1.m1 import router as m1_router
from app.api.v1.m2 import router as m2_router
from app.api.v1.m3 import router as m3_router
from app.api.v1.perf_eval import router as perf_eval_router
from app.api.v1.pipeline import router as pipeline_router
from app.api.v1.settings import router as settings_router
from app.api.v1.transfer import router as transfer_router

v1_router = APIRouter()


@v1_router.get("/")
async def api_v1_root() -> dict:
    """API v1 루트 엔드포인트. 라우터 등록 확인용."""
    return {"api": "v1"}


# M1 모듈 라우터 (Story 2.2)
v1_router.include_router(m1_router, prefix="/m1", tags=["m1"])

# Transfer 모듈 라우터 (Story 2.6)
v1_router.include_router(transfer_router, prefix="/transfer", tags=["transfer"])

# Experiments 라우터 (Story 2.7 Task 1.5)
v1_router.include_router(experiments_router, prefix="/experiments", tags=["experiments"])

# M2 모듈 라우터 (Story 3.1)
v1_router.include_router(m2_router, prefix="/m2", tags=["m2"])

# KOLAS 인증 측정 (설계 8장). m2와 별도 prefix -- 기존 M2 평가와 수명 주기가 다르다
v1_router.include_router(kolas_router, prefix="/kolas", tags=["kolas"])

# M3 모듈 라우터 (Story 4.2)
v1_router.include_router(m3_router, prefix="/m3", tags=["m3"])

# Pipeline 모듈 라우터 (Story 5.1)
v1_router.include_router(pipeline_router, prefix="/pipeline", tags=["pipeline"])

# Settings 라우터 (Story 5.1)
v1_router.include_router(settings_router, prefix="/settings", tags=["settings"])

# 성능 평가 상태 라우터 (Story 9.2)
v1_router.include_router(perf_eval_router, tags=["perf-eval"])
