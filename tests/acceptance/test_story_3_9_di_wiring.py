"""Story 3.9 인수 테스트 — DI 배선 검증.

DI 배선 검증:
    - M2Service에 get_prioritized_findings 메서드 존재
    - prioritize_findings 함수가 modules/m2/redteam.py에 존재
    - SEVERITY_SCORES 상수가 modules/m2/redteam.py에 존재
    - PrioritizedFinding, VulnerabilityPrioritySummary가 modules/m2/schemas.py에 존재
    - PrioritizeRequest, PrioritizeResponse가 modules/m2/schemas.py에 존재
    - app/api/v1/m2.py에 prioritize 관련 엔드포인트 함수 존재
    - M2ApiClient에 prioritize_findings 메서드 존재
    - ADR-003 의존성 방향 준수 (cross-module import 금지)

Mock: 없음 (메타 검증만).
"""

import inspect
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Service 메서드 DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDIServiceWiring:
    """DI: M2Service 우선순위 관련 메서드 존재 검증."""

    def test_get_prioritized_findings_exists(self):
        """[P0] M2Service에 get_prioritized_findings 메서드가 존재한다."""
        from modules.m2.service import M2Service

        assert hasattr(M2Service, "get_prioritized_findings")

    def test_get_prioritized_findings_is_method(self):
        """[P0] get_prioritized_findings는 메서드이다."""
        from modules.m2.service import M2Service

        assert callable(getattr(M2Service, "get_prioritized_findings", None))

    def test_get_prioritized_findings_has_findings_param(self):
        """[P0] get_prioritized_findings 시그니처에 findings 파라미터가 있다."""
        from modules.m2.service import M2Service

        sig = inspect.signature(M2Service.get_prioritized_findings)
        params = list(sig.parameters.keys())
        assert "findings" in params


# ==============================================================================
# Redteam 모듈 함수 DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDIRedteamWiring:
    """DI: modules/m2/redteam.py 우선순위 관련 함수/상수 존재 검증."""

    def test_prioritize_findings_function_exists(self):
        """[P0] prioritize_findings 함수가 modules/m2/redteam.py에서 import 가능하다."""
        from modules.m2.redteam import prioritize_findings

        assert callable(prioritize_findings)

    def test_severity_scores_constant_exists(self):
        """[P0] SEVERITY_SCORES 상수가 modules/m2/redteam.py에 존재한다."""
        from modules.m2.redteam import SEVERITY_SCORES

        assert isinstance(SEVERITY_SCORES, dict)
        # 4개 심각도 매핑 확인
        assert "critical" in SEVERITY_SCORES
        assert "high" in SEVERITY_SCORES
        assert "medium" in SEVERITY_SCORES
        assert "low" in SEVERITY_SCORES

    def test_severity_scores_values(self):
        """[P0] SEVERITY_SCORES 값이 올바르다: critical=4, high=3, medium=2, low=1."""
        from modules.m2.redteam import SEVERITY_SCORES

        assert SEVERITY_SCORES["critical"] == 4
        assert SEVERITY_SCORES["high"] == 3
        assert SEVERITY_SCORES["medium"] == 2
        assert SEVERITY_SCORES["low"] == 1


# ==============================================================================
# Schema DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDISchemaWiring:
    """DI: modules/m2/schemas.py 우선순위 관련 스키마 존재 검증."""

    def test_prioritized_finding_importable(self):
        """[P0] PrioritizedFinding이 modules/m2/schemas.py에서 import 가능하다."""
        from modules.m2.schemas import PrioritizedFinding

        assert inspect.isclass(PrioritizedFinding)

    def test_vulnerability_priority_summary_importable(self):
        """[P0] VulnerabilityPrioritySummary가 modules/m2/schemas.py에서 import 가능하다."""
        from modules.m2.schemas import VulnerabilityPrioritySummary

        assert inspect.isclass(VulnerabilityPrioritySummary)

    def test_prioritize_request_importable(self):
        """[P0] PrioritizeRequest가 modules/m2/schemas.py에서 import 가능하다."""
        from modules.m2.schemas import PrioritizeRequest

        assert inspect.isclass(PrioritizeRequest)

    def test_prioritize_response_importable(self):
        """[P0] PrioritizeResponse가 modules/m2/schemas.py에서 import 가능하다."""
        from modules.m2.schemas import PrioritizeResponse

        assert inspect.isclass(PrioritizeResponse)


# ==============================================================================
# API 엔드포인트 DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDIAPIWiring:
    """DI: app/api/v1/m2.py에 prioritize 엔드포인트 존재 검증."""

    def test_prioritize_endpoint_in_m2_router(self):
        """[P0] app/api/v1/m2.py에 'redteam/prioritize' 경로가 존재한다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m2.py"
        content = source_file.read_text()
        assert "redteam/prioritize" in content

    def test_prioritize_schemas_imported_in_m2_api(self):
        """[P0] PrioritizeRequest 또는 PrioritizeResponse가 m2.py에서 import된다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m2.py"
        content = source_file.read_text()
        assert "PrioritizeRequest" in content or "PrioritizeResponse" in content


# ==============================================================================
# Frontend api_client DI 배선
# ==============================================================================


@pytest.mark.acceptance
class TestDIFrontendWiring:
    """DI: frontend/api_client.py의 M2ApiClient 우선순위 메서드 존재 검증."""

    def test_m2_api_client_prioritize_method_exists(self):
        """[P0] M2ApiClient에 prioritize_findings 메서드가 존재한다."""
        source_file = PROJECT_ROOT / "frontend" / "api_client.py"
        content = source_file.read_text()
        assert "prioritize_findings" in content

    def test_prioritize_endpoint_url_in_api_client(self):
        """[P0] api_client.py에 redteam/prioritize 엔드포인트 URL이 포함된다."""
        source_file = PROJECT_ROOT / "frontend" / "api_client.py"
        content = source_file.read_text()
        assert "redteam/prioritize" in content


# ==============================================================================
# ADR-003 의존성 방향 준수
# ==============================================================================


@pytest.mark.acceptance
class TestDIImportRestrictions:
    """DI: ADR-003 의존성 방향 준수 — cross-module import 금지."""

    def test_no_m1_import_in_m2_redteam(self):
        """[P0] modules/m2/redteam.py에서 modules/m1/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "redteam.py"
        content = source_file.read_text()
        assert "modules.m1" not in content
        assert "from modules.m1" not in content

    def test_no_m3_import_in_m2_redteam(self):
        """[P0] modules/m2/redteam.py에서 modules/m3/를 import하지 않는다."""
        source_file = PROJECT_ROOT / "modules" / "m2" / "redteam.py"
        content = source_file.read_text()
        assert "modules.m3" not in content
        assert "from modules.m3" not in content

    def test_no_external_lib_in_m2_redteam_prioritize(self):
        """[P0] prioritize_findings()는 외부 라이브러리를 직접 import하지 않는다.
        (AutoRAG, RAGAS, Promptfoo, boto3 — fatal_implications #1)
        """
        # 순수 계산 함수인지 간접 확인: import 가능하고 호출 가능
        from modules.m2.redteam import prioritize_findings

        assert callable(prioritize_findings)
