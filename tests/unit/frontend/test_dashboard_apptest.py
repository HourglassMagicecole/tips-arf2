"""TD-4: Streamlit AppTest PoC — 대시보드 페이지 렌더링 테스트.

Streamlit AppTest 프레임워크(streamlit.testing.v1)로 대시보드 페이지가
실제 렌더링될 때 위젯과 데이터가 올바르게 표시되는지 검증한다.

Mock 대상: PipelineApiClient (외부 HTTP 호출 방지)
테스트 범위:
  1. 에러 없이 로드되는지
  2. 주요 위젯(제목, 헤더, 버튼, 텍스트 입력)이 존재하는지
  3. API 응답 mock 시 파이프라인 실행 목록이 표시되는지
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD_PATH = "frontend/pages/1_dashboard.py"


def _make_mock_client(
    runs_data: list | None = None,
    status_data: dict | None = None,
) -> MagicMock:
    """PipelineApiClient mock 인스턴스를 생성한다.

    Args:
        runs_data: list_pipeline_runs 반환값의 data 필드.
        status_data: get_pipeline_status 반환값의 data 필드.
    """
    mock = MagicMock()
    mock.list_pipeline_runs.return_value = {
        "status": "success",
        "data": runs_data if runs_data is not None else [],
    }
    if status_data is not None:
        mock.get_pipeline_status.return_value = {
            "status": "success",
            "data": status_data,
        }
    return mock


class TestDashboardLoads:
    """대시보드 페이지가 에러 없이 로드되는지 검증."""

    def test_dashboard_renders_without_exception(self):
        """AppTest로 대시보드를 실행하면 exception이 발생하지 않아야 한다."""
        mock_client = _make_mock_client()

        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)

        assert len(at.exception) == 0, (
            f"대시보드 로드 중 예외 발생: {at.exception}"
        )

    def test_dashboard_calls_list_pipeline_runs(self):
        """페이지 로드 시 list_pipeline_runs가 호출되어야 한다."""
        mock_client = _make_mock_client()

        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)

        mock_client.list_pipeline_runs.assert_called_once_with(limit=10)


class TestDashboardWidgets:
    """주요 위젯(제목, 헤더, 버튼, 텍스트 입력)이 존재하는지 검증."""

    @pytest.fixture()
    def app(self):
        """대시보드 AppTest 인스턴스를 반환한다."""
        mock_client = _make_mock_client()
        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)
        return at

    def test_title_exists(self, app: AppTest):
        """페이지 제목이 '파이프라인 대시보드'로 렌더링되어야 한다."""
        assert len(app.title) >= 1
        title_values = [t.value for t in app.title]
        assert "파이프라인 대시보드" in title_values

    def test_headers_exist(self, app: AppTest):
        """3개 섹션 헤더가 렌더링되어야 한다."""
        header_values = [h.value for h in app.header]
        assert "파이프라인 실행" in header_values
        assert "실행 상태" in header_values
        assert "최근 실행 목록" in header_values

    def test_trigger_button_exists(self, app: AppTest):
        """'파이프라인 실행' 버튼이 존재해야 한다."""
        button_labels = [b.label for b in app.button]
        assert "파이프라인 실행" in button_labels

    def test_experiment_id_input_exists(self, app: AppTest):
        """실험 ID 텍스트 입력이 존재해야 한다."""
        assert len(app.text_input) >= 1

    def test_info_messages_when_no_data(self, app: AppTest):
        """데이터가 없을 때 안내 메시지가 표시되어야 한다."""
        info_values = [i.value for i in app.info]
        # run_id가 없으므로 상태 안내 메시지 표시
        assert any("파이프라인을 실행하면" in v for v in info_values)
        # 실행 목록이 비어 있으므로 안내 메시지 표시
        assert any("실행 기록이 없습니다" in v for v in info_values)


class TestDashboardWithData:
    """API 응답 mock 시 파이프라인 실행 데이터가 표시되는지 검증."""

    @pytest.fixture()
    def sample_runs(self) -> list[dict]:
        """샘플 파이프라인 실행 목록."""
        return [
            {
                "pipeline_run_id": "aaaa-bbbb-cccc-dddd-eeeeeeee",
                "experiment_id": "exp-001",
                "status": "completed",
                "current_stage": "completed",
                "m1_progress": 100,
                "m2_progress": 100,
                "m3_progress": 100,
                "error_message": None,
            },
            {
                "pipeline_run_id": "1111-2222-3333-4444-55555555",
                "experiment_id": "exp-002",
                "status": "failed",
                "current_stage": "m2",
                "m1_progress": 100,
                "m2_progress": 30,
                "m3_progress": 0,
                "error_message": "M2 evaluation failed",
            },
        ]

    def test_pipeline_runs_displayed_as_expanders(self, sample_runs):
        """실행 기록이 있을 때 expander로 목록이 표시되어야 한다."""
        mock_client = _make_mock_client(runs_data=sample_runs)

        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)

        assert len(at.exception) == 0
        # 2개의 실행 기록이므로 2개의 expander
        assert len(at.expander) == 2

    def test_expander_labels_contain_status(self, sample_runs):
        """Expander 라벨에 상태(completed/failed)가 포함되어야 한다."""
        mock_client = _make_mock_client(runs_data=sample_runs)

        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)

        labels = [e.label for e in at.expander]
        assert any("completed" in label for label in labels)
        assert any("failed" in label for label in labels)

    def test_no_empty_message_when_runs_exist(self, sample_runs):
        """실행 기록이 있을 때 '기록이 없습니다' 메시지가 표시되면 안 된다."""
        mock_client = _make_mock_client(runs_data=sample_runs)

        with patch(
            "frontend.api_client.PipelineApiClient",
            return_value=mock_client,
        ):
            at = AppTest.from_file(DASHBOARD_PATH)
            at.run(timeout=10)

        info_values = [i.value for i in at.info]
        # '실행 기록이 없습니다' 메시지가 없어야 한다
        assert not any("실행 기록이 없습니다" in v for v in info_values)
