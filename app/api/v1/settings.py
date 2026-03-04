"""설정 API 엔드포인트.

GET /api/v1/settings — 현재 설정 조회 (API 키 마스킹 처리)
PUT /api/v1/settings — 런타임 설정 갱신

주의: PUT으로 갱신한 설정은 FastAPI 프로세스 메모리에만 적용된다.
Celery Worker 프로세스에는 반영되지 않는다 (Worker는 환경 변수에서 읽음).
이 제한은 런타임 설정 갱신의 한계이며, Worker 설정 변경은 Worker 재시작 필요.
"""

from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel, SecretStr

from app.dependencies import get_settings
from core.schemas.response import APIResponse

router = APIRouter()

# 런타임 설정 오버라이드 저장소 (메모리, 재시작 시 초기화)
_runtime_overrides: dict = {}


def _mask_api_key(key: str | SecretStr | None) -> str:
    """API 키를 마스킹 처리한다.

    앞 4자리 + '****' 형태로 마스킹한다.
    None이나 빈 문자열은 빈 문자열을 반환한다.
    """
    if key is None:
        return ""
    raw = key.get_secret_value() if isinstance(key, SecretStr) else str(key)
    if not raw or len(raw) < 4:
        return "****" if raw else ""
    return raw[:4] + "****"


class SettingsUpdateRequest(BaseModel):
    """설정 갱신 요청."""

    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    default_model: str | None = None
    s3_endpoint_url: str | None = None


@router.get("")
async def get_current_settings() -> APIResponse[dict]:
    """현재 설정을 조회한다. API 키는 마스킹 처리된다.

    Returns:
        APIResponse[dict]: 마스킹된 설정 값.
    """
    settings = get_settings()

    data = {
        "openai_api_key": _mask_api_key(getattr(settings, "openai_api_key", None)),
        "anthropic_api_key": _mask_api_key(getattr(settings, "anthropic_api_key", None)),
        "s3_endpoint_url": str(getattr(settings, "s3_endpoint_url", "")),
        "database_url": str(getattr(settings, "database_url", ""))[:20] + "****",
        "log_level": getattr(settings, "log_level", "INFO"),
        "cors_origins": getattr(settings, "cors_origins", []),
    }

    # 런타임 오버라이드 값 반영
    if "openai_api_key" in _runtime_overrides:
        data["openai_api_key"] = _mask_api_key(_runtime_overrides["openai_api_key"])
    if "anthropic_api_key" in _runtime_overrides:
        data["anthropic_api_key"] = _mask_api_key(_runtime_overrides["anthropic_api_key"])
    if "default_model" in _runtime_overrides:
        data["default_model"] = _runtime_overrides["default_model"]
    if "s3_endpoint_url" in _runtime_overrides:
        data["s3_endpoint_url"] = _runtime_overrides["s3_endpoint_url"]

    return APIResponse(
        status="success",
        data=data,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("")
async def update_settings(
    request: SettingsUpdateRequest,
) -> APIResponse[dict]:
    """런타임 설정을 갱신한다.

    Note: 이 갱신은 FastAPI 프로세스 메모리에만 적용된다.
    Celery Worker에는 반영되지 않으며, 앱 재시작 시 초기화된다.

    Args:
        request: 갱신할 설정 값.

    Returns:
        APIResponse[dict]: 갱신 결과.
    """
    updated = {}

    if request.openai_api_key is not None:
        _runtime_overrides["openai_api_key"] = request.openai_api_key
        updated["openai_api_key"] = "updated"

    if request.anthropic_api_key is not None:
        _runtime_overrides["anthropic_api_key"] = request.anthropic_api_key
        updated["anthropic_api_key"] = "updated"

    if request.default_model is not None:
        _runtime_overrides["default_model"] = request.default_model
        updated["default_model"] = request.default_model

    if request.s3_endpoint_url is not None:
        _runtime_overrides["s3_endpoint_url"] = request.s3_endpoint_url
        updated["s3_endpoint_url"] = request.s3_endpoint_url

    return APIResponse(
        status="success",
        data=updated,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
