"""Agent 상태 확인 UI -- Streamlit AppTest.

hotfix_agent-status-ui + hotfix_m2-simplify 검증.
- Agent 상태 확인 버튼 존재 확인 (URL 입력 없이 항상 표시)
- 정상 응답 시 상태 패널 표시 확인
- 연결 실패 시 경고 메시지 표시 확인
- test-agent URL 자동 표시 확인

Mock 대상: M2ApiClient, _fetch_agent_status (httpx 호출 캡슐화)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
from streamlit.testing.v1 import AppTest

TEST_EVALUATION_PATH = "frontend/pages/3_test_evaluation.py"


def _make_mock_m2_client() -> MagicMock:
    """M2ApiClient mock을 생성한다. API 호출 시 빈 응답 반환."""
    mock = MagicMock()
    mock.list_experiments.return_value = {"status": "success", "data": []}
    mock.list_test_suites.return_value = {"status": "success", "data": []}
    mock.get_available_metrics.return_value = {"status": "success", "data": []}
    return mock


def _run_app() -> AppTest:
    """M2ApiClient를 mock하여 AppTest 인스턴스를 실행한다."""
    mock_client = _make_mock_m2_client()
    with patch(
        "frontend.api_client.M2ApiClient",
        return_value=mock_client,
    ):
        at = AppTest.from_file(TEST_EVALUATION_PATH)
        at.run(timeout=10)
    return at


class TestAgentStatusButtonExists:
    """Agent 상태 확인 버튼이 렌더링되는지 검증."""

    def test_agent_status_button_exists_without_url_input(self):
        """URL 입력 없이도 'Agent 상태 확인' 버튼이 존재해야 한다.

        hotfix_m2-simplify: Agent URL 수동 입력 제거, 버튼은 항상 표시.
        """
        mock_client = _make_mock_m2_client()
        with patch(
            "frontend.api_client.M2ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        button_labels = [b.label for b in at.button]
        assert "Agent 상태 확인" in button_labels


class TestAutoAgentUrl:
    """test-agent URL 자동 표시 검증."""

    def test_test_agent_url_info_displayed(self):
        """test-agent URL이 st.info로 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        with patch(
            "frontend.api_client.M2ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        info_values = [i.value for i in at.info]
        assert any("test-agent" in v for v in info_values)

    def test_no_agent_url_text_input(self):
        """Agent URL 텍스트 입력 필드가 존재하지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        with patch(
            "frontend.api_client.M2ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        # m2_agent_url, m2_agent_api_key 키를 가진 text_input이 없어야 함
        text_input_keys = [ti.key for ti in at.text_input]
        assert "m2_agent_url" not in text_input_keys
        assert "m2_agent_api_key" not in text_input_keys

    def test_no_connection_test_button(self):
        """연결 테스트 버튼이 존재하지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        with patch(
            "frontend.api_client.M2ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        button_labels = [b.label for b in at.button]
        assert "연결 테스트" not in button_labels


class TestAgentStatusFetchSuccess:
    """정상 응답 시 상태 패널이 표시되는지 검증."""

    def test_agent_status_fetch_success(self):
        """_fetch_agent_status가 정상 dict를 반환하면 상태 패널이 렌더링되어야 한다."""
        sample_status = {
            "configured": True,
            "system_prompt": "당신은 안전교육 전문 AI입니다.",
            "model": "gpt-4o-mini",
            "embedding_model": "text-embedding-3-small",
            "document_count": 5,
            "chunk_count": 42,
            "top_k": 3,
        }
        mock_client = _make_mock_m2_client()

        with patch(
            "frontend.api_client.M2ApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_agent_status"] = sample_status
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외 발생: {at.exception}"

        # 상태 패널의 서브헤더 확인
        subheader_values = [h.value for h in at.subheader]
        assert "Agent 상태" in subheader_values

        # 설정됨 표시 확인 (st.success)
        success_values = [s.value for s in at.success]
        assert any("설정됨" in v for v in success_values)


class TestAgentStatusFetchFailure:
    """연결 실패 시 경고 메시지가 표시되는지 검증."""

    def test_agent_status_fetch_failure(self):
        """_fetch_agent_status가 None을 반환하면 경고 메시지가 표시되어야 한다.

        httpx.Client를 mock하여 RequestError를 발생시킨다.
        """
        mock_client = _make_mock_m2_client()

        with (
            patch(
                "frontend.api_client.M2ApiClient",
                return_value=mock_client,
            ),
            patch(
                "httpx.Client",
            ) as mock_httpx_cls,
        ):
            mock_httpx_instance = MagicMock()
            mock_httpx_instance.__enter__ = MagicMock(return_value=mock_httpx_instance)
            mock_httpx_instance.__exit__ = MagicMock(return_value=False)
            mock_httpx_instance.get.side_effect = httpx.RequestError("Connection refused")
            mock_httpx_cls.return_value = mock_httpx_instance

            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

            # "Agent 상태 확인" 버튼 클릭
            btn = at.button(key="m2_check_agent_status_btn")
            btn.click().run(timeout=10)

        warning_values = [w.value for w in at.warning]
        assert any("Agent에 연결할 수 없습니다" in v for v in warning_values)
