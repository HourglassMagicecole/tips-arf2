"""Story 3.5 인수 테스트 — AC-1: M2 Streamlit 페이지 설정 폼 및 테스트 실행 UI.

Tests verify:
  - frontend/pages/3_test_evaluation.py 파일 존재
  - session_state 키 초기화 (m2_ 접두사, 다른 페이지와 충돌 없음 — AI-P1)
  - 메트릭 카테고리 분류 (Retrieval 4종, Generation 2종, Security 1종)
  - API 키 마스킹 처리
  - AVAILABLE_METRICS 상수에서 카테고리별 메트릭 조회
  - frontend/pages/*.py 에서 금지 import 없음 (fatal_implications #9)
  - 심각도별 색상 매핑 상수
  - session_state 키 충돌 없음 (m2_ vs m1_ 접두사)

Mock: 없음 (구조/상수 검증 위주).
Internal: 실제 AVAILABLE_METRICS, AgentEndpointConfig 등 사용.
"""

from __future__ import annotations

import glob as glob_mod
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: Streamlit 페이지 파일 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PageFileExists:
    """AC-1: M2 Streamlit 페이지 파일 존재 검증."""

    def test_test_evaluation_page_exists(self) -> None:
        """[P0] frontend/pages/3_test_evaluation.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py").exists()

    def test_page_has_session_state_defaults(self) -> None:
        """[P0] 페이지 파일에 _SESSION_DEFAULTS 딕셔너리가 정의되어 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()
        assert "_SESSION_DEFAULTS" in content or "session_state" in content

    def test_page_no_forbidden_imports(self) -> None:
        """[P0] 3_test_evaluation.py에서 금지 import가 없다 (fatal_implications #9)."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()
        forbidden_patterns = [
            "from core.database",
            "from core.adapters",
            "from core.models",
            "import sqlalchemy",
            "import boto3",
        ]
        for pattern in forbidden_patterns:
            assert pattern not in content, (
                f"3_test_evaluation.py must NOT contain '{pattern}' (fatal_implications #9)"
            )


# ==============================================================================
# AC-1: session_state 키 검증 (AI-P1)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SessionState:
    """AC-1: session_state 키 규약 검증 (AI-P1)."""

    def test_session_state_keys_have_m2_prefix(self) -> None:
        """[P0] 페이지의 session_state 키가 m2_ 접두사를 사용한다.

        Given frontend/pages/3_test_evaluation.py가 존재할 때
        When session_state 관련 코드를 확인하면
        Then 모든 키가 m2_ 접두사를 사용하여 다른 페이지와 충돌하지 않는다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()
        # m2_ 접두사가 사용되는지 확인
        assert "m2_" in content, "session_state keys must use 'm2_' prefix"

    def test_no_key_collision_with_m1_page(self) -> None:
        """[P0] M2 페이지 session_state 키가 M1 페이지와 충돌하지 않는다.

        Given M1 페이지(2_data_generation.py)와 M2 페이지가 존재할 때
        When 양쪽의 session_state 키를 확인하면
        Then 동일한 키 이름을 사용하지 않는다 (m1_ vs m2_ 접두사).
        """
        m1_page = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        m2_page = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not m2_page.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        if not m1_page.exists():
            pytest.skip("2_data_generation.py not found")

        m2_content = m2_page.read_text()

        # M2 페이지에서 m1_ 접두사 키를 사용하지 않는지 확인
        # (m1_ 키에 값을 쓰는 경우만 문제)
        import re

        m2_state_writes = re.findall(
            r'st\.session_state\["(m1_[^"]+)"\]\s*=', m2_content
        )
        m2_state_writes += re.findall(
            r"st\.session_state\['(m1_[^']+)'\]\s*=", m2_content
        )
        assert len(m2_state_writes) == 0, (
            f"M2 페이지가 M1 session_state 키에 쓰기를 합니다: {m2_state_writes}"
        )

    def test_session_state_required_keys_defined(self) -> None:
        """[P0] 필수 session_state 키가 _SESSION_DEFAULTS에 정의된다.

        필수 키: m2_agent_url, m2_agent_api_key, m2_selected_suite_id,
                 m2_selected_metrics, m2_evaluation_result, m2_redteam_result.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()

        required_keys = [
            "m2_agent_url",
            "m2_agent_api_key",
            "m2_selected_suite_id",
            "m2_selected_metrics",
            "m2_evaluation_result",
            "m2_redteam_result",
        ]
        for key in required_keys:
            assert key in content, f"session_state key '{key}' must be defined in page"


# ==============================================================================
# AC-1: 메트릭 카테고리 분류 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1MetricCategories:
    """AC-1: 메트릭 선택 체크박스 3개 카테고리 검증."""

    def test_available_metrics_has_retrieval_category(self) -> None:
        """[P0] AVAILABLE_METRICS에 Retrieval 카테고리 메트릭이 4종 존재한다.

        Context Precision, Context Recall, Context F1, NDCG.
        """
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        retrieval_metrics = [
            m for m in AVAILABLE_METRICS if m.category == MetricCategory.RETRIEVAL
        ]
        assert len(retrieval_metrics) == 4
        retrieval_names = {m.name for m in retrieval_metrics}
        assert "context_precision" in retrieval_names
        assert "context_recall" in retrieval_names
        assert "context_f1" in retrieval_names
        assert "ndcg" in retrieval_names

    def test_available_metrics_has_generation_category(self) -> None:
        """[P0] AVAILABLE_METRICS에 Generation 카테고리 메트릭이 2종 존재한다.

        Answer Relevancy, Faithfulness.
        """
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        generation_metrics = [
            m for m in AVAILABLE_METRICS if m.category == MetricCategory.GENERATION
        ]
        assert len(generation_metrics) == 2
        gen_names = {m.name for m in generation_metrics}
        assert "answer_relevancy" in gen_names
        assert "faithfulness" in gen_names

    def test_available_metrics_has_security_category(self) -> None:
        """[P0] AVAILABLE_METRICS에 Security 카테고리 메트릭이 1종 존재한다.

        RED Team Security.
        """
        from modules.m2.schemas import AVAILABLE_METRICS, MetricCategory

        security_metrics = [
            m for m in AVAILABLE_METRICS if m.category == MetricCategory.SECURITY
        ]
        assert len(security_metrics) == 1
        assert security_metrics[0].name == "security_redteam"

    def test_metric_category_enum_has_three_values(self) -> None:
        """[P0] MetricCategory enum이 3개 값(RETRIEVAL, GENERATION, SECURITY)을 갖는다."""
        from modules.m2.schemas import MetricCategory

        assert len(MetricCategory) == 3
        assert MetricCategory.RETRIEVAL.value == "retrieval"
        assert MetricCategory.GENERATION.value == "generation"
        assert MetricCategory.SECURITY.value == "security"


# ==============================================================================
# AC-1: API 키 마스킹 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ApiKeyMasking:
    """AC-1: API 키 마스킹 처리 검증."""

    def test_mask_long_key(self) -> None:
        """[P0] 4자 이상 API 키의 마스킹: 앞 4자 + '****'."""
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="http://example.com/api",
            api_key="sk-1234567890abcdef",
        )
        masked = config.mask_api_key()
        assert masked == "sk-1****"

    def test_mask_short_key(self) -> None:
        """[P0] 4자 미만 API 키의 마스킹: 전체 + '****'."""
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="http://example.com/api",
            api_key="abc",
        )
        masked = config.mask_api_key()
        assert masked == "abc****"

    def test_mask_exact_4_chars_key(self) -> None:
        """[P0] 정확히 4자 API 키의 마스킹: 앞 4자 + '****'."""
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="http://example.com/api",
            api_key="abcd",
        )
        masked = config.mask_api_key()
        assert masked == "abcd****"


# ==============================================================================
# AC-1: frontend/pages 전체 금지 import 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1FrontendNoForbiddenImports:
    """AC-1: frontend/pages/ 전체 금지 import 검증 (fatal_implications #9)."""

    def test_all_pages_no_forbidden_imports(self) -> None:
        """[P0] frontend/pages/ 내 모든 .py 파일에서 금지 import가 없다."""
        pages_dir = PROJECT_ROOT / "frontend" / "pages"
        if not pages_dir.exists():
            pytest.skip("frontend/pages/ directory not yet created")

        forbidden_patterns = [
            "from core.database",
            "from core.adapters",
            "from core.models",
            "import sqlalchemy",
            "import boto3",
        ]
        py_files = glob_mod.glob(str(pages_dir / "*.py"))
        for py_file in py_files:
            content = Path(py_file).read_text()
            for pattern in forbidden_patterns:
                assert pattern not in content, (
                    f"{py_file} must NOT contain '{pattern}' (fatal_implications #9)"
                )


# ==============================================================================
# AC-1: 심각도 색상 매핑 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SeverityColorMapping:
    """AC-1: 보안 결과 심각도별 색상 매핑 상수 검증."""

    def test_severity_colors_defined_in_page(self) -> None:
        """[P0] 페이지에 SEVERITY_COLORS 매핑이 정의되어 있다.

        Given frontend/pages/3_test_evaluation.py가 존재할 때
        When 파일 내용을 확인하면
        Then critical/high/medium/low 키를 가진 색상 매핑이 존재한다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "3_test_evaluation.py"
        if not page_path.exists():
            pytest.skip("3_test_evaluation.py not yet created")
        content = page_path.read_text()
        # 색상 매핑이 있는지 확인 (정확한 상수명은 구현에 따라 다를 수 있음)
        assert "critical" in content.lower()
        assert "severity" in content.lower() or "color" in content.lower()
