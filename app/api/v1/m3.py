"""M3 모듈 API 엔드포인트.

파이프라인 구성 및 평가 지표 관련 엔드포인트를 제공한다.

동기/비동기 패턴:
    M3Service 메서드가 동기(def)이므로 엔드포인트도 def로 선언하여
    FastAPI가 threadpool에서 자동 실행하게 한다.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter

from app.dependencies import get_m3_service
from core.schemas.response import APIResponse
from modules.m3.schemas import PipelineConfigRequest, PipelineRegistryResponse

router = APIRouter()


@router.get("/pipeline/registry")
def get_pipeline_registry() -> APIResponse[PipelineRegistryResponse]:
    """8개 노드별 모듈 목록과 3개 카테고리 지표 목록을 반환한다."""
    service = get_m3_service()
    result = service.get_pipeline_registry()
    return APIResponse(status="success", data=result)


@router.post("/pipeline/config", status_code=201)
def create_pipeline_config(
    request: PipelineConfigRequest,
) -> APIResponse[dict]:
    """파이프라인 구성을 생성하고 YAML을 S3에 업로드한다."""
    service = get_m3_service()
    s3_path = service.create_pipeline_config(request)
    return APIResponse(
        status="success",
        data={"s3_path": s3_path},
        metadata={"requested_at": datetime.now(UTC).isoformat()},
    )
