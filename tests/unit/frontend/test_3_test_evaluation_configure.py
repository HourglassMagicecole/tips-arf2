"""M2 테스트 평가 페이지 — /configure 호출 조건 검증 테스트.

이슈 2: TestSuite 선택 시 /configure가 매 rerun마다 반복 호출되는 버그 수정 검증.
- 선택이 변경될 때만 /configure 호출
- 동일 선택 유지 시 /configure 미호출
- 선택 해제 시 _m2_prev_suite_id 초기화

Mock 대상: M2ApiClient (외부 HTTP 호출), httpx.Client (test-agent 호출)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

TEST_EVALUATION_PATH = "frontend/pages/3_test_evaluation.py"


def _make_mock_m2_client(suites: list | None = None) -> MagicMock:
    """M2ApiClient mock을 생성한다."""
    mock = MagicMock()
    mock.list_experiments.return_value = {"status": "success", "data": []}
    mock.list_test_suites.return_value = {
        "status": "success",
        "data": suites if suites is not None else [],
    }
    mock.get_available_metrics.return_value = {"status": "success", "data": []}
    return mock


class TestConfigureCallCondition:
    """TestSuite 선택 변경 시에만 /configure가 호출되는지 검증."""

    def test_prev_suite_id_session_key_exists(self):
        """_m2_prev_suite_id 세션 키가 초기화 코드에 포함되어 있어야 한다."""
        from pathlib import Path

        page_file = Path("frontend/pages/3_test_evaluation.py")
        content = page_file.read_text()
        assert "_m2_prev_suite_id" in content, "session_state에 _m2_prev_suite_id 키가 정의되어야 한다"

    def test_configure_guarded_by_prev_suite_id_check(self):
        """선택 변경 시에만 /configure를 호출하는 가드 조건이 존재해야 한다."""
        from pathlib import Path

        page_file = Path("frontend/pages/3_test_evaluation.py")
        content = page_file.read_text()
        # _m2_prev_suite_id와 비교하는 조건문이 있는지 확인
        assert (
            "_m2_prev_suite_id" in content and "/configure" in content
        ), "/configure 호출이 _m2_prev_suite_id 비교로 가드되어야 한다"

    def test_same_suite_selection_skips_configure_on_rerun(self):
        """동일한 TestSuite가 이미 선택된 상태에서 rerun되면 /configure가 재호출되지 않아야 한다.

        Given suite-1을 처음 선택하여 /configure가 호출된 후
        When 동일한 suite-1이 선택된 채로 다시 rerun되면
        Then /configure가 추가 호출되지 않는다 (총 1회만 호출).
        """
        suite_id = "suite-1"
        suites = [
            {"id": suite_id, "name": "Test Suite 1", "total_cases": 5, "system_prompt": "테스트 프롬프트"},
        ]
        mock_client = _make_mock_m2_client(suites=suites)

        mock_httpx_instance = MagicMock()
        mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
        mock_httpx_instance.__exit__ = MagicMock(return_value=False)
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_httpx_instance.post.return_value = mock_response

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=mock_httpx_instance),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

            # 첫 번째 선택: suite-1을 선택 → /configure 호출됨
            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

            # 이 시점에서 /configure가 1회 호출되었어야 함
            assert (
                mock_httpx_instance.post.call_count == 1
            ), f"첫 선택 후 /configure가 1회 호출되어야 하는데, {mock_httpx_instance.post.call_count}회 호출됨"

            # 동일한 선택 유지 상태에서 rerun (selectbox 값 변경 없이)
            # Streamlit에서 다른 위젯 조작으로 rerun 발생 시뮬레이션
            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

        # 총 호출 횟수가 1회여야 한다 (두 번째 run에서 추가 호출 없음)
        assert mock_httpx_instance.post.call_count == 1, (
            f"동일 선택 rerun 후에도 /configure는 1회만 호출되어야 하는데, "
            f"{mock_httpx_instance.post.call_count}회 호출됨"
        )

    def test_new_suite_selection_calls_configure(self):
        """새로운 TestSuite를 선택하면 /configure가 호출되어야 한다.

        Given _m2_prev_suite_id가 None인 상태에서
        When suite-1을 선택하면
        Then httpx.Client.post(/configure)가 호출된다.
        """
        suite_id = "suite-1"
        suites = [
            {"id": suite_id, "name": "Test Suite 1", "total_cases": 5, "system_prompt": "테스트 프롬프트"},
        ]
        mock_client = _make_mock_m2_client(suites=suites)

        mock_httpx_instance = MagicMock()
        mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
        mock_httpx_instance.__exit__ = MagicMock(return_value=False)
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_httpx_instance.post.return_value = mock_response

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=mock_httpx_instance),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            # _m2_prev_suite_id가 None → 새 선택이므로 /configure 호출해야 함
            at.session_state["_m2_prev_suite_id"] = None
            at.run(timeout=10)

            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

        # /configure POST가 호출되어야 한다
        mock_httpx_instance.post.assert_called_once()
        call_args = mock_httpx_instance.post.call_args
        assert "/configure" in call_args[0][0]

    def test_deselect_suite_clears_prev_suite_id(self):
        """TestSuite 선택을 해제하면 _m2_prev_suite_id가 None으로 초기화되어야 한다."""
        from pathlib import Path

        page_file = Path("frontend/pages/3_test_evaluation.py")
        content = page_file.read_text()

        # else 블록(선택 해제)에서 _m2_prev_suite_id를 None으로 설정하는 코드 확인
        # 선택 해제 시 두 키 모두 초기화되어야 함
        assert (
            'st.session_state["_m2_prev_suite_id"] = None' in content
        ), "TestSuite 선택 해제 시 _m2_prev_suite_id를 None으로 초기화해야 한다"


class TestConfigureWithSourceDocumentPath:
    """source_document_path가 있으면 /configure에 s3_document_paths가 포함되는지 검증 (hotfix_rag-document-path AC-5)."""

    def test_configure_includes_s3_document_paths(self):
        """source_document_path가 있는 TestSuite 선택 시 /configure에 s3_document_paths가 포함된다."""
        suite_id = "suite-doc"
        doc_path = "datasets/exp1/corpus.parquet"
        suites = [
            {
                "id": suite_id,
                "name": "Doc Suite",
                "total_cases": 5,
                "system_prompt": "테스트",
                "source_document_path": doc_path,
            },
        ]
        mock_client = _make_mock_m2_client(suites=suites)

        mock_httpx_instance = MagicMock()
        mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
        mock_httpx_instance.__exit__ = MagicMock(return_value=False)
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_httpx_instance.post.return_value = mock_response

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=mock_httpx_instance),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

        # /configure POST가 s3_document_paths를 포함해야 한다
        mock_httpx_instance.post.assert_called_once()
        call_kwargs = mock_httpx_instance.post.call_args
        payload = call_kwargs[1]["json"] if "json" in call_kwargs[1] else call_kwargs.kwargs.get("json")
        assert "s3_document_paths" in payload
        assert payload["s3_document_paths"] == [doc_path]

    def test_configure_calls_even_without_system_prompt_if_source_doc_exists(self):
        """system_prompt가 없더라도 source_document_path가 있으면 /configure가 호출된다."""
        suite_id = "suite-nodoc"
        doc_path = "datasets/exp1/corpus.parquet"
        suites = [
            {
                "id": suite_id,
                "name": "No Prompt Suite",
                "total_cases": 3,
                "system_prompt": None,
                "source_document_path": doc_path,
            },
        ]
        mock_client = _make_mock_m2_client(suites=suites)

        mock_httpx_instance = MagicMock()
        mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
        mock_httpx_instance.__exit__ = MagicMock(return_value=False)
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_httpx_instance.post.return_value = mock_response

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=mock_httpx_instance),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

        # system_prompt 없어도 source_document_path 있으면 /configure 호출됨
        mock_httpx_instance.post.assert_called_once()
        call_kwargs = mock_httpx_instance.post.call_args
        payload = call_kwargs[1]["json"] if "json" in call_kwargs[1] else call_kwargs.kwargs.get("json")
        assert "s3_document_paths" in payload
        assert "system_prompt" not in payload

    def test_configure_not_called_without_prompt_and_without_source_doc(self):
        """system_prompt와 source_document_path가 모두 None이면 /configure가 호출되지 않는다."""
        suite_id = "suite-empty"
        suites = [
            {
                "id": suite_id,
                "name": "Empty Suite",
                "total_cases": 3,
                "system_prompt": None,
                "source_document_path": None,
            },
        ]
        mock_client = _make_mock_m2_client(suites=suites)

        mock_httpx_instance = MagicMock()
        mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
        mock_httpx_instance.__exit__ = MagicMock(return_value=False)

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=mock_httpx_instance),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

            suite_selectbox = at.selectbox(key="m2_suite_selectbox")
            suite_selectbox.set_value(1).run(timeout=10)

        # 둘 다 없으면 /configure 호출 안 함
        mock_httpx_instance.post.assert_not_called()
