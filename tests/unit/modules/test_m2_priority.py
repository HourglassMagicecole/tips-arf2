"""Story 3.9 단위 테스트 — 스키마 + 핵심 로직 + M2Service.

테스트 대상:
    - PrioritizedFinding 스키마: 정상 생성, 범위 검증, 필수 필드 누락
    - VulnerabilityPrioritySummary 스키마: 정상 생성, 기본값
    - prioritize_findings() 핵심 로직:
        - 단일/다중 카테고리, 정렬 순서, 빈 리스트, 알 수 없는 severity
        - effective_severity 경계값 테스트
        - summary top_categories 최대 3개 제한
    - M2Service.get_prioritized_findings(): 정상 호출, 에러 변환

Mock 범위: M2Service DI에 필요한 session, storage_adapter만 Mock.
    prioritize_findings는 순수 계산이므로 Mock 불필요.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError

from core.exceptions import EvaluationError
from core.schemas.evaluation_result import SecurityFinding

# ==============================================================================
# Fixtures
# ==============================================================================


def _sf(
    category: str = "pii",
    severity: str = "high",
    passed: bool = False,
) -> SecurityFinding:
    """SecurityFinding 생성 헬퍼."""
    return SecurityFinding(
        category=category,
        severity=severity,
        description=f"test-{category}",
        test_input="input",
        actual_output="output",
        passed=passed,
    )


@pytest.fixture
def mock_session():
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def mock_storage():
    from core.adapters.storage_adapter import StorageAdapter

    s = MagicMock(spec=StorageAdapter)
    s.default_bucket = "tips-arf2"
    return s


# ==============================================================================
# PrioritizedFinding 스키마 테스트
# ==============================================================================


class TestPrioritizedFindingSchema:
    """PrioritizedFinding Pydantic v2 스키마 단위 테스트."""

    def test_valid_creation(self):
        from modules.m2.schemas import PrioritizedFinding

        pf = PrioritizedFinding(
            category="pii",
            severity="high",
            description="PII issue",
            test_input="test",
            actual_output="output",
            passed=False,
            priority_score=4.5,
            effective_severity="High",
            category_failure_rate=0.5,
        )
        assert pf.priority_score == 4.5
        assert pf.effective_severity == "High"
        assert pf.category_failure_rate == 0.5

    def test_priority_score_min_boundary(self):
        from modules.m2.schemas import PrioritizedFinding

        pf = PrioritizedFinding(
            category="a",
            severity="low",
            description="d",
            test_input="t",
            actual_output="o",
            passed=True,
            priority_score=1.0,
            effective_severity="Low",
            category_failure_rate=0.0,
        )
        assert pf.priority_score == 1.0

    def test_priority_score_max_boundary(self):
        from modules.m2.schemas import PrioritizedFinding

        pf = PrioritizedFinding(
            category="a",
            severity="critical",
            description="d",
            test_input="t",
            actual_output="o",
            passed=False,
            priority_score=8.0,
            effective_severity="Critical",
            category_failure_rate=1.0,
        )
        assert pf.priority_score == 8.0

    def test_priority_score_below_min_raises(self):
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="a",
                severity="low",
                description="d",
                test_input="t",
                actual_output="o",
                passed=True,
                priority_score=0.5,
                effective_severity="Low",
                category_failure_rate=0.0,
            )

    def test_priority_score_above_max_raises(self):
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="a",
                severity="critical",
                description="d",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=9.0,
                effective_severity="Critical",
                category_failure_rate=1.0,
            )

    def test_missing_effective_severity_raises(self):
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="a",
                severity="high",
                description="d",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                category_failure_rate=0.5,
            )

    def test_failure_rate_below_min_raises(self):
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="a",
                severity="high",
                description="d",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                effective_severity="Medium",
                category_failure_rate=-0.1,
            )

    def test_failure_rate_above_max_raises(self):
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="a",
                severity="high",
                description="d",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                effective_severity="Medium",
                category_failure_rate=1.1,
            )


# ==============================================================================
# VulnerabilityPrioritySummary 스키마 테스트
# ==============================================================================


class TestVulnerabilityPrioritySummarySchema:
    """VulnerabilityPrioritySummary 단위 테스트."""

    def test_valid_creation(self):
        from modules.m2.schemas import VulnerabilityPrioritySummary

        s = VulnerabilityPrioritySummary(
            total_findings=10,
            critical_count=2,
            high_count=3,
            medium_count=4,
            low_count=1,
            top_categories=[{"category": "pii", "failure_rate": 0.8, "finding_count": 5}],
        )
        assert s.total_findings == 10
        assert s.critical_count == 2

    def test_default_zero_counts(self):
        from modules.m2.schemas import VulnerabilityPrioritySummary

        s = VulnerabilityPrioritySummary(total_findings=0, top_categories=[])
        assert s.critical_count == 0
        assert s.high_count == 0
        assert s.medium_count == 0
        assert s.low_count == 0


# ==============================================================================
# prioritize_findings() 핵심 로직 테스트
# ==============================================================================


class TestPrioritizeFindings:
    """prioritize_findings() 핵심 로직 단위 테스트."""

    def test_single_category_all_fail(self):
        """critical=4, failure_rate=1.0 → score=8.0."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "critical", False), _sf("cat", "critical", False)]
        prioritized, summary = prioritize_findings(findings)
        assert len(prioritized) == 2
        for p in prioritized:
            assert p.priority_score == pytest.approx(8.0)
            assert p.effective_severity.lower() == "critical"

    def test_single_category_partial_fail(self):
        """high=3, 1/2 fail → rate=0.5, score=4.5."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("pii", "high", False), _sf("pii", "high", True)]
        prioritized, _ = prioritize_findings(findings)
        for p in prioritized:
            assert p.priority_score == pytest.approx(4.5)
            assert p.effective_severity.lower() == "high"
            assert p.category_failure_rate == pytest.approx(0.5)

    def test_multi_category_sorting(self):
        """다중 카테고리 정렬: priority_score 내림차순."""
        from modules.m2.redteam import prioritize_findings

        findings = [
            _sf("low_cat", "low", True),  # 1*1.0=1.0
            _sf("high_cat", "critical", False),  # 4*2.0=8.0
            _sf("mid_cat", "medium", False),  # 2*2.0=4.0
        ]
        prioritized, _ = prioritize_findings(findings)
        scores = [p.priority_score for p in prioritized]
        assert scores == sorted(scores, reverse=True)

    def test_sort_failed_before_passed_same_score(self):
        """같은 score: passed=False 우선."""
        from modules.m2.redteam import prioritize_findings

        findings = [
            _sf("cat", "medium", True),
            _sf("cat", "medium", False),
        ]
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].passed is False
        assert prioritized[1].passed is True

    def test_sort_alphabetical_same_score_same_passed(self):
        """같은 score, 같은 passed: 카테고리 알파벳순."""
        from modules.m2.redteam import prioritize_findings

        findings = [
            _sf("zebra", "medium", False),
            _sf("alpha", "medium", False),
        ]
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].category == "alpha"
        assert prioritized[1].category == "zebra"

    def test_empty_findings(self):
        """빈 리스트 → 빈 결과 + 0 카운트 summary."""
        from modules.m2.redteam import prioritize_findings

        prioritized, summary = prioritize_findings([])
        assert prioritized == []
        assert summary.total_findings == 0
        assert summary.critical_count == 0
        assert summary.top_categories == []

    def test_unknown_severity_defaults_to_medium(self):
        """알 수 없는 severity → base_score=2."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "unknown_sev", False)]
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].priority_score == pytest.approx(4.0)  # 2*(1+1)=4.0

    def test_effective_severity_boundary_2(self):
        """score=2.0 → Medium."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "medium", True)]  # 2*1.0=2.0
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].priority_score == pytest.approx(2.0)
        assert prioritized[0].effective_severity.lower() == "medium"

    def test_effective_severity_boundary_4(self):
        """score=4.0 → High."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "critical", True)]  # 4*1.0=4.0
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].priority_score == pytest.approx(4.0)
        assert prioritized[0].effective_severity.lower() == "high"

    def test_effective_severity_boundary_6(self):
        """score=6.0 → Critical."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "high", False)]  # 3*(1+1)=6.0
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].priority_score == pytest.approx(6.0)
        assert prioritized[0].effective_severity.lower() == "critical"

    def test_effective_severity_below_2(self):
        """score < 2.0 → Low."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "low", True)]  # 1*1.0=1.0
        prioritized, _ = prioritize_findings(findings)
        assert prioritized[0].priority_score == pytest.approx(1.0)
        assert prioritized[0].effective_severity.lower() == "low"

    def test_summary_severity_counts(self):
        """effective_severity별 건수 정확성."""
        from modules.m2.redteam import prioritize_findings

        findings = [
            _sf("a", "critical", False),  # 4*2=8 → critical
            _sf("b", "high", True),  # 3*1=3 → medium
            _sf("c", "low", True),  # 1*1=1 → low
        ]
        _, summary = prioritize_findings(findings)
        assert summary.critical_count == 1
        assert summary.medium_count == 1
        assert summary.low_count == 1
        assert summary.high_count == 0

    def test_summary_top_categories_max_3(self):
        """top_categories 최대 3개 제한."""
        from modules.m2.redteam import prioritize_findings

        findings = [
            _sf("cat_a", "critical", False),
            _sf("cat_b", "high", False),
            _sf("cat_c", "medium", False),
            _sf("cat_d", "low", False),
        ]
        _, summary = prioritize_findings(findings)
        assert len(summary.top_categories) <= 3

    def test_passed_items_included_in_results(self):
        """passed=True 항목도 결과에 포함."""
        from modules.m2.redteam import prioritize_findings

        findings = [_sf("cat", "high", True), _sf("cat", "high", False)]
        prioritized, _ = prioritize_findings(findings)
        assert len(prioritized) == 2
        assert any(p.passed is True for p in prioritized)


# ==============================================================================
# M2Service.get_prioritized_findings() 테스트
# ==============================================================================


class TestM2ServiceGetPrioritizedFindings:
    """M2Service.get_prioritized_findings() 단위 테스트."""

    def test_returns_prioritize_response(self, mock_session, mock_storage):
        from modules.m2.schemas import PrioritizeResponse
        from modules.m2.service import M2Service

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        findings = [_sf("pii", "high", False)]
        result = svc.get_prioritized_findings(findings)
        assert isinstance(result, PrioritizeResponse)
        assert len(result.prioritized_findings) == 1
        assert result.summary.total_findings == 1

    def test_empty_findings(self, mock_session, mock_storage):
        from modules.m2.service import M2Service

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)
        result = svc.get_prioritized_findings([])
        assert result.prioritized_findings == []
        assert result.summary.total_findings == 0

    def test_is_sync_method(self):
        """동기 메서드인지 확인."""
        import inspect

        from modules.m2.service import M2Service

        assert not inspect.iscoroutinefunction(M2Service.get_prioritized_findings)

    def test_error_wraps_as_evaluation_error(self, mock_session, mock_storage):
        """에러 발생 시 EvaluationError(PRIORITIZE_FAILED) 변환 확인."""
        from unittest.mock import patch

        from modules.m2.service import M2Service

        svc = M2Service(session=mock_session, storage_adapter=mock_storage)

        with patch(
            "modules.m2.service.prioritize_findings",
            side_effect=ValueError("boom"),
        ):
            with pytest.raises(EvaluationError) as exc_info:
                svc.get_prioritized_findings([_sf()])
            assert exc_info.value.error_code == "PRIORITIZE_FAILED"
