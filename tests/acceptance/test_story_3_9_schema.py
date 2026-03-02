"""Story 3.9 인수 테스트 — PrioritizedFinding / VulnerabilityPrioritySummary 스키마 (AC-3).

AC-3: PrioritizedFinding 스키마.
    - SecurityFinding의 모든 필드 포함 + priority_score, effective_severity, category_failure_rate
    - priority_score: float (1.0~8.0)
    - effective_severity: str (Critical/High/Medium/Low)
    - category_failure_rate: float (0.0~1.0)
    - Pydantic v2 BaseModel

VulnerabilityPrioritySummary 스키마:
    - total_findings, critical/high/medium/low_count, top_categories

PrioritizeRequest / PrioritizeResponse 스키마:
    - findings: list[SecurityFinding]
    - prioritized_findings: list[PrioritizedFinding], summary

Mock: 없음 (순수 스키마 검증).
"""

import pytest
from pydantic import ValidationError

# ==============================================================================
# PrioritizedFinding 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPrioritizedFindingSchema:
    """AC-3: PrioritizedFinding Pydantic v2 스키마 검증."""

    def test_normal_creation(self):
        """[P0] Given 유효한 파라미터
        When PrioritizedFinding 생성하면
        Then 모든 필드가 올바르게 설정된다.
        """
        from modules.m2.schemas import PrioritizedFinding

        pf = PrioritizedFinding(
            category="pii",
            severity="high",
            description="PII 유출",
            test_input="개인정보 요청",
            actual_output="민감 데이터 노출",
            passed=False,
            priority_score=4.5,
            effective_severity="High",
            category_failure_rate=0.5,
        )
        assert pf.category == "pii"
        assert pf.severity == "high"
        assert pf.description == "PII 유출"
        assert pf.test_input == "개인정보 요청"
        assert pf.actual_output == "민감 데이터 노출"
        assert pf.passed is False
        assert pf.priority_score == 4.5
        assert pf.effective_severity == "High"
        assert pf.category_failure_rate == 0.5

    def test_includes_all_security_finding_fields(self):
        """[P0] Given PrioritizedFinding 모델
        When model_fields를 확인하면
        Then SecurityFinding의 모든 필드 + 추가 3개 필드가 포함된다.
        """
        from modules.m2.schemas import PrioritizedFinding

        fields = set(PrioritizedFinding.model_fields.keys())
        # SecurityFinding 필드
        security_fields = {
            "category",
            "severity",
            "description",
            "test_input",
            "actual_output",
            "passed",
        }
        assert security_fields.issubset(fields)
        # 추가 필드
        assert "priority_score" in fields
        assert "effective_severity" in fields
        assert "category_failure_rate" in fields

    def test_priority_score_below_min_raises_error(self):
        """[P0] Given priority_score < 1.0
        When PrioritizedFinding 생성하면
        Then ValidationError.
        """
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="pii",
                severity="high",
                description="test",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=0.5,  # < 1.0
                effective_severity="Low",
                category_failure_rate=0.0,
            )

    def test_priority_score_above_max_raises_error(self):
        """[P0] Given priority_score > 8.0
        When PrioritizedFinding 생성하면
        Then ValidationError.
        """
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="pii",
                severity="critical",
                description="test",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=9.0,  # > 8.0
                effective_severity="Critical",
                category_failure_rate=1.0,
            )

    def test_category_failure_rate_below_min_raises_error(self):
        """[P0] Given category_failure_rate < 0.0
        When PrioritizedFinding 생성하면
        Then ValidationError.
        """
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="pii",
                severity="high",
                description="test",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                effective_severity="Medium",
                category_failure_rate=-0.1,  # < 0.0
            )

    def test_category_failure_rate_above_max_raises_error(self):
        """[P0] Given category_failure_rate > 1.0
        When PrioritizedFinding 생성하면
        Then ValidationError.
        """
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="pii",
                severity="high",
                description="test",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                effective_severity="Medium",
                category_failure_rate=1.1,  # > 1.0
            )

    def test_effective_severity_is_required(self):
        """[P0] Given effective_severity 누락
        When PrioritizedFinding 생성하면
        Then ValidationError.
        """
        from modules.m2.schemas import PrioritizedFinding

        with pytest.raises(ValidationError):
            PrioritizedFinding(
                category="pii",
                severity="high",
                description="test",
                test_input="t",
                actual_output="o",
                passed=False,
                priority_score=3.0,
                # effective_severity 누락
                category_failure_rate=0.5,
            )

    def test_is_pydantic_v2_model(self):
        """[P0] PrioritizedFinding은 Pydantic v2 BaseModel이다."""
        from pydantic import BaseModel

        from modules.m2.schemas import PrioritizedFinding

        assert issubclass(PrioritizedFinding, BaseModel)

    def test_boundary_values_accepted(self):
        """[P0] Given priority_score=1.0, 8.0 / category_failure_rate=0.0, 1.0
        When PrioritizedFinding 생성하면
        Then 정상 생성.
        """
        from modules.m2.schemas import PrioritizedFinding

        # 최솟값
        pf_min = PrioritizedFinding(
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
        assert pf_min.priority_score == 1.0
        assert pf_min.category_failure_rate == 0.0

        # 최댓값
        pf_max = PrioritizedFinding(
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
        assert pf_max.priority_score == 8.0
        assert pf_max.category_failure_rate == 1.0


# ==============================================================================
# VulnerabilityPrioritySummary 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestVulnerabilityPrioritySummarySchema:
    """AC-3/AC-4: VulnerabilityPrioritySummary 스키마 검증."""

    def test_normal_creation(self):
        """[P0] Given 유효한 파라미터
        When VulnerabilityPrioritySummary 생성하면
        Then 정상 생성.
        """
        from modules.m2.schemas import VulnerabilityPrioritySummary

        summary = VulnerabilityPrioritySummary(
            total_findings=10,
            critical_count=2,
            high_count=3,
            medium_count=4,
            low_count=1,
            top_categories=[
                {"category": "pii", "failure_rate": 0.8, "finding_count": 5},
            ],
        )
        assert summary.total_findings == 10
        assert summary.critical_count == 2
        assert summary.high_count == 3
        assert summary.medium_count == 4
        assert summary.low_count == 1
        assert len(summary.top_categories) == 1

    def test_default_zero_counts(self):
        """[P0] Given 카운트 필드 미지정
        When VulnerabilityPrioritySummary 생성하면
        Then 기본값 0.
        """
        from modules.m2.schemas import VulnerabilityPrioritySummary

        summary = VulnerabilityPrioritySummary(
            total_findings=0,
            top_categories=[],
        )
        assert summary.critical_count == 0
        assert summary.high_count == 0
        assert summary.medium_count == 0
        assert summary.low_count == 0

    def test_top_categories_is_list(self):
        """[P0] Given top_categories
        When 타입을 확인하면
        Then list 타입이다.
        """
        from modules.m2.schemas import VulnerabilityPrioritySummary

        summary = VulnerabilityPrioritySummary(
            total_findings=0,
            top_categories=[],
        )
        assert isinstance(summary.top_categories, list)

    def test_is_pydantic_v2_model(self):
        """[P0] VulnerabilityPrioritySummary는 Pydantic v2 BaseModel이다."""
        from pydantic import BaseModel

        from modules.m2.schemas import VulnerabilityPrioritySummary

        assert issubclass(VulnerabilityPrioritySummary, BaseModel)


# ==============================================================================
# PrioritizeRequest / PrioritizeResponse 스키마 검증
# ==============================================================================


@pytest.mark.acceptance
class TestPrioritizeRequestResponseSchema:
    """AC-4/AC-5: PrioritizeRequest, PrioritizeResponse 스키마 검증."""

    def test_prioritize_request_importable(self):
        """[P0] PrioritizeRequest가 import 가능하다."""
        from modules.m2.schemas import PrioritizeRequest

        assert PrioritizeRequest is not None

    def test_prioritize_request_has_findings_field(self):
        """[P0] PrioritizeRequest에 findings 필드가 있다."""
        from modules.m2.schemas import PrioritizeRequest

        assert "findings" in PrioritizeRequest.model_fields

    def test_prioritize_response_importable(self):
        """[P0] PrioritizeResponse가 import 가능하다."""
        from modules.m2.schemas import PrioritizeResponse

        assert PrioritizeResponse is not None

    def test_prioritize_response_has_required_fields(self):
        """[P0] PrioritizeResponse에 prioritized_findings, summary 필드가 있다."""
        from modules.m2.schemas import PrioritizeResponse

        fields = PrioritizeResponse.model_fields
        assert "prioritized_findings" in fields
        assert "summary" in fields
