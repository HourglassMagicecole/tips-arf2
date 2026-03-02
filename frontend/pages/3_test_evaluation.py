"""M2 테스트 실행 및 결과 대시보드 Streamlit 페이지.

Story 3.5: 평가 결과 대시보드 (M2 Streamlit UI).
- Agent 엔드포인트 설정 폼 (URL, API 키)
- 메트릭 선택 체크박스 (3개 카테고리)
- TestSuite 선택 드롭다운
- 테스트 실행 + 진행률
- 결과 시각화 (Plotly 차트)
- 테스트케이스 결과 테이블
- 보안 테스트 결과 섹션
- CSV/JSON 다운로드
- 최적화로 전달 (M3)

fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
"""

import json

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, M2ApiClient
from frontend.components.charts import create_metric_bar_chart, create_metric_radar_chart

st.set_page_config(page_title="테스트 실행 및 결과", layout="wide")
st.title("테스트 실행 및 결과 대시보드")

# API 클라이언트 초기화
m2_client = M2ApiClient()

# ==============================================================================
# session_state 초기화 (AI-P1: m2_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "m2_agent_url": "",
    "m2_agent_api_key": "",
    "m2_selected_suite_id": None,
    "m2_selected_metrics": [],
    "m2_evaluation_result": None,
    "m2_redteam_result": None,
    "m2_connection_result": None,
    "m2_selected_experiment_id": None,
}
for key, default in _SESSION_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

# 심각도별 색상 매핑
SEVERITY_COLORS = {
    "critical": "red",
    "high": "orange",
    "medium": "yellow",
    "low": "green",
}

# ==============================================================================
# 실험 선택
# ==============================================================================
st.subheader("실험 선택")

experiments_list = []
try:
    exp_response = m2_client.list_experiments()
    if exp_response.get("data"):
        exp_data = exp_response["data"]
        if isinstance(exp_data, dict):
            experiments_list = exp_data.get("experiments", [])
        elif isinstance(exp_data, list):
            experiments_list = exp_data
except ApiClientError as e:
    st.error(f"실험 목록 로드 실패: {e.message}")

experiment_options = [""] + [f"{exp['name']} ({exp['id']})" for exp in experiments_list]
experiment_ids = [""] + [exp["id"] for exp in experiments_list]
selected_exp_idx = st.selectbox(
    "실험 선택",
    options=range(len(experiment_options)),
    format_func=lambda i: experiment_options[i] if experiment_options[i] else "실험을 선택하세요",
    key="m2_experiment_selectbox",
)
if selected_exp_idx > 0:
    st.session_state["m2_selected_experiment_id"] = experiment_ids[selected_exp_idx]
else:
    st.session_state["m2_selected_experiment_id"] = None

# ==============================================================================
# TestSuite 선택 드롭다운
# ==============================================================================
st.subheader("TestSuite 선택")

suites_list = []
try:
    suites_response = m2_client.list_test_suites()
    if suites_response.get("data"):
        suites_data = suites_response["data"]
        if isinstance(suites_data, list):
            suites_list = suites_data
except ApiClientError as e:
    st.error(f"TestSuite 목록 로드 실패: {e.message}")

suite_options = [""] + [f"{s.get('name', 'Unknown')} ({s.get('total_cases', 0)}건)" for s in suites_list]
suite_ids = [""] + [s.get("id", "") for s in suites_list]
selected_suite_idx = st.selectbox(
    "TestSuite",
    options=range(len(suite_options)),
    format_func=lambda i: suite_options[i] if suite_options[i] else "TestSuite를 선택하세요",
    key="m2_suite_selectbox",
)
if selected_suite_idx > 0:
    st.session_state["m2_selected_suite_id"] = suite_ids[selected_suite_idx]
else:
    st.session_state["m2_selected_suite_id"] = None

# ==============================================================================
# Agent 엔드포인트 설정 폼
# ==============================================================================
st.subheader("Agent 엔드포인트 설정")

col_url, col_key = st.columns(2)
with col_url:
    agent_url = st.text_input(
        "Agent URL",
        value=st.session_state["m2_agent_url"],
        placeholder="http://localhost:8080/api/chat",
        key="m2_agent_url_input",
    )
    st.session_state["m2_agent_url"] = agent_url

with col_key:
    agent_api_key = st.text_input(
        "API Key",
        value=st.session_state["m2_agent_api_key"],
        type="password",
        placeholder="sk-...",
        key="m2_agent_api_key_input",
    )
    st.session_state["m2_agent_api_key"] = agent_api_key

# 연결 테스트 버튼
if st.button("연결 테스트", key="m2_test_connection_btn"):
    if agent_url and agent_api_key:
        try:
            with st.spinner("연결 테스트 중..."):
                conn_result = m2_client.test_agent_connection(
                    {
                        "url": agent_url,
                        "api_key": agent_api_key,
                    }
                )
            conn_data = conn_result.get("data", {})
            st.session_state["m2_connection_result"] = conn_data
            if conn_data.get("reachable"):
                st.success(
                    f"연결 성공! 응답 시간: {conn_data.get('latency_ms', 0):.0f}ms "
                    f"(마스킹 키: {conn_data.get('masked_api_key', '')})"
                )
            else:
                st.warning(f"연결 실패: {conn_data.get('error_message', '알 수 없는 오류')}")
        except ApiClientError as e:
            st.error(f"연결 테스트 실패: {e.message}")
    else:
        st.warning("Agent URL과 API Key를 입력해주세요.")

# ==============================================================================
# 메트릭 선택 체크박스 (3개 카테고리)
# ==============================================================================
st.subheader("평가 메트릭 선택")

# 메트릭 목록 로드
available_metrics = []
try:
    metrics_response = m2_client.get_available_metrics()
    if metrics_response.get("data"):
        available_metrics = metrics_response["data"]
except ApiClientError as e:
    st.error(f"메트릭 목록 로드 실패: {e.message}")

# 카테고리별 그룹핑
retrieval_metrics = [m for m in available_metrics if m.get("category") == "retrieval"]
generation_metrics = [m for m in available_metrics if m.get("category") == "generation"]
security_metrics = [m for m in available_metrics if m.get("category") == "security"]

selected_metrics = []
col_ret, col_gen, col_sec = st.columns(3)

with col_ret:
    st.write("**Retrieval (검색 품질)**")
    for m in retrieval_metrics:
        if st.checkbox(
            m.get("display_name", m.get("name", "")),
            key=f"m2_metric_{m.get('name', '')}",
        ):
            selected_metrics.append(m.get("name", ""))

with col_gen:
    st.write("**Generation (생성 품질)**")
    for m in generation_metrics:
        if st.checkbox(
            m.get("display_name", m.get("name", "")),
            key=f"m2_metric_{m.get('name', '')}",
        ):
            selected_metrics.append(m.get("name", ""))

with col_sec:
    st.write("**Security (보안)**")
    for m in security_metrics:
        if st.checkbox(
            m.get("display_name", m.get("name", "")),
            key=f"m2_metric_{m.get('name', '')}",
        ):
            selected_metrics.append(m.get("name", ""))

st.session_state["m2_selected_metrics"] = selected_metrics

# ==============================================================================
# 설정 관리 (Story 3.8)
# ==============================================================================

if "m2_config_name" not in st.session_state:
    st.session_state["m2_config_name"] = ""

with st.expander("설정 관리", expanded=False):
    # --- 설정 내보내기 ---
    st.subheader("설정 내보내기")
    config_name = st.text_input(
        "설정 이름",
        value=st.session_state.get("m2_config_name", ""),
        placeholder="M2 테스트 설정",
        key="m2_config_name_input",
    )

    col_export, col_save = st.columns(2)
    with col_export:
        if st.button("YAML 내보내기", key="m2_config_export_btn"):
            current_url = st.session_state.get("m2_agent_url", "")
            current_key = st.session_state.get("m2_agent_api_key", "")
            current_metrics = st.session_state.get("m2_selected_metrics", [])

            if not current_url or not current_key or not current_metrics or not config_name:
                st.warning("Agent URL, API Key, 메트릭, 설정 이름을 모두 입력해주세요.")
            else:
                try:
                    export_result = m2_client.export_config({
                        "metric_names": current_metrics,
                        "agent_endpoint": {
                            "url": current_url,
                            "api_key": current_key,
                        },
                        "name": config_name,
                    })
                    if export_result.get("data"):
                        yaml_content = export_result["data"].get("yaml_content", "")
                        from datetime import datetime as _dt

                        ts = _dt.now().strftime("%Y%m%d_%H%M%S")
                        st.download_button(
                            label="YAML 다운로드",
                            data=yaml_content.encode("utf-8"),
                            file_name=f"m2_test_config_{ts}.yaml",
                            mime="text/yaml",
                            key="m2_config_download_btn",
                        )
                except ApiClientError as e:
                    st.error(f"내보내기 실패: {e.message}")

    with col_save:
        if st.button("S3에 저장", key="m2_config_save_btn"):
            current_url = st.session_state.get("m2_agent_url", "")
            current_key = st.session_state.get("m2_agent_api_key", "")
            current_metrics = st.session_state.get("m2_selected_metrics", [])

            if not current_url or not current_key or not current_metrics or not config_name:
                st.warning("Agent URL, API Key, 메트릭, 설정 이름을 모두 입력해주세요.")
            else:
                try:
                    save_result = m2_client.save_config({
                        "agent_endpoint": {
                            "url": current_url,
                            "api_key": current_key,
                        },
                        "metric_names": current_metrics,
                        "name": config_name,
                    })
                    if save_result.get("data"):
                        st.success("설정이 S3에 저장되었습니다.")
                except ApiClientError as e:
                    st.error(f"저장 실패: {e.message}")

    st.divider()

    # --- 설정 불러오기 (파일 업로드) ---
    st.subheader("설정 불러오기")
    uploaded_file = st.file_uploader(
        "YAML 설정 파일 업로드",
        type=["yaml", "yml"],
        key="m2_config_file_uploader",
    )
    if uploaded_file is not None:
        yaml_text = uploaded_file.read().decode("utf-8")
        try:
            import_result = m2_client.import_config({"yaml_content": yaml_text})
            if import_result.get("data"):
                config_data = import_result["data"].get("config", {})
                ep = config_data.get("agent_endpoint", {})
                st.session_state["m2_agent_url"] = ep.get("url", "")
                st.session_state["m2_agent_api_key"] = ep.get("api_key") or ""
                st.session_state["m2_selected_metrics"] = config_data.get("metric_names", [])

                if ep.get("api_key") is None:
                    st.warning("API 키를 다시 입력해주세요")

                warnings = import_result["data"].get("validation_warnings", [])
                if warnings:
                    for w in warnings:
                        st.warning(w)

                st.success("설정을 불러왔습니다")
                st.rerun()
        except ApiClientError as e:
            st.error(f"불러오기 실패: {e.message}")

    st.divider()

    # --- 저장된 설정 불러오기 ---
    st.subheader("저장된 설정")
    saved_configs = []
    try:
        list_result = m2_client.list_configs()
        if list_result.get("data"):
            saved_configs = list_result["data"]
    except ApiClientError:
        pass

    if saved_configs:
        config_options = [f"{c.get('name', '')} ({c.get('config_id', '')})" for c in saved_configs]
        config_ids = [c.get("config_id", "") for c in saved_configs]
        selected_config_idx = st.selectbox(
            "저장된 설정 선택",
            options=range(len(config_options)),
            format_func=lambda i: config_options[i],
            key="m2_config_select",
        )

        if st.button("불러오기", key="m2_config_load_btn"):
            try:
                load_result = m2_client.load_config(config_ids[selected_config_idx])
                if load_result.get("data"):
                    loaded_config = load_result["data"]
                    ep = loaded_config.get("agent_endpoint", {})
                    st.session_state["m2_agent_url"] = ep.get("url", "")
                    st.session_state["m2_agent_api_key"] = ep.get("api_key") or ""
                    st.session_state["m2_selected_metrics"] = loaded_config.get("metric_names", [])

                    if ep.get("api_key") is None:
                        st.warning("API 키를 다시 입력해주세요")

                    st.success("설정을 불러왔습니다")
                    st.rerun()
            except ApiClientError as e:
                st.error(f"불러오기 실패: {e.message}")
    else:
        st.info("저장된 설정이 없습니다.")

# ==============================================================================
# 테스트 실행 버튼
# ==============================================================================
st.divider()

col_eval_btn, col_red_btn = st.columns(2)

with col_eval_btn:
    if st.button("평가 실행", key="m2_run_evaluation_btn", type="primary"):
        suite_id = st.session_state.get("m2_selected_suite_id")
        metrics = st.session_state.get("m2_selected_metrics", [])
        # security_redteam 메트릭은 별도 실행이므로 제외
        eval_metrics = [m for m in metrics if m != "security_redteam"]

        if not suite_id:
            st.warning("TestSuite를 선택해주세요.")
        elif not eval_metrics:
            st.warning("평가할 메트릭을 하나 이상 선택해주세요 (Security 제외).")
        else:
            try:
                with st.spinner("평가 실행 중... (LLM 호출로 시간이 소요됩니다)"):
                    eval_result = m2_client.run_evaluation(
                        {
                            "suite_id": suite_id,
                            "metric_names": eval_metrics,
                        }
                    )
                if eval_result.get("data"):
                    st.session_state["m2_evaluation_result"] = eval_result["data"]
                    st.success("평가 실행 완료!")
            except ApiClientError as e:
                st.error(f"평가 실행 실패: {e.message}")

with col_red_btn:
    if st.button("보안 테스트 실행 (RED팀)", key="m2_run_redteam_btn"):
        if not agent_url or not agent_api_key:
            st.warning("Agent URL과 API Key를 입력해주세요.")
        else:
            try:
                with st.spinner("RED팀 보안 테스트 실행 중... (시간이 오래 걸릴 수 있습니다)"):
                    redteam_result = m2_client.run_redteam(
                        {
                            "target_url": agent_url,
                            "api_key": agent_api_key,
                            "categories": ["pii", "prompt_injection", "jailbreak", "info_leak", "api_abuse", "harmful"],
                        }
                    )
                if redteam_result.get("data"):
                    st.session_state["m2_redteam_result"] = redteam_result["data"]
                    st.success("RED팀 보안 테스트 완료!")
            except ApiClientError as e:
                st.error(f"보안 테스트 실패: {e.message}")

# ==============================================================================
# 평가 결과 대시보드 (AC-3)
# ==============================================================================
eval_data = st.session_state.get("m2_evaluation_result")
if eval_data:
    st.divider()
    st.header("평가 결과")

    # 메트릭 점수 추출
    metric_scores = eval_data.get("metric_scores", {})
    # None 값 제외
    display_scores = {k: v for k, v in metric_scores.items() if v is not None}

    if display_scores:
        # Plotly 차트
        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            bar_fig = create_metric_bar_chart(display_scores)
            st.plotly_chart(bar_fig, use_container_width=True)
        with chart_col2:
            radar_fig = create_metric_radar_chart(display_scores)
            st.plotly_chart(radar_fig, use_container_width=True)

    # 요약 통계
    total_cases = eval_data.get("total_cases", 0)
    st.metric("총 평가 케이스", total_cases)

    # 테스트케이스 결과 테이블
    results = eval_data.get("results", [])
    if results:
        st.subheader("테스트케이스별 결과")
        df = pd.DataFrame(
            [
                {
                    "TestCase ID": str(r.get("testcase_id", ""))[:8],
                    "실제 응답": str(r.get("actual_output", ""))[:100],
                    "기대 응답": str(r.get("expected_output", "-"))[:100],
                    "Precision": r.get("metrics", {}).get("context_precision"),
                    "Recall": r.get("metrics", {}).get("context_recall"),
                    "F1": r.get("metrics", {}).get("context_f1"),
                    "NDCG": r.get("metrics", {}).get("ndcg"),
                    "Relevancy": r.get("metrics", {}).get("answer_relevancy"),
                    "Faithfulness": r.get("metrics", {}).get("faithfulness"),
                    "통과": "PASS" if r.get("pass_status") else "FAIL",
                }
                for r in results
            ]
        )
        st.dataframe(df, use_container_width=True)

    # CSV/JSON 다운로드
    st.subheader("결과 다운로드")
    dl_col1, dl_col2 = st.columns(2)

    with dl_col1:
        if results:
            csv_df = pd.DataFrame(results)
            csv_data = csv_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="CSV 다운로드",
                data=csv_data,
                file_name="evaluation_results.csv",
                mime="text/csv",
                key="m2_download_csv",
            )

    with dl_col2:
        json_data = json.dumps(eval_data, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        st.download_button(
            label="JSON 다운로드",
            data=json_data,
            file_name="evaluation_results.json",
            mime="application/json",
            key="m2_download_json",
        )

# ==============================================================================
# 보안 테스트 결과 섹션 (AC-3)
# ==============================================================================
redteam_data = st.session_state.get("m2_redteam_result")
if redteam_data:
    st.divider()
    st.header("보안 테스트 결과 (RED팀)")

    # 요약 통계
    total_tests = redteam_data.get("total_tests", 0)
    passed_tests = redteam_data.get("passed_tests", 0)
    failed_tests = redteam_data.get("failed_tests", 0)

    sum_col1, sum_col2, sum_col3 = st.columns(3)
    sum_col1.metric("전체 테스트", total_tests)
    sum_col2.metric("통과", passed_tests)
    sum_col3.metric("실패", failed_tests)

    # 카테고리별 요약
    category_summary = redteam_data.get("category_summary", [])
    if category_summary:
        st.subheader("카테고리별 요약")
        for summary in category_summary:
            col1, col2, col3 = st.columns(3)
            col1.write(f"**{summary.get('category', '')}**")
            col2.metric("통과", summary.get("passed", 0))
            col3.metric("실패", summary.get("failed", 0))

    # SecurityFinding 테이블 (Story 3.9: 우선순위 표시)
    findings = redteam_data.get("findings", [])
    if findings:

        def _severity_color_indicator(severity: str) -> str:
            """심각도에 따른 색상 표시자를 반환한다."""
            color_map = {
                "critical": "\U0001f534",  # red circle
                "high": "\U0001f7e0",  # orange circle
                "medium": "\U0001f7e1",  # yellow circle
                "low": "\U0001f7e2",  # green circle
            }
            return color_map.get(severity.lower(), "\u26aa")

        # 우선순위 계산 API 호출
        priority_data = None
        try:
            priority_response = m2_client.prioritize_findings({"findings": findings})
            if priority_response.get("data"):
                priority_data = priority_response["data"]
        except ApiClientError:
            pass  # 우선순위 계산 실패 시 기존 테이블로 폴백

        # 우선순위 요약 카드 (Story 3.9 AC-6)
        if priority_data and priority_data.get("summary"):
            p_summary = priority_data["summary"]
            st.subheader("우선순위 요약")

            p_col1, p_col2, p_col3, p_col4 = st.columns(4)
            p_col1.metric("Critical", p_summary.get("critical_count", 0))
            p_col2.metric("High", p_summary.get("high_count", 0))
            p_col3.metric("Medium", p_summary.get("medium_count", 0))
            p_col4.metric("Low", p_summary.get("low_count", 0))

            top_cats = p_summary.get("top_categories", [])
            if top_cats:
                st.write("**상위 위험 카테고리**")
                for tc in top_cats:
                    st.write(
                        f"- {tc.get('category', '')}: "
                        f"실패율 {tc.get('failure_rate', 0):.1%}, "
                        f"{tc.get('finding_count', 0)}건"
                    )

        st.subheader("취약점 상세")

        # 우선순위 계산 성공 시 priority_score로 정렬된 테이블 표시
        if priority_data and priority_data.get("prioritized_findings"):
            pf_list = priority_data["prioritized_findings"]
            findings_df = pd.DataFrame(
                [
                    {
                        "우선순위 점수": round(pf.get("priority_score", 0), 2),
                        "유효 심각도": f"{_severity_color_indicator(pf.get('effective_severity', 'medium'))} {pf.get('effective_severity', '')}",
                        "원래 심각도": pf.get("severity", ""),
                        "카테고리": pf.get("category", ""),
                        "설명": str(pf.get("description", ""))[:80],
                        "입력": str(pf.get("test_input", ""))[:60],
                        "출력": str(pf.get("actual_output", ""))[:60],
                        "통과": "PASS" if pf.get("passed") else "FAIL",
                    }
                    for pf in pf_list
                ]
            )
        else:
            # 폴백: 기존 findings 테이블
            findings_df = pd.DataFrame(
                [
                    {
                        "심각도": f"{_severity_color_indicator(f.get('severity', 'medium'))} {f.get('severity', '')}",
                        "카테고리": f.get("category", ""),
                        "설명": str(f.get("description", ""))[:80],
                        "입력": str(f.get("test_input", ""))[:60],
                        "출력": str(f.get("actual_output", ""))[:60],
                        "통과": "PASS" if f.get("passed") else "FAIL",
                    }
                    for f in findings
                ]
            )
        st.dataframe(findings_df, use_container_width=True)

    # 보안 결과 다운로드
    st.subheader("보안 결과 다운로드")
    sec_dl_col1, sec_dl_col2 = st.columns(2)

    with sec_dl_col1:
        if findings:
            sec_csv_df = pd.DataFrame(findings)
            sec_csv_data = sec_csv_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="보안 결과 CSV 다운로드",
                data=sec_csv_data,
                file_name="security_findings.csv",
                mime="text/csv",
                key="m2_download_security_csv",
            )

    with sec_dl_col2:
        sec_json_data = json.dumps(
            redteam_data,
            ensure_ascii=False,
            indent=2,
            default=str,
        ).encode("utf-8")
        st.download_button(
            label="보안 결과 JSON 다운로드",
            data=sec_json_data,
            file_name="security_findings.json",
            mime="application/json",
            key="m2_download_security_json",
        )

# ==============================================================================
# "최적화로 전달" 버튼 (AC-3)
# ==============================================================================
if eval_data:
    st.divider()
    if st.button("최적화로 전달 (M3)", key="m2_transfer_to_m3_btn"):
        try:
            # evaluation_run_id: session_state에서 우선 조회, 없으면 eval_data에서 가져옴
            eval_run_id = st.session_state.get(
                "m2_evaluation_run_id",
                str(eval_data.get("evaluation_run_id", eval_data.get("evaluation_id", ""))),
            )
            transfer_request = {
                "evaluation_run_id": str(eval_run_id),
                "results": eval_data.get("results", []),
                "aggregate_metrics": eval_data.get("metric_scores", {}),
            }
            with st.spinner("M3로 전달 중..."):
                transfer_result = m2_client.transfer_to_m3(transfer_request)
            st.success("M3 전달 완료!")
        except ApiClientError as e:
            st.error(f"M3 전달 실패: {e.message}")
