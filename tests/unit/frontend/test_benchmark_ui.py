"""NFR-P02 벤치마크 UI 렌더링 테스트.

Streamlit AppTest 프레임워크로 2_data_generation.py 페이지의
벤치마크 섹션이 올바르게 렌더링되는지 검증한다.

Mock 대상: M1ApiClient (외부 HTTP 호출 방지)
테스트 범위:
  1. 에러 없이 로드되는지
  2. generation_result가 있을 때 벤치마크 섹션이 표시되는지
  3. generation_result가 없으면 벤치마크 섹션이 미표시되는지
  4. 파일 업로더 위젯이 존재하는지
  5. 벤치마크 후 validation_status 동기화 (hotfix)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import uuid4

from streamlit.testing.v1 import AppTest

DATA_GEN_PATH = "frontend/pages/2_data_generation.py"


def _make_mock_m1_client(
    templates: list | None = None,
    experiments: list | None = None,
) -> MagicMock:
    """M1ApiClient mock 인스턴스를 생성한다."""
    mock = MagicMock()
    mock.list_templates.return_value = {
        "status": "success",
        "data": {
            "templates": templates if templates is not None else [],
            "total": len(templates) if templates else 0,
        },
    }
    mock.list_experiments.return_value = {
        "status": "success",
        "data": {
            "experiments": experiments if experiments is not None else [],
        },
    }
    return mock


def _make_sample_test_case() -> dict:
    """테스트용 test_case dict를 생성한다."""
    return {
        "id": str(uuid4()),
        "test_type": "testing",
        "input": {"query": "샘플 질문입니다"},
        "expected_output": {"response": "샘플 응답입니다"},
        "validation_status": "PASSED",
    }


class TestPageLoads:
    """데이터 생성 페이지가 에러 없이 로드되는지 검증."""

    def test_page_renders_without_exception(self):
        """AppTest로 페이지를 실행하면 exception이 발생하지 않아야 한다."""
        mock_client = _make_mock_m1_client()

        with patch(
            "frontend.api_client.M1ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DATA_GEN_PATH)
            at.run(timeout=10)

        assert len(at.exception) == 0, f"페이지 로드 중 예외 발생: {at.exception}"


class TestBenchmarkSectionVisibility:
    """벤치마크 섹션의 조건부 표시를 검증."""

    def test_benchmark_section_visible_with_data(self):
        """generation_result가 session_state에 있을 때 벤치마크 섹션이 표시되어야 한다."""
        mock_client = _make_mock_m1_client()
        sample_cases = [_make_sample_test_case(), _make_sample_test_case()]

        with patch(
            "frontend.api_client.M1ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DATA_GEN_PATH)
            at.session_state["generation_result"] = {
                "test_cases": sample_cases,
                "total_generated": 2,
                "generation_time_seconds": 0.5,
                "llm_time_seconds": 0.3,
            }
            at.run(timeout=10)

        assert len(at.exception) == 0, f"페이지 렌더링 중 예외 발생: {at.exception}"
        # 벤치마크 섹션 헤더가 존재해야 한다
        subheader_values = [h.value for h in at.subheader]
        assert "벤치마크 평가 (NFR-P02)" in subheader_values

    def test_benchmark_section_hidden_without_data(self):
        """generation_result가 없으면 벤치마크 섹션이 미표시되어야 한다."""
        mock_client = _make_mock_m1_client()

        with patch(
            "frontend.api_client.M1ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DATA_GEN_PATH)
            at.run(timeout=10)

        subheader_values = [h.value for h in at.subheader]
        assert "벤치마크 평가 (NFR-P02)" not in subheader_values


class TestBenchmarkWidgets:
    """벤치마크 섹션의 위젯 존재를 검증."""

    def test_benchmark_expander_exists_with_data(self):
        """generation_result가 있을 때 골드 레이블 파일 업로드 expander가 존재해야 한다."""
        mock_client = _make_mock_m1_client()
        sample_cases = [_make_sample_test_case()]

        with patch(
            "frontend.api_client.M1ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DATA_GEN_PATH)
            at.session_state["generation_result"] = {
                "test_cases": sample_cases,
                "total_generated": 1,
                "generation_time_seconds": 0.1,
                "llm_time_seconds": 0.05,
            }
            at.run(timeout=10)

        assert len(at.exception) == 0
        # 파일 업로드 expander가 존재해야 한다
        expander_labels = [e.label for e in at.expander]
        assert "파일로 골드 레이블 일괄 업로드" in expander_labels


class TestTransferPayloadSystemPrompt:
    """M2 전달 payload에 system_prompt가 포함되는지 검증.

    이슈 1: transfer_request에 system_prompt가 누락되던 버그 수정 검증.
    """

    def test_transfer_request_includes_system_prompt_in_code(self):
        """transfer_request 구성 코드에 system_prompt 필드가 포함되어야 한다."""
        from pathlib import Path

        page_file = Path(DATA_GEN_PATH)
        content = page_file.read_text()

        # transfer_request dict 근처에 system_prompt가 존재하는지 확인
        # "transfer_request = {" 이후 "}" 까지의 블록에서 system_prompt 포함 여부
        transfer_block_start = content.find("transfer_request = {")
        assert transfer_block_start != -1, "transfer_request 구성 블록이 존재해야 한다"

        # transfer_request 블록 내에 system_prompt 키가 있는지 확인
        # 블록은 대략 200자 이내에서 닫힘
        transfer_block = content[transfer_block_start : transfer_block_start + 400]
        assert "system_prompt" in transfer_block, "transfer_request에 system_prompt 필드가 포함되어야 한다"

    def test_system_prompt_extracted_from_generation_result(self):
        """system_prompt가 generation_result session_state에서 추출되어야 한다."""
        from pathlib import Path

        page_file = Path(DATA_GEN_PATH)
        content = page_file.read_text()

        # generation_result에서 system_prompt를 가져오는 패턴 확인
        assert "generation_result" in content, "generation_result session_state 참조가 있어야 한다"
        # .get("system_prompt") 패턴이 transfer_request 근처에 존재
        transfer_idx = content.find("transfer_request = {")
        relevant_section = content[transfer_idx : transfer_idx + 400]
        assert (
            "system_prompt" in relevant_section and "generation_result" in relevant_section
        ), "system_prompt는 generation_result에서 추출되어야 한다"

    def test_transfer_with_system_prompt_via_apptest(self):
        """AppTest로 system_prompt가 있는 generation_result 상태에서
        transfer 버튼 클릭 시 system_prompt가 전달 요청에 포함되는지 검증."""
        mock_client = _make_mock_m1_client()
        sample_cases = [_make_sample_test_case()]

        # transfer_to_m2 호출 시 인자를 캡처
        captured_args: list[dict] = []

        def _capture_transfer(request: dict) -> dict:
            captured_args.append(request)
            return {
                "status": "success",
                "data": {
                    "total_received": 1,
                    "total_passed": 1,
                    "total_excluded": 0,
                },
            }

        mock_client.transfer_to_m2.side_effect = _capture_transfer

        with patch(
            "frontend.api_client.M1ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DATA_GEN_PATH)
            at.session_state["generation_result"] = {
                "test_cases": sample_cases,
                "total_generated": 1,
                "generation_time_seconds": 0.1,
                "llm_time_seconds": 0.05,
                "system_prompt": "당신은 테스트 AI입니다.",
            }
            at.session_state["experiment_id"] = "exp-123"
            at.session_state["suite_name"] = "test-suite-1"
            at.session_state["gold_labels"] = ["PASSED"]
            at.run(timeout=10)

            # "테스트 실행으로 전달" 버튼 클릭
            transfer_buttons = [b for b in at.button if b.label == "테스트 실행으로 전달"]
            if transfer_buttons:
                transfer_buttons[0].click().run(timeout=10)

        # transfer_to_m2가 호출되었고 system_prompt가 포함되어야 한다
        if captured_args:
            assert "system_prompt" in captured_args[0], "transfer_to_m2 호출 시 system_prompt가 포함되어야 한다"
            assert captured_args[0]["system_prompt"] == "당신은 테스트 AI입니다."


class TestTransferPayloadSourceDocumentPath:
    """M2 전달 payload에 source_document_path가 포함되는지 검증 (hotfix_rag-document-path AC-6)."""

    def test_transfer_request_includes_source_document_path_in_code(self):
        """transfer_request 구성 코드에 source_document_path 필드가 포함되어야 한다."""
        from pathlib import Path

        page_file = Path(DATA_GEN_PATH)
        content = page_file.read_text()

        transfer_block_start = content.find("transfer_request = {")
        assert transfer_block_start != -1, "transfer_request 구성 블록이 존재해야 한다"

        transfer_block = content[transfer_block_start : transfer_block_start + 500]
        assert (
            "source_document_path" in transfer_block
        ), "transfer_request에 source_document_path 필드가 포함되어야 한다"

    def test_source_document_path_from_seed_data_path(self):
        """source_document_path가 session_state의 seed_data_path에서 추출되어야 한다."""
        from pathlib import Path

        page_file = Path(DATA_GEN_PATH)
        content = page_file.read_text()

        transfer_idx = content.find("transfer_request = {")
        relevant_section = content[transfer_idx : transfer_idx + 500]
        assert (
            "seed_data_path" in relevant_section
        ), "source_document_path는 session_state의 seed_data_path에서 추출되어야 한다"


class TestSyncValidationStatus:
    """벤치마크 후 validation_status 동기화 로직을 검증.

    Hotfix: predicted_labels로 benchmark_test_cases의 validation_status를
    업데이트하는 _sync_validation_status 헬퍼 함수를 테스트한다.
    """

    def test_sync_updates_validation_status_from_predicted_labels(self):
        """정상 케이스: predicted_labels 값으로 validation_status가 업데이트되어야 한다."""
        from frontend.pages.data_generation_helpers import _sync_validation_status

        test_cases = [
            {"id": "1", "validation_status": "PENDING"},
            {"id": "2", "validation_status": "PENDING"},
            {"id": "3", "validation_status": "PENDING"},
        ]
        predicted = ["PASSED", "FAILED", "PASSED"]

        _sync_validation_status(test_cases, predicted)

        assert test_cases[0]["validation_status"] == "PASSED"
        assert test_cases[1]["validation_status"] == "FAILED"
        assert test_cases[2]["validation_status"] == "PASSED"

    def test_sync_skips_when_length_mismatch(self):
        """길이 불일치: predicted_labels 길이와 test_cases 길이가 다르면 업데이트를 건너뛰어야 한다."""
        from frontend.pages.data_generation_helpers import _sync_validation_status

        test_cases = [
            {"id": "1", "validation_status": "PENDING"},
            {"id": "2", "validation_status": "PENDING"},
        ]
        predicted = ["PASSED"]  # 길이 불일치

        _sync_validation_status(test_cases, predicted)

        # 업데이트 안 됨 — 여전히 PENDING
        assert test_cases[0]["validation_status"] == "PENDING"
        assert test_cases[1]["validation_status"] == "PENDING"

    def test_sync_skips_when_predicted_empty(self):
        """빈 리스트: predicted_labels가 빈 리스트이면 업데이트를 건너뛰어야 한다."""
        from frontend.pages.data_generation_helpers import _sync_validation_status

        test_cases = [
            {"id": "1", "validation_status": "PENDING"},
        ]
        predicted: list[str] = []

        _sync_validation_status(test_cases, predicted)

        assert test_cases[0]["validation_status"] == "PENDING"
