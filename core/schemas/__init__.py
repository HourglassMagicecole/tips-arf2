"""Core schemas 패키지.

Pydantic v2 내부 스키마를 제공한다.
"""

from core.schemas.response import APIResponse, ErrorDetail

__all__ = ["APIResponse", "ErrorDetail"]
