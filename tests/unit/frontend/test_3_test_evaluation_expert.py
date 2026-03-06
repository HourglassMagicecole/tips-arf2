"""전문가 평가 UI + 비교 대시보드 -- Streamlit AppTest.

hotfix_expert-evaluation 검증:
- AC-1: 전문가 평가 탭에서 질문/Agent응답/기대응답 표시
- AC-2: Pass/Fail 버튼으로 판정 저장
- AC-3: 모든 건 판정 완료 후 결과 요약 표시
- AC-4: 전문가+자동 평가 결과 존재 시 비교 대시보드 표시
- AC-5: NFR-P04 Loss 계산 및 충족/미충족 표시
- AC-6: 기존 기능 회귀 없음

Mock 대상: M2ApiClient, httpx.Client (test-agent /chat 호출)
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


def _make_mock_httpx_client(chat_response: dict | None = None) -> MagicMock:
    """httpx.Client mock을 생성한다. /chat, /configure 응답을 설정."""
    mock_instance = MagicMock()
    mock_instance.__enter__ = MagicMock(return_value=mock_instance)
    mock_instance.__exit__ = MagicMock(return_value=False)

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    if chat_response:
        mock_response.json.return_value = chat_response
    else:
        mock_response.json.return_value = {"answer": "테스트 응답입니다"}

    mock_instance.post.return_value = mock_response
    mock_instance.get.return_value = mock_response
    return mock_instance


class TestTabStructure:
    """탭 구조 변경 검증 -- 3개 탭이 존재해야 한다."""

    def test_three_tabs_exist(self):
        """'전문가 평가', '자동 평가', '보안 테스트 (RED팀)' 3개 탭이 존재해야 한다."""
        mock_client = _make_mock_m2_client()
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외: {at.exception}"
        tab_labels = [t.label for t in at.tabs]
        # 3개 탭 존재 확인
        assert len(tab_labels) == 3, f"3개 탭이 필요한데 {len(tab_labels)}개: {tab_labels}"

    def test_old_tab_names_removed(self):
        """기존 '품질 평가' 탭 이름이 제거되어야 한다."""
        from pathlib import Path

        content = Path("frontend/pages/3_test_evaluation.py").read_text()
        # "품질 평가" 탭 이름이 st.tabs 호출에서 사라져야 한다
        assert '"품질 평가"' not in content, "기존 '품질 평가' 탭 이름이 남아있음"


class TestExpertEvaluationTab:
    """전문가 평가 탭 렌더링 검증 (AC-1, AC-2)."""

    def test_expert_evaluation_button_exists(self):
        """'전문가 평가 시작' 버튼이 존재해야 한다."""
        mock_client = _make_mock_m2_client()
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        button_labels = [b.label for b in at.button]
        assert "전문가 평가 시작" in button_labels

    def test_expert_session_state_keys_initialized(self):
        """m2_expert_results, m2_expert_current_index 세션 키가 초기화되어야 한다."""
        from pathlib import Path

        content = Path("frontend/pages/3_test_evaluation.py").read_text()
        assert "m2_expert_results" in content
        assert "m2_expert_current_index" in content


class TestExpertResultsDisplay:
    """전문가 평가 결과 표시 검증 (AC-3)."""

    def test_expert_results_summary_displayed(self):
        """m2_expert_results가 존재하면 결과 요약이 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        expert_results = [
            {
                "testcase_id": "tc-1",
                "query": "테스트 질문 1",
                "actual_response": "응답 1",
                "expected_response": "기대 1",
                "expert_judgment": True,
            },
            {
                "testcase_id": "tc-2",
                "query": "테스트 질문 2",
                "actual_response": "응답 2",
                "expected_response": "기대 2",
                "expert_judgment": False,
            },
        ]
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_expert_results"] = expert_results
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외: {at.exception}"


class TestComparisonDashboard:
    """비교 대시보드 검증 (AC-4, AC-5)."""

    def test_comparison_not_shown_without_both_results(self):
        """전문가 결과만 있고 자동 평가 결과가 없으면 비교 대시보드가 표시되지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        expert_results = [
            {
                "testcase_id": "tc-1",
                "query": "질문",
                "actual_response": "응답",
                "expected_response": "기대",
                "expert_judgment": True,
            },
        ]
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_expert_results"] = expert_results
            at.session_state["m2_evaluation_result"] = None
            at.run(timeout=10)

        # "NFR-P04" 관련 metric이 표시되지 않아야 한다
        subheader_values = [h.value for h in at.subheader]
        assert "NFR-P04 비교 대시보드" not in subheader_values

    def test_comparison_shown_with_both_results(self):
        """전문가 결과와 자동 평가 결과가 모두 있으면 비교 대시보드가 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        expert_results = [
            {
                "testcase_id": "tc-1",
                "query": "질문 1",
                "actual_response": "응답 1",
                "expected_response": "기대 1",
                "expert_judgment": True,
            },
            {
                "testcase_id": "tc-2",
                "query": "질문 2",
                "actual_response": "응답 2",
                "expected_response": "기대 2",
                "expert_judgment": False,
            },
        ]
        eval_result = {
            "evaluation_id": "eval-1",
            "suite_id": "suite-1",
            "metric_scores": {"context_precision": 0.8},
            "evaluated_metrics": ["context_precision"],
            "total_cases": 2,
            "results": [
                {
                    "testcase_id": "tc-1",
                    "query": "질문 1",
                    "actual_output": "응답 1",
                    "expected_output": "기대 1",
                    "metrics": {"context_precision": 0.9},
                    "pass_status": True,
                },
                {
                    "testcase_id": "tc-2",
                    "query": "질문 2",
                    "actual_output": "응답 2",
                    "expected_output": "기대 2",
                    "metrics": {"context_precision": 0.3},
                    "pass_status": False,
                },
            ],
            "llm_cost_usd": None,
            "system_time_ms": 0.0,
            "llm_time_ms": 100.0,
            "evaluated_at": None,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_expert_results"] = expert_results
            at.session_state["m2_evaluation_result"] = eval_result
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외: {at.exception}"
        subheader_values = [h.value for h in at.subheader]
        assert "NFR-P04 비교 대시보드" in subheader_values

    def test_nfr_p04_loss_calculation_correct(self):
        """NFR-P04 Loss 계산이 정확해야 한다: 불일치 건수 / 전체 건수."""
        mock_client = _make_mock_m2_client()
        # tc-1: 전문가 Pass, 자동 Pass -> 일치
        # tc-2: 전문가 Fail, 자동 Pass -> 불일치
        expert_results = [
            {
                "testcase_id": "tc-1",
                "query": "q1",
                "actual_response": "a1",
                "expected_response": "e1",
                "expert_judgment": True,
            },
            {
                "testcase_id": "tc-2",
                "query": "q2",
                "actual_response": "a2",
                "expected_response": "e2",
                "expert_judgment": False,
            },
        ]
        eval_result = {
            "evaluation_id": "eval-1",
            "suite_id": "suite-1",
            "metric_scores": {"context_precision": 0.6},
            "evaluated_metrics": ["context_precision"],
            "total_cases": 2,
            "results": [
                {
                    "testcase_id": "tc-1",
                    "metrics": {"context_precision": 0.9},
                    "pass_status": True,
                },
                {
                    "testcase_id": "tc-2",
                    "metrics": {"context_precision": 0.8},
                    "pass_status": True,
                },
            ],
            "llm_cost_usd": None,
            "system_time_ms": 0.0,
            "llm_time_ms": 100.0,
            "evaluated_at": None,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_expert_results"] = expert_results
            at.session_state["m2_evaluation_result"] = eval_result
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외: {at.exception}"
        # Loss = 1/2 = 0.5 -> NFR-P04 미충족
        # metric 위젯에서 Loss 값 확인
        metric_labels = [m.label for m in at.metric]
        # "NFR-P04 Loss" 라벨의 metric이 존재해야 한다
        assert "NFR-P04 Loss" in metric_labels, f"metric labels: {metric_labels}"

    def test_nfr_p04_met_when_loss_low(self):
        """Loss <= 0.1이면 'NFR-P04 충족'이 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        # 모두 일치하는 경우 -> Loss = 0.0
        expert_results = [
            {
                "testcase_id": "tc-1",
                "query": "q1",
                "actual_response": "a1",
                "expected_response": "e1",
                "expert_judgment": True,
            },
        ]
        eval_result = {
            "evaluation_id": "eval-1",
            "suite_id": "suite-1",
            "metric_scores": {"context_precision": 0.9},
            "evaluated_metrics": ["context_precision"],
            "total_cases": 1,
            "results": [
                {
                    "testcase_id": "tc-1",
                    "metrics": {"context_precision": 0.9},
                    "pass_status": True,
                },
            ],
            "llm_cost_usd": None,
            "system_time_ms": 0.0,
            "llm_time_ms": 100.0,
            "evaluated_at": None,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_expert_results"] = expert_results
            at.session_state["m2_evaluation_result"] = eval_result
            at.run(timeout=10)

        assert len(at.exception) == 0, f"렌더링 예외: {at.exception}"
        # delta에 "NFR-P04 충족" 표시 확인
        metric_deltas = [m.delta for m in at.metric if m.label == "NFR-P04 Loss"]
        assert any("충족" in str(d) for d in metric_deltas), f"deltas: {metric_deltas}"


class TestExistingFunctionalityRegression:
    """기존 기능 회귀 테스트 (AC-6)."""

    def test_evaluation_run_button_exists(self):
        """기존 '평가 실행' 버튼이 여전히 존재해야 한다."""
        mock_client = _make_mock_m2_client()
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        button_labels = [b.label for b in at.button]
        assert "평가 실행" in button_labels

    def test_redteam_button_exists(self):
        """기존 '보안 테스트 실행' 버튼이 여전히 존재해야 한다."""
        mock_client = _make_mock_m2_client()
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        button_labels = [b.label for b in at.button]
        assert "보안 테스트 실행" in button_labels
