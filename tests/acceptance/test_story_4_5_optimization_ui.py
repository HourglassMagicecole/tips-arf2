"""Story 4.5 인수 테스트 -- AC-1: 설정 폼, 시작 버튼, 진행 상태 UI 구조.

Tests verify:
  - frontend/pages/4_optimization.py 파일 존재
  - session_state 키 m3_ 접두사 사용 (AI-P1)
  - session_state 키 다른 페이지와 충돌 없음
  - 필수 session_state 키 정의 (m3_selected_experiment_id, m3_task_id 등)
  - 금지 import 없음 (fatal_implications #9)
  - M3ApiClient import 사용 (DB/S3 직접 접근 금지)
  - 파이프라인 노드/모듈 설정 폼 관련 코드 존재
  - 평가 지표 선택 체크박스 관련 코드 존재
  - "최적화 시작" 버튼 관련 코드 존재
  - 진행 상태 표시 관련 코드 존재

Mock: 없음 (구조/상수 검증 위주).
Internal: 파일 내용 분석.
"""

from __future__ import annotations

import glob as glob_mod
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: Streamlit 페이지 파일 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PageFileExists:
    """AC-1: M3 Streamlit 페이지 파일 존재 검증."""

    def test_optimization_page_exists(self) -> None:
        """[P0] frontend/pages/4_optimization.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py").exists()

    def test_page_has_session_state_defaults(self) -> None:
        """[P0] 페이지 파일에 _SESSION_DEFAULTS 딕셔너리 또는 session_state 초기화가 정의되어 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "_SESSION_DEFAULTS" in content or "session_state" in content

    def test_page_no_forbidden_imports(self) -> None:
        """[P0] 4_optimization.py에서 금지 import가 없다 (fatal_implications #9)."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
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
                f"4_optimization.py must NOT contain '{pattern}' (fatal_implications #9)"
            )


# ==============================================================================
# AC-1: session_state 키 검증 (AI-P1)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1SessionState:
    """AC-1: session_state 키 규약 검증 (AI-P1)."""

    def test_session_state_keys_have_m3_prefix(self) -> None:
        """[P0] 페이지의 session_state 키가 m3_ 접두사를 사용한다.

        Given frontend/pages/4_optimization.py가 존재할 때
        When session_state 관련 코드를 확인하면
        Then m3_ 접두사 키가 사용된다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "m3_" in content, "session_state keys must use 'm3_' prefix"

    def test_no_key_collision_with_m1_page(self) -> None:
        """[P0] M3 페이지 session_state 키가 M1 페이지와 충돌하지 않는다.

        Given M1 페이지(2_data_generation.py)와 M3 페이지가 존재할 때
        When M3 페이지에서 m1_ 접두사 키에 쓰기를 하지 않는다.
        """
        m1_page = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        m3_page = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not m3_page.exists():
            pytest.skip("4_optimization.py not yet created")
        if not m1_page.exists():
            pytest.skip("2_data_generation.py not found")

        m3_content = m3_page.read_text()
        m3_state_writes = re.findall(r'st\.session_state\["(m1_[^"]+)"\]\s*=', m3_content)
        m3_state_writes += re.findall(r"st\.session_state\['(m1_[^']+)'\]\s*=", m3_content)
        assert len(m3_state_writes) == 0, (
            f"M3 페이지가 M1 session_state 키에 쓰기를 합니다: {m3_state_writes}"
        )

    def test_no_key_collision_with_m2_page(self) -> None:
        """[P0] M3 페이지 session_state 키가 M2 페이지와 충돌하지 않는다."""
        m3_page = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not m3_page.exists():
            pytest.skip("4_optimization.py not yet created")

        m3_content = m3_page.read_text()
        m3_state_writes = re.findall(r'st\.session_state\["(m2_[^"]+)"\]\s*=', m3_content)
        m3_state_writes += re.findall(r"st\.session_state\['(m2_[^']+)'\]\s*=", m3_content)
        assert len(m3_state_writes) == 0, (
            f"M3 페이지가 M2 session_state 키에 쓰기를 합니다: {m3_state_writes}"
        )

    def test_session_state_required_keys_defined(self) -> None:
        """[P0] 필수 session_state 키가 정의된다.

        필수 키: m3_selected_experiment_id, m3_task_id,
                 m3_optimization_run_id, m3_report_data.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()

        required_keys = [
            "m3_selected_experiment_id",
            "m3_task_id",
            "m3_optimization_run_id",
            "m3_report_data",
        ]
        for key in required_keys:
            assert key in content, f"session_state key '{key}' must be defined in page"


# ==============================================================================
# AC-1: M3ApiClient 사용 검증 (DB/S3 직접 접근 금지)
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ApiClientUsage:
    """AC-1: M3 페이지가 M3ApiClient를 통해 통신하는지 검증."""

    def test_page_imports_m3_api_client(self) -> None:
        """[P0] 4_optimization.py에서 M3ApiClient를 import한다.

        Given frontend/pages/4_optimization.py가 존재할 때
        When import 구문을 확인하면
        Then M3ApiClient가 import되어 있다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "M3ApiClient" in content, "4_optimization.py must import M3ApiClient"


# ==============================================================================
# AC-1: 파이프라인 설정 폼 관련 코드 존재 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PipelineConfigForm:
    """AC-1: 파이프라인 노드별 모듈/파라미터 설정 폼 검증."""

    def test_page_has_pipeline_registry_call(self) -> None:
        """[P0] 페이지에서 파이프라인 레지스트리 API를 호출하는 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "get_pipeline_registry" in content, (
            "페이지에 get_pipeline_registry 호출이 없습니다"
        )

    def test_page_has_node_selection_form(self) -> None:
        """[P0] 페이지에 노드별 모듈 선택 폼 관련 코드가 있다.

        Given 4_optimization.py가 존재할 때
        When 파일 내용을 확인하면
        Then expander 또는 selectbox 관련 코드가 존재한다.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_form_elements = "expander" in content or "selectbox" in content
        assert has_form_elements, "페이지에 노드 선택 폼 요소(expander/selectbox)가 없습니다"

    def test_page_has_metrics_checkbox(self) -> None:
        """[P0] 페이지에 평가 지표 선택 체크박스 관련 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_checkbox = "checkbox" in content or "m3_selected_metrics" in content
        assert has_checkbox, "페이지에 메트릭 선택 체크박스 관련 코드가 없습니다"


# ==============================================================================
# AC-1: "최적화 시작" 버튼 및 진행 상태 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC1OptimizationStartAndProgress:
    """AC-1: 최적화 시작 버튼 및 진행 상태 UI 검증."""

    def test_page_has_start_button(self) -> None:
        """[P0] 페이지에 "최적화 시작" 버튼 관련 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_button = "button" in content and ("최적화" in content or "start" in content.lower())
        assert has_button, "페이지에 '최적화 시작' 버튼 코드가 없습니다"

    def test_page_has_start_optimization_call(self) -> None:
        """[P0] 페이지에서 start_optimization API를 호출하는 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        assert "start_optimization" in content, "페이지에 start_optimization 호출이 없습니다"

    def test_page_has_progress_display(self) -> None:
        """[P0] 페이지에 진행 상태 표시 관련 코드가 있다.

        st.progress() 바 또는 st.spinner() 또는 get_optimization_status 호출.
        """
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_progress = any(
            kw in content
            for kw in ["st.progress", "st.spinner", "get_optimization_status", "m3_optimization_status"]
        )
        assert has_progress, "페이지에 진행 상태 표시 코드가 없습니다"

    def test_page_has_error_handling(self) -> None:
        """[P0] 페이지에 ApiClientError 에러 처리 코드가 있다."""
        page_path = PROJECT_ROOT / "frontend" / "pages" / "4_optimization.py"
        if not page_path.exists():
            pytest.skip("4_optimization.py not yet created")
        content = page_path.read_text()
        has_error_handling = "ApiClientError" in content or "st.error" in content
        assert has_error_handling, "페이지에 에러 처리 코드가 없습니다"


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
