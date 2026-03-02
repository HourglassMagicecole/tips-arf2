"""메인 대시보드 Streamlit 페이지.

Story 5.1: 파이프라인 실행 트리거, 상태 모니터링, 최근 실행 목록.
- 실험 선택 + 파이프라인 트리거 버튼
- 실행 중 파이프라인 상태 표시 (M1/M2/M3 진행률)
- 최근 파이프라인 실행 목록

fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
"""

import time

import streamlit as st

from frontend.api_client import ApiClientError, PipelineApiClient

st.set_page_config(page_title="파이프라인 대시보드", layout="wide")
st.title("파이프라인 대시보드")

# API 클라이언트 초기화
pipeline_client = PipelineApiClient()

# ==============================================================================
# session_state 초기화 (AI-P1: pipeline_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "pipeline_experiment_id": "",
    "pipeline_run_id": None,
    "pipeline_status": None,
    "pipeline_auto_refresh": False,
}
for key, default in _SESSION_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ==============================================================================
# 파이프라인 트리거 섹션
# ==============================================================================
st.header("파이프라인 실행")

col1, col2 = st.columns([3, 1])

with col1:
    experiment_id = st.text_input(
        "실험 ID (experiment_id)",
        value=st.session_state["pipeline_experiment_id"],
        key="pipeline_exp_input",
    )

with col2:
    st.write("")  # 정렬용
    st.write("")
    trigger_btn = st.button("파이프라인 실행", type="primary")

if trigger_btn and experiment_id:
    try:
        result = pipeline_client.trigger_pipeline(experiment_id=experiment_id)
        data = result.get("data", {})
        st.session_state["pipeline_run_id"] = data.get("pipeline_run_id")
        st.session_state["pipeline_experiment_id"] = experiment_id
        st.session_state["pipeline_auto_refresh"] = True
        st.success(f"파이프라인 트리거 성공: {data.get('pipeline_run_id')} " f"(상태: {data.get('status')})")
    except ApiClientError as e:
        st.error(f"파이프라인 트리거 실패: {e.message}")
elif trigger_btn and not experiment_id:
    st.warning("실험 ID를 입력하세요.")

# ==============================================================================
# 파이프라인 상태 모니터링 섹션
# ==============================================================================
st.header("실행 상태")

run_id = st.session_state.get("pipeline_run_id")
if run_id:
    try:
        status_result = pipeline_client.get_pipeline_status(run_id)
        status_data = status_result.get("data", {})

        # 상태 표시
        col_s1, col_s2, col_s3 = st.columns(3)
        with col_s1:
            st.metric("상태", status_data.get("status", "unknown"))
        with col_s2:
            st.metric("현재 단계", status_data.get("current_stage", "-"))
        with col_s3:
            started = status_data.get("started_at", "-")
            st.metric("시작 시간", str(started)[:19] if started else "-")

        # 진행률 바
        st.subheader("모듈별 진행률")
        m1_prog = status_data.get("m1_progress", 0) or 0
        m2_prog = status_data.get("m2_progress", 0) or 0
        m3_prog = status_data.get("m3_progress", 0) or 0

        col_p1, col_p2, col_p3 = st.columns(3)
        with col_p1:
            st.write(f"M1: {m1_prog}%")
            st.progress(m1_prog / 100)
        with col_p2:
            st.write(f"M2: {m2_prog}%")
            st.progress(m2_prog / 100)
        with col_p3:
            st.write(f"M3: {m3_prog}%")
            st.progress(m3_prog / 100)

        # 에러 메시지
        if status_data.get("error_message"):
            st.error(f"에러: {status_data['error_message']}")

        # 재실행 버튼 (status="failed"이고 is_retryable=True일 때만 표시)
        if status_data.get("is_retryable"):
            failed_stage = status_data.get("failed_stage", "?")
            retry_btn = st.button(
                f"{failed_stage.upper()}부터 재실행",
                type="primary",
                key="pipeline_retry_btn",
            )
            if retry_btn:
                try:
                    retry_result = pipeline_client.retry_pipeline(run_id)
                    retry_data = retry_result.get("data", {})
                    new_run_id = retry_data.get("new_pipeline_run_id")
                    st.session_state["pipeline_run_id"] = new_run_id
                    st.session_state["pipeline_auto_refresh"] = True
                    st.success(
                        f"재실행 트리거 성공: {new_run_id} "
                        f"({retry_data.get('retry_from_stage', '?')}부터)"
                    )
                    st.rerun()
                except ApiClientError as e:
                    st.error(f"재실행 실패: {e.message}")

        # 자동 새로고침
        if st.session_state.get("pipeline_auto_refresh") and status_data.get("status") == "running":
            time.sleep(5)
            st.rerun()
        elif status_data.get("status") in ("completed", "failed"):
            st.session_state["pipeline_auto_refresh"] = False

    except ApiClientError as e:
        st.error(f"상태 조회 실패: {e.message}")
else:
    st.info("파이프라인을 실행하면 여기에 상태가 표시됩니다.")

# ==============================================================================
# 최근 실행 목록 섹션
# ==============================================================================
st.header("최근 실행 목록")

try:
    runs_result = pipeline_client.list_pipeline_runs(limit=10)
    runs_data = runs_result.get("data", [])

    if runs_data:
        for run in runs_data:
            with st.expander(f"[{run.get('status', '?')}] {run.get('pipeline_run_id', '?')[:8]}..."):
                st.write(f"**실험 ID:** {run.get('experiment_id', '-')}")
                st.write(f"**상태:** {run.get('status', '-')}")
                st.write(f"**현재 단계:** {run.get('current_stage', '-')}")
                st.write(
                    f"**진행률:** M1={run.get('m1_progress', 0)}% / "
                    f"M2={run.get('m2_progress', 0)}% / "
                    f"M3={run.get('m3_progress', 0)}%"
                )
                if run.get("error_message"):
                    st.error(run["error_message"])
    else:
        st.info("아직 파이프라인 실행 기록이 없습니다.")
except ApiClientError as e:
    st.warning(f"실행 목록 조회 실패: {e.message}")
