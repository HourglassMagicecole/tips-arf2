"""API 통합 응답 구조.

모든 FastAPI 비즈니스 API 엔드포인트(/api/v1/**)는 이 APIResponse 모델을 반환해야 한다.
단, /health 같은 시스템 엔드포인트는 예외로 plain dict를 반환한다.
"""

from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """에러 상세 정보."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class APIResponse(BaseModel, Generic[T]):
    """통합 API 응답 구조.

    성공 시: status="success", data=결과값
    실패 시: status="error", error=ErrorDetail
    """

    status: str = Field(..., description="응답 상태: 'success' 또는 'error'")
    data: Optional[T] = Field(default=None, description="응답 데이터")  # noqa: UP045
    error: Optional[ErrorDetail] = Field(default=None, description="에러 상세")  # noqa: UP045
    metadata: Optional[dict[str, Any]] = Field(  # noqa: UP045
        default=None, description="메타데이터 (페이지네이션, 실행 시간 등)"
    )
