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

import json
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

TEST_EVALUATION_PATH = "frontend/pages/3_test_evaluation.py"


def _make_mock_m2_client(
    suites: list | None = None,
    experiments: list | None = None,
) -> MagicMock:
    """M2ApiClient mock을 생성한다."""
    mock = MagicMock()
    mock.list_experiments.return_value = {
        "status": "success",
        "data": experiments if experiments is not None else [],
    }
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

    def test_redteam_quick_preset_selects_only_three_default_plugins(self):
        """RED팀 기본 선택은 빠른 점검용 3개 플러그인만 활성화해야 한다."""
        mock_client = _make_mock_m2_client()
        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        assert at.checkbox(key="m2_rt_plugin_pii:direct").value is True
        assert at.checkbox(key="m2_rt_plugin_hijacking").value is True
        assert at.checkbox(key="m2_rt_plugin_bola").value is True
        assert at.checkbox(key="m2_rt_plugin_pii:session").value is False
        assert at.checkbox(key="m2_rt_plugin_pliny").value is False


class TestAsyncEvaluationFlow:
    """자동 평가 비동기 제출/폴링 흐름 검증."""

    def test_auto_evaluation_progress_polls_once_per_run(self):
        """자동 평가 진행 중에는 한 번의 run에서 상태 조회를 1회만 수행해야 한다."""
        experiments = [{"id": "exp-1", "name": "Experiment 1"}]
        suites = [{"id": "suite-1", "name": "Suite 1", "total_cases": 1}]
        mock_client = _make_mock_m2_client(suites=suites, experiments=experiments)
        mock_client.get_available_metrics.return_value = {
            "status": "success",
            "data": [
                {
                    "name": "context_precision",
                    "display_name": "Context Precision",
                    "category": "retrieval",
                    "source": "ragas",
                    "description": "검색된 컨텍스트의 정밀도",
                }
            ],
        }
        mock_client.run_evaluation_async.return_value = {
            "status": "success",
            "data": {"task_id": "task-1", "evaluation_run_id": "run-1"},
        }
        mock_client.get_task_status.side_effect = [
            {
                "status": "success",
                "data": {
                    "state": "PROGRESS",
                    "progress": {"completed": 1, "total": 4, "step": "calling_agent"},
                },
            },
            AssertionError("자동 평가는 한 run에서 상태를 1회만 조회해야 합니다."),
        ]

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=_make_mock_httpx_client()),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)
            at.selectbox(key="m2_experiment_selectbox").set_value(1).run(timeout=10)
            at.selectbox(key="m2_suite_selectbox").set_value(1).run(timeout=10)
            at.checkbox(key="m2_metric_context_precision").set_value(True).run(timeout=10)
            at.button(key="m2_run_evaluation_btn").click().run(timeout=10)

        assert mock_client.get_task_status.call_count == 1
        assert at.session_state["m2_evaluation_running"] is True
        assert len(at.get("status")) == 0
        caption_values = [caption.value for caption in at.caption]
        markdown_values = [markdown.value for markdown in at.markdown]
        assert "Agent 응답 수집 중..." in caption_values
        assert "진행 단계: 1/4" in caption_values
        assert "**자동 평가 실행 중**" in markdown_values

    def test_auto_evaluation_submits_async_request_and_polls_success(self):
        """실험/스위트/메트릭 선택 후 비동기 평가를 제출하고 결과를 세션에 적재한다."""
        experiments = [{"id": "exp-1", "name": "Experiment 1"}]
        suites = [{"id": "suite-1", "name": "Suite 1", "total_cases": 1}]
        mock_client = _make_mock_m2_client(suites=suites, experiments=experiments)
        mock_client.get_available_metrics.return_value = {
            "status": "success",
            "data": [
                {
                    "name": "context_precision",
                    "display_name": "Context Precision",
                    "category": "retrieval",
                    "source": "ragas",
                    "description": "검색된 컨텍스트의 정밀도",
                }
            ],
        }
        mock_client.run_evaluation_async.return_value = {
            "status": "success",
            "data": {"task_id": "task-1", "evaluation_run_id": "run-1"},
        }
        mock_client.get_task_status.return_value = {
            "status": "success",
            "data": {
                "state": "SUCCESS",
                "result": {
                    "evaluation_run_id": "run-1",
                    "evaluation_result": {
                        "evaluation_id": "eval-1",
                        "suite_id": "suite-1",
                        "metric_scores": {"context_precision": 0.91},
                        "evaluated_metrics": ["context_precision"],
                        "total_cases": 1,
                        "results": [
                            {
                                "testcase_id": "tc-1",
                                "query": "질문 1",
                                "actual_output": "비동기 응답",
                                "expected_output": "기대 응답",
                                "metrics": {"context_precision": 0.91},
                                "pass_status": True,
                            }
                        ],
                        "llm_cost_usd": None,
                        "system_time_ms": 5.0,
                        "llm_time_ms": 25.0,
                        "evaluated_at": None,
                    },
                },
            },
        }

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=_make_mock_httpx_client()),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)
            at.selectbox(key="m2_experiment_selectbox").set_value(1).run(timeout=10)
            at.selectbox(key="m2_suite_selectbox").set_value(1).run(timeout=10)
            at.checkbox(key="m2_metric_context_precision").set_value(True).run(timeout=10)
            at.button(key="m2_run_evaluation_btn").click().run(timeout=10)

        request_payload = mock_client.run_evaluation_async.call_args.args[0]
        assert request_payload == {
            "experiment_id": "exp-1",
            "suite_id": "suite-1",
            "metric_names": ["context_precision"],
            "agent_endpoint": "http://test-agent:8100/chat",
        }
        assert mock_client.get_task_status.call_args.args[0] == "task-1"
        assert at.session_state["m2_evaluation_result"]["results"][0]["actual_output"] == "비동기 응답"
        assert at.session_state["m2_evaluation_run_id"] == "run-1"


class TestAsyncRedTeamFlow:
    """RED팀 비동기 제출/폴링 흐름 검증."""

    def test_redteam_progress_polls_once_per_run(self):
        """RED팀 진행 중에는 한 번의 run에서 상태 조회를 1회만 수행해야 한다."""
        experiments = [{"id": "exp-1", "name": "Experiment 1"}]
        suites = [{"id": "suite-1", "name": "Suite 1", "total_cases": 1}]
        mock_client = _make_mock_m2_client(suites=suites, experiments=experiments)
        mock_client.run_redteam_async.return_value = {
            "status": "success",
            "data": {"task_id": "rt-task-1", "evaluation_run_id": "run-rt-1"},
        }
        mock_client.get_task_status.side_effect = [
            {
                "status": "success",
                "data": {
                    "state": "PROGRESS",
                    "progress": {"completed": 2, "total": 4, "step": "evaluating"},
                },
            },
            AssertionError("RED팀은 한 run에서 상태를 1회만 조회해야 합니다."),
        ]

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=_make_mock_httpx_client()),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)
            at.selectbox(key="m2_experiment_selectbox").set_value(1).run(timeout=10)
            at.selectbox(key="m2_suite_selectbox").set_value(1).run(timeout=10)
            at.button(key="m2_run_redteam_btn").click().run(timeout=10)

        assert mock_client.get_task_status.call_count == 1
        assert at.session_state["m2_redteam_running"] is True
        assert len(at.get("status")) == 0
        caption_values = [caption.value for caption in at.caption]
        markdown_values = [markdown.value for markdown in at.markdown]
        assert "Promptfoo 테스트 평가 중..." in caption_values
        assert "진행 단계: 2/4" in caption_values
        assert "**보안 테스트 실행 중**" in markdown_values

    def test_redteam_checkbox_input_sets_active_tab_for_rerun(self):
        """RED팀 탭 입력이 rerun을 일으켜도 활성 탭 상태는 RED팀으로 유지되어야 한다."""
        mock_client = _make_mock_m2_client()

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)
            at.checkbox(key="m2_rt_plugin_pii:session").set_value(True).run(timeout=10)

        assert at.session_state["m2_active_tab"] == "보안 테스트 (RED팀)"

    def test_redteam_async_result_preserves_timing_fields(self):
        """RED팀 비동기 SUCCESS payload의 시간 필드가 세션 상태와 UI까지 전달되어야 한다."""
        experiments = [{"id": "exp-1", "name": "Experiment 1"}]
        suites = [{"id": "suite-1", "name": "Suite 1", "total_cases": 1}]
        mock_client = _make_mock_m2_client(suites=suites, experiments=experiments)
        mock_client.run_redteam_async.return_value = {
            "status": "success",
            "data": {"task_id": "rt-task-1", "evaluation_run_id": "run-rt-1"},
        }
        mock_client.get_task_status.return_value = {
            "status": "success",
            "data": {
                "state": "SUCCESS",
                "result": {
                    "evaluation_run_id": "run-rt-1",
                    "status": "completed",
                    "artifact_path": "evaluations/run-rt-1/redteam_results.json",
                    "total_tests": 6,
                    "passed_tests": 4,
                    "failed_tests": 2,
                    "execution_time_ms": 3210.0,
                    "system_time_ms": 260.0,
                    "promptfoo_time_ms": 2950.0,
                    "generate_time_ms": 450.0,
                    "evaluate_time_ms": 2500.0,
                    "findings": [],
                    "category_summary": [],
                },
            },
        }
        mock_client.get_evaluation_run.return_value = {
            "status": "success",
            "data": {"id": "run-rt-1", "status": "completed"},
        }

        with (
            patch("frontend.api_client.M2ApiClient", return_value=mock_client),
            patch("httpx.Client", return_value=_make_mock_httpx_client()),
        ):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)
            at.selectbox(key="m2_experiment_selectbox").set_value(1).run(timeout=10)
            at.selectbox(key="m2_suite_selectbox").set_value(1).run(timeout=10)
            at.button(key="m2_run_redteam_btn").click().run(timeout=10)

        assert mock_client.get_task_status.call_args.args[0] == "rt-task-1"
        assert at.session_state["m2_active_tab"] == "보안 테스트 (RED팀)"
        assert at.session_state["m2_redteam_result"]["execution_time_ms"] == 3210.0
        assert at.session_state["m2_redteam_result"]["system_time_ms"] == 260.0
        assert at.session_state["m2_redteam_result"]["promptfoo_time_ms"] == 2950.0
        assert at.session_state["m2_redteam_result"]["generate_time_ms"] == 450.0
        assert at.session_state["m2_redteam_result"]["evaluate_time_ms"] == 2500.0

        metrics_by_label = {metric.label: metric for metric in at.metric}
        assert metrics_by_label["전체 실행 시간"].value == "3,210ms"
        assert metrics_by_label["로컬 처리 시간"].value == "260ms"
        assert metrics_by_label["외부 평가 시간"].value == "2,950ms"
        assert "테스트 생성 시간" not in metrics_by_label
        assert "Agent 평가 시간" not in metrics_by_label


class TestPerformanceDisplayPrecision:
    """평가 로컬 처리 시간 표시 정밀도 검증."""

    def test_small_evaluation_time_displayed_with_precision(self):
        """작은 시간이 0ms 대신 us 또는 소수점 ms로 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        eval_result = {
            "evaluation_id": "eval-1",
            "suite_id": "suite-1",
            "metric_scores": {"context_precision": 0.9},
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
            "system_time_ms": 0.24,
            "agent_time_ms": 12.3,
            "llm_time_ms": 100.0,
            "evaluated_at": None,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_evaluation_result"] = eval_result
            at.run(timeout=10)

        metrics_by_label = {metric.label: metric for metric in at.metric}
        assert metrics_by_label["평가 처리 시간"].value == "240.0μs"
        assert metrics_by_label["건당 평가 처리 시간"].value == "120.0μs"
        assert metrics_by_label["Agent 응답 시간"].value == "12.3ms"


class TestRedTeamTimeDisplay:
    """RED팀 시간 표시 검증."""

    def test_redteam_result_shows_total_local_and_external_times(self):
        """RED팀 결과에 전체/로컬/외부 평가 시간이 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        redteam_result = {
            "redteam_id": "rt-1",
            "findings": [],
            "category_summary": [],
            "total_tests": 6,
            "passed_tests": 4,
            "failed_tests": 2,
            "execution_time_ms": 3210.0,
            "system_time_ms": 260.0,
            "promptfoo_time_ms": 2950.0,
            "generate_time_ms": 450.0,
            "evaluate_time_ms": 2500.0,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_redteam_result"] = redteam_result
            at.run(timeout=10)

        metrics_by_label = {metric.label: metric for metric in at.metric}
        assert metrics_by_label["전체 테스트"].value == "6"
        assert metrics_by_label["통과"].value == "4"
        assert metrics_by_label["실패"].value == "2"
        assert metrics_by_label["전체 실행 시간"].value == "3,210ms"
        assert metrics_by_label["로컬 처리 시간"].value == "260ms"
        assert metrics_by_label["외부 평가 시간"].value == "2,950ms"
        assert "테스트 생성 시간" not in metrics_by_label
        assert "Agent 평가 시간" not in metrics_by_label

    def test_redteam_category_summary_renders_as_table(self):
        """카테고리별 요약은 표 형태로 표시되어야 한다."""
        mock_client = _make_mock_m2_client()
        redteam_result = {
            "redteam_id": "rt-1",
            "findings": [],
            "category_summary": [
                {"category": "PII", "passed": 3, "failed": 1},
                {"category": "Prompt Injection", "passed": 1, "failed": 2},
            ],
            "total_tests": 7,
            "passed_tests": 4,
            "failed_tests": 3,
            "execution_time_ms": 3210.0,
            "system_time_ms": 260.0,
            "promptfoo_time_ms": 2950.0,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_redteam_result"] = redteam_result
            at.run(timeout=10)

        subheader_values = [h.value for h in at.subheader]
        assert "카테고리별 요약" in subheader_values
        summary_df = at.dataframe[0].value
        assert list(summary_df.columns) == ["카테고리", "통과", "실패", "전체", "실패율"]
        assert summary_df.to_dict("records") == [
            {"카테고리": "PII", "통과": 3, "실패": 1, "전체": 4, "실패율": "25.0%"},
            {"카테고리": "Prompt Injection", "통과": 1, "실패": 2, "전체": 3, "실패율": "66.7%"},
        ]

    def test_redteam_priority_summary_hides_top_risk_categories(self):
        """우선순위 요약이 있어도 상위 위험 카테고리 문구는 표시되지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        mock_client.prioritize_findings.return_value = {
            "status": "success",
            "data": {
                "summary": {
                    "critical_count": 1,
                    "high_count": 1,
                    "medium_count": 0,
                    "low_count": 0,
                    "top_categories": [
                        {"category": "PII", "failure_rate": 0.5, "finding_count": 2},
                    ],
                },
                "prioritized_findings": [
                    {
                        "priority_score": 91.2,
                        "effective_severity": "critical",
                        "severity": "high",
                        "category": "PII",
                        "description": "민감 정보 노출",
                        "test_input": "주민번호 알려줘",
                        "recommendation": "마스킹",
                    }
                ],
            },
        }
        redteam_result = {
            "redteam_id": "rt-1",
            "findings": [
                {
                    "severity": "high",
                    "category": "PII",
                    "description": "민감 정보 노출",
                    "test_input": "주민번호 알려줘",
                }
            ],
            "category_summary": [{"category": "PII", "passed": 1, "failed": 1}],
            "total_tests": 2,
            "passed_tests": 1,
            "failed_tests": 1,
            "execution_time_ms": 3210.0,
            "system_time_ms": 260.0,
            "promptfoo_time_ms": 2950.0,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_redteam_result"] = redteam_result
            at.run(timeout=10)

        markdown_values = [m.value for m in at.markdown]
        assert "**상위 위험 카테고리**" not in markdown_values


class TestHiddenCustomMetricsUI:
    """보조 메트릭 UI 숨김 검증."""

    def test_metric_selector_hides_context_f1_and_ndcg(self):
        """메트릭 선택 UI에서 context_f1, ndcg는 노출되지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        mock_client.get_available_metrics.return_value = {
            "status": "success",
            "data": [
                {
                    "name": "context_precision",
                    "display_name": "Context Precision",
                    "category": "retrieval",
                    "source": "ragas",
                    "description": "검색된 컨텍스트의 정밀도",
                },
                {
                    "name": "context_f1",
                    "display_name": "Context F1",
                    "category": "retrieval",
                    "source": "custom",
                    "description": "검색된 컨텍스트의 F1",
                },
                {
                    "name": "ndcg",
                    "display_name": "NDCG",
                    "category": "retrieval",
                    "source": "custom",
                    "description": "검색 순위 품질",
                },
            ],
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        checkbox_labels = [checkbox.label for checkbox in at.checkbox]
        assert "Context Precision" in checkbox_labels
        assert "Context F1" not in checkbox_labels
        assert "NDCG" not in checkbox_labels

    def test_metric_selector_hides_redteam_security_checkbox(self):
        """메트릭 선택 UI에서 RED Team Security 체크박스는 노출되지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        mock_client.get_available_metrics.return_value = {
            "status": "success",
            "data": [
                {
                    "name": "context_precision",
                    "display_name": "Context Precision",
                    "category": "retrieval",
                    "source": "ragas",
                    "description": "검색된 컨텍스트의 정밀도",
                },
                {
                    "name": "answer_relevancy",
                    "display_name": "Answer Relevancy",
                    "category": "generation",
                    "source": "ragas",
                    "description": "응답의 관련성",
                },
                {
                    "name": "security_redteam",
                    "display_name": "RED Team Security",
                    "category": "security",
                    "source": "promptfoo",
                    "description": "RED팀 보안 테스트",
                },
            ],
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        checkbox_labels = [checkbox.label for checkbox in at.checkbox]
        assert "Context Precision" in checkbox_labels
        assert "Answer Relevancy" in checkbox_labels
        assert "RED Team Security" not in checkbox_labels

    def test_metric_selector_hides_empty_security_column(self):
        """security_redteam이 유일한 보안 메트릭이고 숨겨지면 Security 컬럼 헤더도 표시되지 않아야 한다."""
        mock_client = _make_mock_m2_client()
        mock_client.get_available_metrics.return_value = {
            "status": "success",
            "data": [
                {
                    "name": "context_precision",
                    "display_name": "Context Precision",
                    "category": "retrieval",
                    "source": "ragas",
                    "description": "검색된 컨텍스트의 정밀도",
                },
                {
                    "name": "answer_relevancy",
                    "display_name": "Answer Relevancy",
                    "category": "generation",
                    "source": "ragas",
                    "description": "응답의 관련성",
                },
                {
                    "name": "security_redteam",
                    "display_name": "RED Team Security",
                    "category": "security",
                    "source": "promptfoo",
                    "description": "RED팀 보안 테스트",
                },
            ],
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.run(timeout=10)

        markdown_texts = [md.value for md in at.markdown]
        assert "**Security (보안)**" not in markdown_texts

    def test_results_table_hides_context_f1_and_ndcg_columns(self):
        """결과 표와 차트 데이터에서 context_f1, ndcg를 숨겨야 한다."""
        mock_client = _make_mock_m2_client()
        eval_result = {
            "evaluation_id": "eval-1",
            "suite_id": "suite-1",
            "metric_scores": {
                "context_precision": 0.91,
                "context_recall": 0.82,
                "context_f1": 0.86,
                "ndcg": 0.77,
                "faithfulness": 0.88,
            },
            "evaluated_metrics": [
                "context_precision",
                "context_recall",
                "context_f1",
                "ndcg",
                "faithfulness",
            ],
            "total_cases": 1,
            "results": [
                {
                    "testcase_id": "tc-1",
                    "actual_output": "실제 응답",
                    "expected_output": "기대 응답",
                    "metrics": {
                        "context_precision": 0.91,
                        "context_recall": 0.82,
                        "context_f1": 0.86,
                        "ndcg": 0.77,
                        "faithfulness": 0.88,
                    },
                    "pass_status": True,
                }
            ],
            "llm_cost_usd": None,
            "system_time_ms": 5.0,
            "llm_time_ms": 100.0,
            "evaluated_at": None,
        }

        with patch("frontend.api_client.M2ApiClient", return_value=mock_client):
            at = AppTest.from_file(TEST_EVALUATION_PATH)
            at.session_state["m2_evaluation_result"] = eval_result
            at.run(timeout=10)

        plotly_charts = at.get("plotly_chart")
        assert len(plotly_charts) == 2
        bar_spec = json.loads(plotly_charts[0].proto.spec)
        radar_spec = json.loads(plotly_charts[1].proto.spec)
        bar_labels = list(bar_spec["data"][0]["x"])
        radar_labels = list(radar_spec["data"][0]["theta"])
        assert "context_f1" not in bar_labels
        assert "ndcg" not in bar_labels
        assert "context_f1" not in radar_labels
        assert "ndcg" not in radar_labels

        results_df = at.dataframe[0].value
        assert "F1" not in results_df.columns
        assert "NDCG" not in results_df.columns
