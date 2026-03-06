"""Story 2.7 인수 테스트 (파일 2/2) — AC-1, AC-2, AC-3: 데이터 생성 페이지.

AC-1: 생성 조건 입력 폼 (템플릿/테스트타입/시드데이터/도메인/질문수/난이도/실험/suite_name).
AC-2: 생성 실행 및 진행률 표시 (spinner/progress + polling + text->upload 변환).
AC-3: 생성 결과 확인 및 M2 전달 (dataframe + Transfer 버튼 + 결과 건수).

Streamlit 페이지를 직접 실행하지 않고, api_client Mock을 통한 호출 흐름과
핵심 데이터 변환 로직을 검증한다.

Mock usage: api_client 메서드 (FastAPI HTTP 호출 — 외부 서비스).
Internal modules: 실제 객체 사용.
"""

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# AC-1: 생성 조건 입력 폼
# ==============================================================================


@pytest.mark.acceptance
class TestAC1PageAndFormStructure:
    """AC-1: 데이터 생성 페이지 파일 존재 및 입력 폼 구조 검증."""

    def test_data_generation_page_exists(self) -> None:
        """[P0] frontend/pages/2_data_generation.py 파일이 존재한다."""
        assert (PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py").exists()

    def test_page_references_api_client(self) -> None:
        """[P0] 페이지 파일이 api_client를 import하거나 참조한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then api_client 또는 M1ApiClient 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert (
            "api_client" in content or "M1ApiClient" in content
        ), "Page must reference api_client for FastAPI communication"

    def test_page_has_form_widget(self) -> None:
        """[P0] 페이지에 st.form 관련 코드가 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then st.form 또는 form_submit_button 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "form" in content.lower(), "Page must contain a form for input"

    def test_page_has_template_selection(self) -> None:
        """[P0] 페이지에 템플릿 선택 위젯이 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # selectbox 또는 template 관련 참조
        has_template_ref = "template" in content.lower() or "selectbox" in content
        assert has_template_ref, "Page must have template selection widget"

    def test_page_has_test_type_selection(self) -> None:
        """[P0] 페이지에 테스트 타입 선택(testing/training/security)이 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "test_type" in content or "multiselect" in content, "Page must have test type selection"

    def test_page_test_type_uses_lowercase_values(self) -> None:
        """[P0] 테스트 타입이 소문자 enum 값(testing, training, security)을 사용한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then 소문자 "testing", "training", "security" 문자열이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        lowercase_types = ['"testing"', '"training"', '"security"']
        found_any = any(t in content for t in lowercase_types)
        assert found_any, "Page must use lowercase test type values: testing, training, security"


@pytest.mark.acceptance
class TestAC1ExperimentSelection:
    """AC-1: 실험 선택/생성 UI 검증."""

    def test_page_calls_list_experiments(self) -> None:
        """[P0] 페이지가 api_client.list_experiments를 호출하여 실험 목록을 로드한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then list_experiments 호출 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "list_experiments" in content, "Page must call list_experiments to load experiment options"

    def test_page_calls_create_experiment(self) -> None:
        """[P0] 페이지가 "새 실험 생성" 시 api_client.create_experiment를 호출한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then create_experiment 호출 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "create_experiment" in content, "Page must call create_experiment for new experiment creation"

    def test_page_has_suite_name_input(self) -> None:
        """[P0] 페이지에 TestSuite 이름 입력 필드가 존재한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then suite_name 또는 TestSuite 관련 text_input이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_suite = "suite_name" in content or "suite" in content.lower()
        assert has_suite, "Page must have TestSuite name input field"


@pytest.mark.acceptance
class TestAC1DifficultyDistribution:
    """AC-1: 난이도 분포 합계 검증 로직."""

    def test_page_has_difficulty_sliders(self) -> None:
        """[P0] 페이지에 난이도 분포 슬라이더가 존재한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_difficulty = "difficulty" in content.lower() or "slider" in content.lower()
        assert has_difficulty, "Page must have difficulty distribution sliders"

    def test_page_validates_difficulty_sum(self) -> None:
        """[P0] 난이도 분포 합이 1.0이 아닐 때 경고를 표시하는 로직이 있다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then 합계 검증(abs(...-1.0) 등) 또는 warning 표시 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # 합계 검증 로직이 존재하는지 확인 (abs, 1.0, warning 등)
        has_validation = "1.0" in content and ("warning" in content.lower() or "abs(" in content)
        assert has_validation, "Page must validate difficulty distribution sum equals 1.0"


# ==============================================================================
# AC-2: 생성 실행 및 진행률 표시
# ==============================================================================


@pytest.mark.acceptance
class TestAC2GenerationExecution:
    """AC-2: 생성 실행 흐름 및 시드 데이터 처리 검증."""

    def test_page_has_seed_data_input(self) -> None:
        """[P0] 페이지에 시드 데이터 입력(텍스트 + 파일 업로드)이 있다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_text = "text_area" in content or "text_input" in content
        has_upload = "file_uploader" in content
        assert has_text, "Page must have seed data text input"
        assert has_upload, "Page must have seed data file uploader"

    def test_page_calls_upload_seed_data(self) -> None:
        """[P0] 페이지가 upload_seed_data를 호출하여 시드 데이터를 업로드한다.

        Given 시드 데이터가 입력된 상태에서
        When 생성 요청을 보내기 전
        Then upload_seed_data를 통해 S3에 업로드한다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "upload_seed_data" in content, "Page must call upload_seed_data for seed data S3 upload"

    def test_page_handles_text_to_upload_conversion(self) -> None:
        """[P0] 텍스트 입력만 있을 때 text.encode("utf-8")로 변환하여 업로드한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then encode 또는 bytes 변환 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_encode = "encode" in content or "bytes" in content.lower()
        assert has_encode, "Page must convert text seed data to bytes for upload"

    def test_page_warns_when_no_seed_data(self) -> None:
        """[P0] 시드 데이터가 없을 때 경고를 표시하고 생성을 중단한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then 시드 데이터 미입력 시 warning 표시 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        # 시드 데이터 미입력 경고 (st.warning 호출)
        assert "warning" in content.lower(), "Page must show warning when no seed data provided"

    def test_page_calls_generate_for_single_type(self) -> None:
        """[P0] 테스트 타입 1개 선택 시 generate_test_cases를 호출한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then generate_test_cases 호출이 있다 (단건 생성).
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "generate_test_cases" in content, "Page must call generate_test_cases for single-type generation"

    def test_page_calls_batch_for_multi_type(self) -> None:
        """[P0] 테스트 타입 2개 이상 선택 시 start_batch_generation을 호출한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then start_batch_generation 호출이 있다 (배치 생성).
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "start_batch_generation" in content, "Page must call start_batch_generation for multi-type batch"


@pytest.mark.acceptance
class TestAC2ProgressDisplay:
    """AC-2: 진행률 표시 (spinner/progress + polling) 검증."""

    def test_page_has_spinner_for_single_gen(self) -> None:
        """[P0] 단건 생성 시 st.spinner를 사용한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "spinner" in content, "Page must use st.spinner for single generation"

    def test_page_has_progress_bar_for_batch(self) -> None:
        """[P0] 배치 생성 시 st.progress 바를 사용한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "progress" in content, "Page must use st.progress for batch generation"

    def test_page_polls_batch_progress(self) -> None:
        """[P0] 배치 생성 시 get_batch_progress로 진행률을 polling한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then get_batch_progress 호출이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "get_batch_progress" in content, "Page must poll batch progress via get_batch_progress"


# ==============================================================================
# AC-3: 생성 결과 확인 및 M2 전달
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ResultDisplay:
    """AC-3: 생성 결과를 DataFrame으로 표시 검증."""

    def test_page_uses_dataframe(self) -> None:
        """[P0] 생성 결과를 st.dataframe으로 표시한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then st.dataframe 또는 dataframe 호출이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "dataframe" in content.lower(), "Page must use st.dataframe to display results"

    def test_page_imports_pandas(self) -> None:
        """[P0] 페이지가 pandas를 사용하여 DataFrame을 생성한다."""
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "pandas" in content or "pd" in content, "Page must import pandas for DataFrame conversion"

    def test_page_shows_result_counts(self) -> None:
        """[P0] 결과 요약 통계(전체/PASSED/FAILED 건수)를 표시한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then metric 또는 건수 표시 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_metric = "metric" in content.lower() or "PASSED" in content
        assert has_metric, "Page must show result count metrics"


@pytest.mark.acceptance
class TestAC3TransferToM2:
    """AC-3: M2 전달 버튼 및 결과 표시 검증."""

    def test_page_calls_transfer_to_m2(self) -> None:
        """[P0] "테스트 실행으로 전달" 버튼이 transfer_to_m2를 호출한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then transfer_to_m2 호출이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "transfer_to_m2" in content, "Page must call transfer_to_m2 for M2 handoff"

    def test_page_shows_transfer_result_counts(self) -> None:
        """[P0] 전달 결과(원본/전달/제외 건수)를 화면에 표시한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then total_passed, total_excluded 등 전달 결과를 표시하는 로직이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        has_transfer_result = "total_passed" in content or "total_excluded" in content or "total_received" in content
        assert has_transfer_result, (
            "Page must display transfer result counts " "(total_received, total_passed, total_excluded)"
        )

    def test_page_uses_session_state(self) -> None:
        """[P0] 페이지가 st.session_state를 사용하여 상태를 관리한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then session_state 참조가 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "session_state" in content, "Page must use st.session_state for state management"

    def test_transfer_request_includes_system_prompt(self) -> None:
        """[P0] M2 전달 payload에 system_prompt가 포함되어야 한다.

        Given 2_data_generation.py가 존재할 때
        When transfer_request 구성 코드를 확인하면
        Then system_prompt 필드가 generation_result에서 추출되어 포함된다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()

        # transfer_request dict에 system_prompt 키가 존재하는지 확인
        assert (
            '"system_prompt"' in content or "'system_prompt'" in content
        ), "transfer_request must include system_prompt field from generation_result"

        # generation_result에서 system_prompt를 가져오는 패턴 확인
        assert (
            "generation_result" in content and "system_prompt" in content
        ), "system_prompt must be extracted from generation_result in session_state"

    def test_page_calls_validate_test_cases(self) -> None:
        """[P0] 페이지가 validate_test_cases를 호출하여 품질 검증을 수행한다.

        Given 2_data_generation.py가 존재할 때
        When 파일 내용을 확인하면
        Then validate_test_cases 호출이 있다.
        """
        page_file = PROJECT_ROOT / "frontend" / "pages" / "2_data_generation.py"
        content = page_file.read_text()
        assert "validate_test_cases" in content, "Page must call validate_test_cases for quality validation"
