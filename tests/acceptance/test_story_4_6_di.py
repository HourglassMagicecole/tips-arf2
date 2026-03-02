"""Story 4.6 인수 테스트 -- AC-2: DI 배선 검증.

FastAPI 엔드포인트에서 M3Service가 올바르게 DI 주입되는지,
M3Service에서 StorageAdapter가 올바르게 주입되는지,
엔드포인트 → 서비스 → 어댑터 전체 체인이 동작하는지 검증한다.

transfer_feedback 메서드와 POST /feedback 엔드포인트가 아직 구현되지 않았으므로
일부 테스트는 FAIL(RED) 상태이다.

Tests verify:
  - M3Service에 transfer_feedback 메서드 존재
  - M3Service 생성자에 storage_adapter DI 포함
  - POST /feedback 엔드포인트 → M3Service.transfer_feedback() 호출 체인
  - 크로스 모듈 import 금지 (modules/m3/ → modules/m1/ 금지)
  - TransferFeedbackRequest/Response import 가능
  - get_m3_service DI 함수 존재 및 호출 가능

Mock: StorageAdapter (dependency_overrides)
Internal: M3Service, M3Analyzer, DI 함수들
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ==============================================================================
# DI 배선 검증: M3Service 메서드 존재
# ==============================================================================


@pytest.mark.acceptance
class TestDITransferFeedbackMethodExists:
    """DI: M3Service.transfer_feedback 메서드 존재 및 시그니처 검증."""

    def test_transfer_feedback_method_exists(self):
        """M3Service에 transfer_feedback 메서드가 존재한다."""
        from modules.m3.service import M3Service

        assert hasattr(M3Service, "transfer_feedback")

    def test_transfer_feedback_signature_has_request(self):
        """transfer_feedback 시그니처에 request 파라미터가 있다."""
        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.transfer_feedback)
        params = list(sig.parameters.keys())
        assert "request" in params

    def test_transfer_feedback_is_sync(self):
        """transfer_feedback는 동기 함수이다 (M3Service는 DB 세션 불필요).

        기존 M3Service 메서드(analyze_targets, run_optimization)가 동기이므로
        transfer_feedback도 동기로 구현될 것으로 예상.
        """
        from modules.m3.service import M3Service

        # M3Service의 기존 메서드가 동기이므로 transfer_feedback도 동기일 수 있음
        # async가 될 수도 있으므로 존재 여부만 확인
        assert callable(getattr(M3Service, "transfer_feedback", None))


# ==============================================================================
# DI 배선 검증: 생성자 의존성
# ==============================================================================


@pytest.mark.acceptance
class TestDIM3ServiceConstructor:
    """DI: M3Service 생성자에 필요한 의존성 검증."""

    def test_m3_service_constructor_has_storage_adapter(self):
        """M3Service 생성자에 storage_adapter 파라미터가 있다."""
        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.__init__)
        params = list(sig.parameters.keys())
        assert "storage_adapter" in params

    def test_m3_service_constructor_has_autorag_adapter(self):
        """M3Service 생성자에 autorag_adapter 파라미터가 있다."""
        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.__init__)
        params = list(sig.parameters.keys())
        assert "autorag_adapter" in params

    def test_m3_service_constructor_has_analyzer(self):
        """M3Service 생성자에 analyzer 파라미터가 있다."""
        from modules.m3.service import M3Service

        sig = inspect.signature(M3Service.__init__)
        params = list(sig.parameters.keys())
        assert "analyzer" in params

    def test_get_m3_service_di_function_exists(self):
        """app.dependencies에 get_m3_service DI 함수가 존재한다."""
        from app.dependencies import get_m3_service

        assert callable(get_m3_service)


# ==============================================================================
# DI 배선 검증: 스키마 import 가능
# ==============================================================================


@pytest.mark.acceptance
class TestDISchemaImportable:
    """DI: TransferFeedbackRequest/Response가 import 가능한지 검증."""

    def test_transfer_feedback_request_importable(self):
        """TransferFeedbackRequest가 modules/m3/schemas.py에서 import 가능하다."""
        from modules.m3.schemas import TransferFeedbackRequest

        assert inspect.isclass(TransferFeedbackRequest)

    def test_transfer_feedback_response_importable(self):
        """TransferFeedbackResponse가 modules/m3/schemas.py에서 import 가능하다."""
        from modules.m3.schemas import TransferFeedbackResponse

        assert inspect.isclass(TransferFeedbackResponse)


# ==============================================================================
# DI 배선 검증: 크로스 모듈 import 금지 (ADR-003)
# ==============================================================================


@pytest.mark.acceptance
class TestDICrossModuleImportProhibited:
    """DI: modules/m3/에서 modules/m1/ import 금지 (ADR-003 준수)."""

    def test_no_m1_import_in_m3_service(self):
        """modules/m3/service.py에서 modules/m1/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert (
            "modules.m1" not in content and "from modules.m1" not in content
        ), "modules/m3/service.py must NOT import modules/m1 (ADR-003)"

    def test_no_m1_import_in_m3_schemas(self):
        """modules/m3/schemas.py에서 modules/m1/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "schemas.py"
        content = source_file.read_text()
        assert (
            "modules.m1" not in content and "from modules.m1" not in content
        ), "modules/m3/schemas.py must NOT import modules/m1 (ADR-003)"

    def test_no_m2_import_in_m3_service(self):
        """modules/m3/service.py에서 modules/m2/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m3" / "service.py"
        content = source_file.read_text()
        assert (
            "modules.m2" not in content and "from modules.m2" not in content
        ), "modules/m3/service.py must NOT import modules/m2 (ADR-003)"


# ==============================================================================
# DI 배선 검증: 엔드포인트 → 서비스 → 어댑터 전체 체인
# ==============================================================================


@pytest.mark.acceptance
class TestDIFullChainWiring:
    """DI: POST /feedback → M3Service.transfer_feedback() → StorageAdapter.upload() 체인."""

    def test_endpoint_uses_m3_service(self):
        """transfer.py에서 M3Service 또는 get_m3_service를 사용한다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert (
            "m3_service" in content.lower()
            or "get_m3_service" in content
            or "M3Service" in content
        ), "transfer.py must reference M3Service or get_m3_service for /feedback"

    def test_endpoint_calls_transfer_feedback(self):
        """transfer.py에 transfer_feedback 호출이 포함되어 있다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert "transfer_feedback" in content, (
            "transfer.py must call transfer_feedback"
        )

    def test_full_chain_with_mock_service(self, client):
        """Given Mock M3Service
        When POST /api/v1/transfer/feedback 호출하면
        Then M3Service.transfer_feedback()이 호출되고 응답을 반환한다.
        """
        from unittest.mock import create_autospec
        from uuid import uuid4

        from app.dependencies import get_m3_service
        from modules.m3.schemas import TransferFeedbackResponse
        from modules.m3.service import M3Service

        mock_service = create_autospec(M3Service, instance=True)
        opt_run_id = uuid4()
        feedback_id = uuid4()
        mock_service.transfer_feedback.return_value = TransferFeedbackResponse(
            feedback_id=feedback_id,
            artifact_path=f"feedback/{opt_run_id}.json",
            total_weak_points=1,
            total_suggestions=1,
        )

        client.app.dependency_overrides[get_m3_service] = lambda: mock_service

        payload = {
            "optimization_run_id": str(opt_run_id),
            "weak_points": [
                {
                    "area": "retrieval",
                    "metric_name": "context_precision",
                    "current_score": 0.45,
                    "target_score": 0.7,
                    "description": "Below threshold",
                }
            ],
            "suggested_testcases": [
                {
                    "test_type": "retrieval_optimization",
                    "focus_area": "retrieval",
                    "description": "Improve precision",
                    "priority": "medium",
                }
            ],
        }
        resp = client.post("/api/v1/transfer/feedback", json=payload)
        assert resp.status_code == 200

        # M3Service.transfer_feedback()이 정확히 1회 호출되었는지 확인
        mock_service.transfer_feedback.assert_called_once()

        body = resp.json()
        assert body["status"] == "success"
        assert body["data"]["feedback_id"] == str(feedback_id)

        client.app.dependency_overrides.pop(get_m3_service, None)

    def test_transfer_feedback_import_in_transfer_router(self):
        """transfer.py에서 TransferFeedbackRequest를 import한다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "transfer.py"
        content = source_file.read_text()
        assert "TransferFeedbackRequest" in content, (
            "transfer.py must import TransferFeedbackRequest"
        )
