"""전역 예외 핸들러.

ARFBaseError를 HTTP 응답(APIResponse 형식)으로 변환한다.
isinstance 기반 매핑으로 예외 클래스 상속 관계를 활용한다 (ADR-008).
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from core.exceptions import (
    ARFBaseError,
    CostLimitExceededError,
    ExternalServiceError,
    StorageError,
)

# CONFIG_NOT_FOUND 등 404로 매핑해야 하는 error_code 집합
_NOT_FOUND_ERROR_CODES = {
    "CONFIG_NOT_FOUND",
    "KOLAS_DATASET_NOT_FOUND",
    "KOLAS_MEASUREMENT_NOT_FOUND",
    "KOLAS_ITEM_NOT_FOUND",
    "TEMPLATE_NOT_FOUND",
}


def _get_status_code(exc: ARFBaseError) -> int:
    """예외 클래스에 따라 HTTP 상태 코드를 결정한다.

    isinstance 체크 순서가 중요하다:
    하위 클래스를 먼저 검사해야 상위 클래스에 먼저 매칭되지 않는다.

    매핑:
        CostLimitExceededError  → 429
        StorageError            → 502
        ExternalServiceError    → 502 (하위 타입 포함)
        error_code in _NOT_FOUND_ERROR_CODES → 404
        기타 ARFBaseError       → 400
    """
    if isinstance(exc, CostLimitExceededError):
        return 429
    if isinstance(exc, StorageError):
        return 502
    if isinstance(exc, ExternalServiceError):
        return 502
    if exc.error_code in _NOT_FOUND_ERROR_CODES:
        return 404
    return 400


def register_error_handlers(app: FastAPI) -> None:
    """FastAPI 앱에 전역 예외 핸들러를 등록한다."""

    @app.exception_handler(ARFBaseError)
    async def arf_error_handler(request: Request, exc: ARFBaseError) -> JSONResponse:
        """ARFBaseError를 APIResponse 형식의 JSON 응답으로 변환한다."""
        status_code = _get_status_code(exc)
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "error",
                "data": None,
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                },
                "metadata": None,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """ARFBaseError 이외의 미처리 예외를 500 응답으로 변환한다.

        보안을 위해 원본 에러 메시지를 노출하지 않는다.
        """
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "data": None,
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "내부 서버 오류가 발생했습니다.",
                    "details": {},
                },
                "metadata": None,
            },
        )
