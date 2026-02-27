"""APIResponse 및 ErrorDetail 단위 테스트.

core/schemas/response.py의 APIResponse, ErrorDetail 모델이 올바르게 동작하는지 검증한다.
- 성공/에러 응답 생성
- 제네릭 타입 검증
- ErrorDetail 필드 검증
- 직렬화(model_dump) 검증
"""

import pytest
from pydantic import ValidationError

from core.schemas.response import APIResponse, ErrorDetail


class TestErrorDetail:
    """ErrorDetail 모델 검증."""

    def test_error_detail_with_all_fields(self) -> None:
        """ErrorDetail에 code, message, details를 모두 설정할 수 있다."""
        ed = ErrorDetail(
            code="NOT_FOUND",
            message="Resource not found",
            details={"resource_id": "123"},
        )
        assert ed.code == "NOT_FOUND"
        assert ed.message == "Resource not found"
        assert ed.details == {"resource_id": "123"}

    def test_error_detail_details_default_empty_dict(self) -> None:
        """ErrorDetail.details 기본값은 빈 dict이다."""
        ed = ErrorDetail(code="ERR", message="msg")
        assert ed.details == {}

    def test_error_detail_requires_code_and_message(self) -> None:
        """ErrorDetail은 code와 message가 필수이다."""
        with pytest.raises(ValidationError):
            ErrorDetail()  # type: ignore[call-arg]


class TestAPIResponse:
    """APIResponse 모델 검증."""

    def test_success_response(self) -> None:
        """성공 응답을 생성할 수 있다."""
        resp = APIResponse(status="success", data={"key": "value"})
        assert resp.status == "success"
        assert resp.data == {"key": "value"}
        assert resp.error is None
        assert resp.metadata is None

    def test_error_response(self) -> None:
        """에러 응답을 ErrorDetail과 함께 생성할 수 있다."""
        error = ErrorDetail(
            code="NOT_FOUND",
            message="Resource not found",
            details={"resource_id": "123"},
        )
        resp = APIResponse(status="error", error=error)
        assert resp.status == "error"
        assert resp.data is None
        assert resp.error is not None
        assert resp.error.code == "NOT_FOUND"

    def test_response_with_metadata(self) -> None:
        """metadata 필드가 올바르게 동작한다."""
        resp = APIResponse(
            status="success",
            data="result",
            metadata={"requested_at": "2026-01-01T00:00:00"},
        )
        assert resp.metadata == {"requested_at": "2026-01-01T00:00:00"}

    def test_status_is_required(self) -> None:
        """status 필드는 필수이다."""
        with pytest.raises(ValidationError):
            APIResponse()  # type: ignore[call-arg]

    def test_data_default_none(self) -> None:
        """data 기본값은 None이다."""
        resp = APIResponse(status="success")
        assert resp.data is None

    def test_error_default_none(self) -> None:
        """error 기본값은 None이다."""
        resp = APIResponse(status="success")
        assert resp.error is None

    def test_generic_type_dict(self) -> None:
        """APIResponse[dict] 제네릭 타입이 동작한다."""
        resp: APIResponse[dict] = APIResponse(status="success", data={"foo": "bar"})
        assert isinstance(resp.data, dict)

    def test_generic_type_list(self) -> None:
        """APIResponse[list] 제네릭 타입이 동작한다."""
        resp: APIResponse[list] = APIResponse(status="success", data=[1, 2, 3])
        assert isinstance(resp.data, list)

    def test_serialization(self) -> None:
        """model_dump()로 직렬화할 수 있다."""
        error = ErrorDetail(code="ERR", message="fail", details={"x": 1})
        resp = APIResponse(status="error", error=error)
        data = resp.model_dump()
        assert data["status"] == "error"
        assert data["error"]["code"] == "ERR"
        assert data["error"]["message"] == "fail"
        assert data["error"]["details"] == {"x": 1}


class TestAPIResponseExport:
    """core/schemas/__init__.py에서 export 확인."""

    def test_import_from_schemas_package(self) -> None:
        """core.schemas에서 APIResponse, ErrorDetail을 import할 수 있다."""
        from core.schemas import APIResponse, ErrorDetail

        assert APIResponse is not None
        assert ErrorDetail is not None
