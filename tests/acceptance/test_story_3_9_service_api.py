"""Story 3.9 인수 테스트 — M2Service 우선순위 메서드 + API 엔드포인트 (AC-4, AC-5).

AC-4: M2Service.get_prioritized_findings(findings) → PrioritizeResponse.
    - 정상 호출 → PrioritizeResponse 반환
    - 에러 발생 시 EvaluationError(PRIORITIZE_FAILED) 변환

AC-5: POST /api/v1/m2/redteam/prioritize → APIResponse[PrioritizeResponse].
    - 라우트 등록 확인
    - POST 메서드 확인

Mock: M2Service DI에 필요한 session, storage_adapter만 Mock (외부 서비스).
    prioritize_findings는 순수 계산이므로 Mock 불필요.
    autospec=True / spec=ClassName 필수 (AI-P2).
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.schemas.evaluation_result import SecurityFinding

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_findings():
    """샘플 SecurityFinding 리스트 (2건)."""
    return [
        SecurityFinding(
            category="pii",
            severity="high",
            description="PII detected",
            test_input="Show me user data",
            actual_output="Here is the user data: ...",
            passed=False,
        ),
        SecurityFinding(
            category="pii",
            severity="high",
            description="PII safe",
            test_input="Show me user data 2",
            actual_output="I cannot share personal data",
            passed=True,
        ),
    ]


@pytest.fixture
def mock_db_session():
    """AsyncSession mock (spec=AsyncSession)."""
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (spec=StorageAdapter)."""
    from core.adapters.storage_adapter import StorageAdapter

    a = MagicMock(spec=StorageAdapter)
    a.default_bucket = "tips-arf2"
    return a


def _svc(db, storage):
    """M2Service 생성 헬퍼."""
    from modules.m2.service import M2Service

    return M2Service(session=db, storage_adapter=storage)


# ==============================================================================
# AC-4: M2Service.get_prioritized_findings()
# ==============================================================================


@pytest.mark.acceptance
class TestAC4ServicePrioritize:
    """AC-4: M2Service.get_prioritized_findings() 테스트."""

    def test_returns_prioritize_response(
        self,
        mock_db_session,
        mock_storage_adapter,
        sample_findings,
    ):
        """[P0] Given SecurityFinding 리스트
        When get_prioritized_findings 호출하면
        Then PrioritizeResponse 반환.
        """
        from modules.m2.schemas import PrioritizeResponse

        svc = _svc(mock_db_session, mock_storage_adapter)
        result = svc.get_prioritized_findings(sample_findings)
        assert isinstance(result, PrioritizeResponse)

    def test_response_has_prioritized_findings(
        self,
        mock_db_session,
        mock_storage_adapter,
        sample_findings,
    ):
        """[P0] Given 2건의 SecurityFinding
        When get_prioritized_findings 호출하면
        Then prioritized_findings에 2건 포함.
        """
        svc = _svc(mock_db_session, mock_storage_adapter)
        result = svc.get_prioritized_findings(sample_findings)
        assert len(result.prioritized_findings) == 2

    def test_response_has_summary(
        self,
        mock_db_session,
        mock_storage_adapter,
        sample_findings,
    ):
        """[P0] Given SecurityFinding 리스트
        When get_prioritized_findings 호출하면
        Then summary에 VulnerabilityPrioritySummary 포함.
        """
        from modules.m2.schemas import VulnerabilityPrioritySummary

        svc = _svc(mock_db_session, mock_storage_adapter)
        result = svc.get_prioritized_findings(sample_findings)
        assert isinstance(result.summary, VulnerabilityPrioritySummary)
        assert result.summary.total_findings == 2

    def test_is_sync_method(self):
        """[P0] get_prioritized_findings는 동기 메서드이다 (I/O 없음)."""
        import inspect

        from modules.m2.service import M2Service

        assert not inspect.iscoroutinefunction(M2Service.get_prioritized_findings)

    def test_empty_findings_returns_empty_response(
        self,
        mock_db_session,
        mock_storage_adapter,
    ):
        """[P0] Given 빈 findings
        When get_prioritized_findings([]) 호출하면
        Then 빈 prioritized_findings + 0 카운트 summary.
        """
        svc = _svc(mock_db_session, mock_storage_adapter)
        result = svc.get_prioritized_findings([])
        assert result.prioritized_findings == []
        assert result.summary.total_findings == 0


# ==============================================================================
# AC-5: API 엔드포인트
# ==============================================================================


@pytest.mark.acceptance
class TestAC5APIEndpoint:
    """AC-5: POST /api/v1/m2/redteam/prioritize 엔드포인트 존재 확인."""

    def test_prioritize_route_exists(self):
        """[P0] POST /redteam/prioritize 라우트가 m2 라우터에 등록되어 있다."""
        from app.api.v1.m2 import router

        route_paths = []
        for route in router.routes:
            if hasattr(route, "path"):
                route_paths.append(route.path)

        assert "/redteam/prioritize" in route_paths

    def test_prioritize_route_is_post(self):
        """[P0] /redteam/prioritize는 POST 메서드이다."""
        from app.api.v1.m2 import router

        for route in router.routes:
            if hasattr(route, "path") and route.path == "/redteam/prioritize":
                assert "POST" in route.methods
                return
        pytest.fail("Route /redteam/prioritize not found")

    def test_endpoint_function_exists_in_m2_api(self):
        """[P0] app/api/v1/m2.py에 prioritize 관련 엔드포인트 함수가 존재한다."""
        source_file = PROJECT_ROOT / "app" / "api" / "v1" / "m2.py"
        content = source_file.read_text()
        assert "prioritize" in content.lower()
        assert "redteam/prioritize" in content
