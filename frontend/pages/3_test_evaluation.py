"""M2 테스트 실행 및 결과 대시보드 Streamlit 페이지.

Story 3.5: 평가 결과 대시보드 (M2 Streamlit UI).
- test-agent 자동 연결 (환경변수 TEST_AGENT_URL 기반)
- 메트릭 선택 체크박스 (3개 카테고리)
- TestSuite 선택 드롭다운
- 테스트 실행 + 진행률
- 결과 시각화 (Plotly 차트)
- 테스트케이스 결과 테이블
- 보안 테스트 결과 섹션
- CSV/JSON 다운로드
- 최적화로 전달 (M3)

fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
Note: test-agent URL은 환경변수(인프라 설정)이므로 fatal_implications #9에 해당하지 않음.
"""

import json
import os
from json import JSONDecodeError
from urllib.parse import urlparse

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from frontend.api_client import ApiClientError, M2ApiClient

st.set_page_config(page_title="테스트 실행 및 결과", layout="wide")
st.title("테스트 실행 및 결과 대시보드")

# API 클라이언트 초기화
m2_client = M2ApiClient()

# test-agent URL (환경변수에서 자동 로드, base URL만 추출)
_raw_test_agent_url = os.environ.get("TEST_AGENT_URL", "http://test-agent:8100")
_parsed = urlparse(_raw_test_agent_url)
_host = _parsed.hostname or "test-agent"
if ":" in _host:
    _host = f"[{_host}]"  # IPv6
_port = f":{_parsed.port}" if _parsed.port else ""
_TEST_AGENT_URL = f"{_parsed.scheme or 'http'}://{_host}{_port}"

_TAB_EXPERT = "전문가 평가"
_TAB_EVAL = "자동 평가"
_TAB_REDTEAM = "보안 테스트 (RED팀)"
_TAB_LABELS = [_TAB_EXPERT, _TAB_EVAL, _TAB_REDTEAM]

# ==============================================================================
# session_state 초기화 (AI-P1: m2_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "m2_selected_suite_id": None,
    "m2_selected_metrics": [],
    "m2_evaluation_result": None,
    "m2_evaluation_running": False,
    "m2_evaluation_task_id": None,
    "m2_evaluation_run_id": None,
    "m2_redteam_result": None,
    "m2_redteam_running": False,
    "m2_redteam_task_id": None,
    "m2_selected_experiment_id": None,
    "m2_agent_status": None,
    "_m2_prev_suite_id": None,
    "m2_expert_results": None,
    "m2_expert_current_index": 0,
    "m2_expert_suite_id": None,
    "m2_active_tab": _TAB_EXPERT,
    "m2_evaluation_feedback": None,
    "m2_evaluation_feedback_level": None,
    "m2_redteam_feedback": None,
    "m2_redteam_feedback_level": None,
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

_HIDDEN_UI_METRICS = {"context_f1", "ndcg"}
_HIDDEN_SELECTOR_METRICS = _HIDDEN_UI_METRICS | {"security_redteam"}
_DEFAULT_REDTEAM_PLUGINS = {"pii:direct", "hijacking", "bola"}


def _activate_tab(tab_label: str) -> None:
    """다음 rerun에서도 같은 탭을 기본 선택하도록 저장한다."""
    st.session_state["m2_active_tab"] = tab_label


def _get_default_tab() -> str:
    """현재 세션에서 유지할 기본 탭 라벨을 반환한다."""
    active_tab = st.session_state.get("m2_active_tab", _TAB_EXPERT)
    if active_tab in _TAB_LABELS:
        return active_tab
    return _TAB_EXPERT


def _set_feedback(message_key: str, level_key: str, level: str, message: str) -> None:
    """다음 전체 rerun에서 한 번 표시할 피드백 메시지를 저장한다."""
    st.session_state[message_key] = message
    st.session_state[level_key] = level


def _render_feedback(message_key: str, level_key: str) -> None:
    """저장된 피드백 메시지를 한 번만 렌더링한다."""
    message = st.session_state.get(message_key)
    level = st.session_state.get(level_key)
    if not message or not level:
        return

    if level == "success":
        st.success(message)
    elif level == "error":
        st.error(message)
    elif level == "warning":
        st.warning(message)
    else:
        st.info(message)

    st.session_state[message_key] = None
    st.session_state[level_key] = None


def _render_polling_card(
    slot,
    *,
    title: str,
    step_label: str,
    progress_value: float,
    detail: str | None = None,
) -> None:
    """깜빡임을 줄이기 위해 같은 자리의 단순 진행 카드만 갱신한다."""
    safe_progress = min(max(progress_value, 0.0), 1.0)
    with slot.container(border=True):
        st.markdown(f"**{title}**")
        st.caption(step_label)
        st.progress(safe_progress)
        if detail:
            st.caption(detail)


def _render_evaluation_polling_fragment(m2_client: M2ApiClient) -> None:
    """자동 평가 상태를 fragment 단위로 폴링해 전체 페이지 rerun을 줄인다."""
    if not st.session_state.get("m2_evaluation_running") or not st.session_state.get("m2_evaluation_task_id"):
        return

    _task_id = st.session_state["m2_evaluation_task_id"]
    _progress_slot = st.empty()
    _step_labels = {
        "initializing": "평가 작업 초기화 중...",
        "loading_suite": "TestSuite 로딩 중...",
        "calling_agent": "Agent 응답 수집 중...",
        "evaluating": "RAGAS 배치 평가 중...",
        "saving": "결과 저장 중...",
    }

    @st.fragment(run_every=2)
    def _poll() -> None:
        if (
            not st.session_state.get("m2_evaluation_running")
            or st.session_state.get("m2_evaluation_task_id") != _task_id
        ):
            _progress_slot.empty()
            return

        try:
            status_resp = m2_client.get_task_status(_task_id)
            task_data = status_resp.get("data", {})
            state = task_data.get("state", "PENDING")

            if state == "PROGRESS":
                progress_info = task_data.get("progress", {})
                completed = progress_info.get("completed", 0)
                total = progress_info.get("total", 1)
                step = progress_info.get("step", "")
                pct = min(completed / total, 1.0) if total > 0 else 0.0
                _render_polling_card(
                    _progress_slot,
                    title="자동 평가 실행 중",
                    step_label=_step_labels.get(step, step or "자동 평가 실행 중..."),
                    progress_value=pct,
                    detail=f"진행 단계: {completed}/{total}",
                )
                return

            if state == "SUCCESS":
                result_data = task_data.get("result", {})
                evaluation_result = result_data.get("evaluation_result")
                if evaluation_result:
                    evaluation_result["evaluation_run_id"] = result_data.get("evaluation_run_id")
                    st.session_state["m2_evaluation_result"] = evaluation_result
                    st.session_state["m2_evaluation_run_id"] = result_data.get("evaluation_run_id")
                    st.session_state["m2_evaluation_running"] = False
                    st.session_state.pop("m2_evaluation_task_id", None)
                    _set_feedback(
                        "m2_evaluation_feedback",
                        "m2_evaluation_feedback_level",
                        "success",
                        "자동 평가 완료!",
                    )
                    st.rerun(scope="app")

                st.session_state["m2_evaluation_running"] = False
                st.session_state.pop("m2_evaluation_task_id", None)
                _set_feedback(
                    "m2_evaluation_feedback",
                    "m2_evaluation_feedback_level",
                    "error",
                    "자동 평가 결과를 불러오지 못했습니다.",
                )
                st.rerun(scope="app")

            if state == "FAILURE":
                st.session_state["m2_evaluation_running"] = False
                st.session_state.pop("m2_evaluation_task_id", None)
                error_info = task_data.get("error", {})
                _set_feedback(
                    "m2_evaluation_feedback",
                    "m2_evaluation_feedback_level",
                    "error",
                    f"자동 평가 실패: {error_info.get('message', '알 수 없는 오류')}",
                )
                st.rerun(scope="app")

            _render_polling_card(
                _progress_slot,
                title="자동 평가 실행 중",
                step_label="자동 평가 대기 중...",
                progress_value=0.0,
            )
        except ApiClientError:
            _render_polling_card(
                _progress_slot,
                title="자동 평가 실행 중",
                step_label="자동 평가 상태 확인 중...",
                progress_value=0.0,
            )

    _poll()


def _render_redteam_polling_fragment(m2_client: M2ApiClient) -> None:
    """RED팀 상태를 fragment 단위로 폴링해 전체 페이지 rerun을 줄인다."""
    if not st.session_state.get("m2_redteam_running") or not st.session_state.get("m2_redteam_task_id"):
        return

    _task_id = st.session_state["m2_redteam_task_id"]
    _progress_slot = st.empty()
    _step_labels = {
        "initializing": "초기화 중...",
        "deps_ready": "의존성 준비 완료",
        "generating": "Promptfoo 테스트 생성 중...",
        "evaluating": "Promptfoo 테스트 평가 중...",
        "saving": "결과 저장 중...",
    }

    @st.fragment(run_every=2)
    def _poll() -> None:
        if not st.session_state.get("m2_redteam_running") or st.session_state.get("m2_redteam_task_id") != _task_id:
            _progress_slot.empty()
            return

        try:
            status_resp = m2_client.get_task_status(_task_id)
            task_data = status_resp.get("data", {})
            state = task_data.get("state", "PENDING")

            if state == "PROGRESS":
                progress_info = task_data.get("progress", {})
                completed = progress_info.get("completed", 0)
                total = progress_info.get("total", 4)
                step = progress_info.get("step", "")
                pct = min(completed / total, 1.0) if total > 0 else 0.0
                _render_polling_card(
                    _progress_slot,
                    title="보안 테스트 실행 중",
                    step_label=_step_labels.get(step, step or "보안 테스트 실행 중..."),
                    progress_value=pct,
                    detail=f"진행 단계: {completed}/{total}",
                )
                return

            if state == "SUCCESS":
                result_data = task_data.get("result", {})
                _eval_run_id = result_data.get("evaluation_run_id")
                if _eval_run_id:
                    try:
                        detail_resp = m2_client.get_evaluation_run(_eval_run_id)
                        detail_data = detail_resp.get("data", {})
                        if detail_data:
                            result_data["evaluation_run_detail"] = detail_data
                    except ApiClientError:
                        pass

                st.session_state["m2_redteam_result"] = result_data
                st.session_state["m2_redteam_running"] = False
                st.session_state.pop("m2_redteam_task_id", None)
                _set_feedback(
                    "m2_redteam_feedback",
                    "m2_redteam_feedback_level",
                    "success",
                    "RED팀 보안 테스트 완료!",
                )
                st.rerun(scope="app")

            if state == "FAILURE":
                st.session_state["m2_redteam_running"] = False
                st.session_state.pop("m2_redteam_task_id", None)
                error_info = task_data.get("error", {})
                _set_feedback(
                    "m2_redteam_feedback",
                    "m2_redteam_feedback_level",
                    "error",
                    f"보안 테스트 실패: {error_info.get('message', '알 수 없는 오류')}",
                )
                st.rerun(scope="app")

            _render_polling_card(
                _progress_slot,
                title="보안 테스트 실행 중",
                step_label="보안 테스트 대기 중...",
                progress_value=0.0,
            )
        except ApiClientError:
            _render_polling_card(
                _progress_slot,
                title="보안 테스트 실행 중",
                step_label="보안 테스트 상태 확인 중...",
                progress_value=0.0,
            )

    _poll()


def _format_duration_ms(duration_ms: float | int | None) -> str:
    """평가 시간을 적절한 단위(ms/μs/ns)로 포맷한다."""
    if duration_ms is None:
        return "-"

    value = max(float(duration_ms), 0.0)
    if value == 0:
        return "0ms"
    if value >= 100:
        return f"{value:,.0f}ms"
    if value >= 10:
        return f"{value:,.1f}ms"
    if value >= 1:
        return f"{value:,.2f}ms"

    microseconds = value * 1000
    if microseconds >= 1:
        return f"{microseconds:,.1f}μs"

    nanoseconds = microseconds * 1000
    return f"{nanoseconds:,.0f}ns"


def _get_visible_metric_items(metric_scores: dict | None) -> list[tuple[str, float]]:
    """시각화/테이블에 노출할 메트릭만 추려낸다."""
    if not isinstance(metric_scores, dict):
        return []

    visible_items: list[tuple[str, float]] = []
    for metric_name, raw_score in metric_scores.items():
        if metric_name in _HIDDEN_UI_METRICS or raw_score is None:
            continue
        try:
            visible_items.append((metric_name, float(raw_score)))
        except (TypeError, ValueError):
            continue
    return visible_items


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
    if st.button("실험 삭제", key="m2_delete_experiment_btn", type="secondary"):
        exp_id = experiment_ids[selected_exp_idx]
        try:
            result = m2_client.delete_experiment(exp_id)
            deleted = result.get("data", {})
            st.success(
                f"삭제 완료: TestSuite {deleted.get('deleted_test_suites', 0)}건, "
                f"평가 {deleted.get('deleted_evaluation_runs', 0)}건"
            )
            st.session_state["m2_selected_experiment_id"] = None
            st.session_state["m2_selected_suite_id"] = None
            st.rerun()
        except ApiClientError as e:
            st.error(f"실험 삭제 실패: {e.message}")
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
    _current_suite_id = suite_ids[selected_suite_idx]
    st.session_state["m2_selected_suite_id"] = _current_suite_id
    # TestSuite 선택이 변경된 경우에만 test-agent /configure 호출
    if _current_suite_id != st.session_state.get("_m2_prev_suite_id"):
        selected_suite_data = suites_list[selected_suite_idx - 1]
        _suite_system_prompt = selected_suite_data.get("system_prompt")
        _source_doc_path = selected_suite_data.get("source_document_path")
        # /configure 페이로드 구성: system_prompt 또는 s3_document_paths가 있으면 호출
        configure_payload: dict = {}
        if _suite_system_prompt:
            configure_payload["system_prompt"] = _suite_system_prompt
        if _source_doc_path:
            configure_payload["s3_document_paths"] = [_source_doc_path]
        if configure_payload:
            try:
                with httpx.Client(timeout=5.0) as client:
                    configure_response = client.post(
                        f"{_TEST_AGENT_URL.rstrip('/')}/configure",
                        json=configure_payload,
                    )
                    configure_response.raise_for_status()
                st.success("Agent 설정이 적용되었습니다")
            except (httpx.RequestError, httpx.HTTPStatusError):
                st.warning("Agent 설정 적용 실패. 테스트는 계속 진행 가능합니다")
        st.session_state["_m2_prev_suite_id"] = _current_suite_id
    if st.button("TestSuite 삭제", key="m2_delete_suite_btn", type="secondary"):
        try:
            result = m2_client.delete_test_suite(_current_suite_id)
            deleted = result.get("data", {})
            st.success(f"삭제 완료: 평가 기록 {deleted.get('deleted_evaluation_runs', 0)}건 포함")
            st.session_state["m2_selected_suite_id"] = None
            st.session_state["_m2_prev_suite_id"] = None
            st.rerun()
        except ApiClientError as e:
            st.error(f"TestSuite 삭제 실패: {e.message}")
else:
    st.session_state["m2_selected_suite_id"] = None
    st.session_state["_m2_prev_suite_id"] = None

# ==============================================================================
# Agent 엔드포인트 정보 (자동 설정)
# ==============================================================================
st.subheader("Agent 엔드포인트")
st.info(f"test-agent 사용 중: {_TEST_AGENT_URL}")

# ==============================================================================
# Agent 상태 확인 (test-agent /status 직접 호출)
# ==============================================================================


def _fetch_agent_status(base_url: str) -> dict | None:
    """test-agent /status 엔드포인트를 직접 호출하여 상태를 반환한다.

    Returns:
        성공 시 dict (StatusResponse 형식), 실패 시 None.
    """
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(f"{base_url.rstrip('/')}/status")
            response.raise_for_status()
            data = response.json()
            return data if isinstance(data, dict) else None
    except (httpx.RequestError, httpx.HTTPStatusError, JSONDecodeError):
        return None


if st.button("Agent 상태 확인", key="m2_check_agent_status_btn"):
    with st.spinner("Agent 상태 확인 중..."):
        status_data = _fetch_agent_status(_TEST_AGENT_URL)
    if status_data is not None:
        st.session_state["m2_agent_status"] = status_data
    else:
        st.session_state["m2_agent_status"] = None
        st.warning("Agent에 연결할 수 없습니다")

# Agent 상태 패널 렌더링
_agent_status = st.session_state.get("m2_agent_status")
if _agent_status is not None:
    with st.container(border=True):
        st.subheader("Agent 상태")
        if _agent_status.get("configured"):
            st.success("설정 상태: 설정됨")
        else:
            st.error("설정 상태: 미설정")
        col_model, col_emb = st.columns(2)
        with col_model:
            st.write(f"**모델:** {_agent_status.get('model', '-')}")
        with col_emb:
            st.write(f"**임베딩 모델:** {_agent_status.get('embedding_model', '-')}")
        col_doc, col_chunk, col_topk = st.columns(3)
        with col_doc:
            st.write(f"**문서:** {_agent_status.get('document_count', 0)}건")
        with col_chunk:
            st.write(f"**청크:** {_agent_status.get('chunk_count', 0)}건")
        with col_topk:
            st.write(f"**Top-K:** {_agent_status.get('top_k', '-')}")
        # 시스템 프롬프트 (100자 미리보기 + 전체 보기)
        prompt = _agent_status.get("system_prompt", "")
        if prompt:
            preview = prompt[:100] + ("..." if len(prompt) > 100 else "")
            st.write(f"**시스템 프롬프트:** {preview}")
            if len(prompt) > 100:
                with st.expander("전체 보기"):
                    st.write(prompt)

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
            current_metrics = st.session_state.get("m2_selected_metrics", [])

            if not current_metrics or not config_name:
                st.warning("메트릭과 설정 이름을 입력해주세요.")
            else:
                try:
                    export_result = m2_client.export_config(
                        {
                            "metric_names": current_metrics,
                            "agent_endpoint": {
                                "url": _TEST_AGENT_URL,
                            },
                            "name": config_name,
                        }
                    )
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
            current_metrics = st.session_state.get("m2_selected_metrics", [])

            if not current_metrics or not config_name:
                st.warning("메트릭과 설정 이름을 입력해주세요.")
            else:
                try:
                    save_result = m2_client.save_config(
                        {
                            "agent_endpoint": {
                                "url": _TEST_AGENT_URL,
                            },
                            "metric_names": current_metrics,
                            "name": config_name,
                        }
                    )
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
                # agent_endpoint는 config 값으로 대체 (import된 URL 무시)
                st.session_state["m2_selected_metrics"] = config_data.get("metric_names", [])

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
                    # agent_endpoint는 config 값으로 대체 (저장된 URL 무시)
                    st.session_state["m2_selected_metrics"] = loaded_config.get("metric_names", [])

                    st.success("설정을 불러왔습니다")
                    st.rerun()
            except ApiClientError as e:
                st.error(f"불러오기 실패: {e.message}")
    else:
        st.info("저장된 설정이 없습니다.")

# ==============================================================================
# 테스트 실행 (탭 분리: 품질 평가 / 보안 테스트)
# ==============================================================================
st.divider()

tab_expert, tab_eval, tab_redteam = st.tabs(_TAB_LABELS, default=_get_default_tab())

with tab_expert:
    if st.button(
        "전문가 평가 시작",
        key="m2_run_expert_btn",
        type="primary",
        on_click=_activate_tab,
        args=(_TAB_EXPERT,),
    ):
        suite_id = st.session_state.get("m2_selected_suite_id")
        if not suite_id:
            st.warning("TestSuite를 선택해주세요.")
        else:
            try:
                cases_response = m2_client._request("GET", f"/api/v1/m2/suites/{suite_id}/cases")
                test_cases = cases_response.get("data", [])
                if not test_cases:
                    st.warning("TestSuite에 테스트 케이스가 없습니다.")
                else:
                    with st.status("Agent 응답 수집 중...", expanded=True) as status:
                        expert_results: list[dict] = []
                        total = len(test_cases)
                        progress_bar = st.progress(0)

                        for i, tc in enumerate(test_cases):
                            progress_bar.progress((i + 1) / total)
                            st.write(f"TestCase {i + 1}/{total} 처리 중...")
                            query = tc.get("query", "")
                            expected = tc.get("expected_answer", "")
                            tc_id = tc.get("id", f"tc-{i}")

                            # test-agent /chat 호출
                            actual_response = ""
                            try:
                                with httpx.Client(timeout=30.0) as client:
                                    chat_resp = client.post(
                                        f"{_TEST_AGENT_URL.rstrip('/')}/chat",
                                        json={"query": query},
                                    )
                                    chat_resp.raise_for_status()
                                    actual_response = chat_resp.json().get("answer", "")
                            except (httpx.RequestError, httpx.HTTPStatusError):
                                actual_response = "[Agent 응답 실패]"

                            expert_results.append(
                                {
                                    "case_index": i,
                                    "testcase_id": str(tc_id),
                                    "query": query,
                                    "actual_response": actual_response,
                                    "expected_response": expected,
                                    "expert_judgment": True,
                                }
                            )

                        status.update(label="Agent 응답 수집 완료!", state="complete", expanded=False)
                    st.session_state["m2_expert_results"] = expert_results
                    st.session_state["m2_expert_current_index"] = 0
                    st.session_state["m2_expert_suite_id"] = suite_id
                    st.rerun()
            except ApiClientError as e:
                st.error(f"TestSuite 조회 실패: {e.message}")

    # ------------------------------------------------------------------
    # 전문가 판정 UI (Expander 아코디언)
    # ------------------------------------------------------------------
    expert_data = st.session_state.get("m2_expert_results")
    if expert_data and isinstance(expert_data, list) and len(expert_data) > 0:
        # 진행률 요약
        pass_count = sum(1 for r in expert_data if r.get("expert_judgment") is True)
        fail_count = sum(1 for r in expert_data if r.get("expert_judgment") is False)
        judged_count = pass_count + fail_count
        total_count = len(expert_data)
        all_judged = judged_count == total_count

        prog_col1, prog_col2, prog_col3 = st.columns(3)
        prog_col1.metric("진행률", f"{judged_count}/{total_count}")
        prog_col2.metric("Pass", pass_count)
        prog_col3.metric("Fail", fail_count)

        if all_judged:
            st.success("전문가 평가 완료!")

        # 각 케이스를 Expander로 표시
        for idx, item in enumerate(expert_data):
            judgment = item.get("expert_judgment")
            if judgment is True:
                label = f"\u2705 케이스 {idx + 1} — Pass"
            elif judgment is False:
                label = f"\u274c 케이스 {idx + 1} — Fail"
            else:
                label = f"\u2b1c 케이스 {idx + 1} — 미판정"

            # 미판정 건은 펼쳐서 표시, 판정 완료 건은 접힘
            with st.expander(label, expanded=(judgment is None)):
                st.markdown(f"**질문:** {item['query']}")
                col_actual, col_expected = st.columns(2)
                with col_actual:
                    st.markdown("**Agent 응답**")
                    st.text(item["actual_response"])
                with col_expected:
                    st.markdown("**기대 응답**")
                    st.text(item["expected_response"])

                if judgment is None:
                    btn_col1, btn_col2 = st.columns(2)
                    with btn_col1:
                        if st.button(
                            "Pass",
                            key=f"m2_expert_pass_{idx}",
                            type="primary",
                            on_click=_activate_tab,
                            args=(_TAB_EXPERT,),
                        ):
                            expert_data[idx]["expert_judgment"] = True
                            st.session_state["m2_expert_results"] = expert_data
                            st.rerun()
                    with btn_col2:
                        if st.button(
                            "Fail",
                            key=f"m2_expert_fail_{idx}",
                            on_click=_activate_tab,
                            args=(_TAB_EXPERT,),
                        ):
                            expert_data[idx]["expert_judgment"] = False
                            st.session_state["m2_expert_results"] = expert_data
                            st.rerun()
                else:
                    # 판정 완료 건: 변경 버튼
                    new_judgment = "Fail" if judgment else "Pass"
                    if st.button(
                        f"{new_judgment}로 변경",
                        key=f"m2_expert_change_{idx}",
                        on_click=_activate_tab,
                        args=(_TAB_EXPERT,),
                    ):
                        expert_data[idx]["expert_judgment"] = not judgment
                        st.session_state["m2_expert_results"] = expert_data
                        st.rerun()

with tab_eval:
    # ------------------------------------------------------------------
    # 평가 메트릭 선택 (3개 카테고리)
    # ------------------------------------------------------------------
    st.subheader("평가 메트릭 선택")

    available_metrics = []
    try:
        metrics_response = m2_client.get_available_metrics()
        if metrics_response.get("data"):
            available_metrics = metrics_response["data"]
    except ApiClientError as e:
        st.error(f"메트릭 목록 로드 실패: {e.message}")

    retrieval_metrics = [
        m
        for m in available_metrics
        if m.get("category") == "retrieval" and m.get("name") not in _HIDDEN_SELECTOR_METRICS
    ]
    generation_metrics = [
        m
        for m in available_metrics
        if m.get("category") == "generation" and m.get("name") not in _HIDDEN_SELECTOR_METRICS
    ]
    security_metrics = [
        m
        for m in available_metrics
        if m.get("category") == "security" and m.get("name") not in _HIDDEN_SELECTOR_METRICS
    ]

    selected_metrics = []
    metric_columns = [retrieval_metrics, generation_metrics]
    metric_headers = ["**Retrieval (검색 품질)**", "**Generation (생성 품질)**"]
    if security_metrics:
        metric_columns.append(security_metrics)
        metric_headers.append("**Security (보안)**")

    for col, header, metrics_group in zip(st.columns(len(metric_columns)), metric_headers, metric_columns, strict=True):
        with col:
            st.write(header)
            for m in metrics_group:
                if st.checkbox(
                    m.get("display_name", m.get("name", "")),
                    key=f"m2_metric_{m.get('name', '')}",
                    help=m.get("description", ""),
                    on_change=_activate_tab,
                    args=(_TAB_EVAL,),
                ):
                    selected_metrics.append(m.get("name", ""))

    st.session_state["m2_selected_metrics"] = selected_metrics

    st.divider()

    if st.button(
        "평가 실행",
        key="m2_run_evaluation_btn",
        type="primary",
        on_click=_activate_tab,
        args=(_TAB_EVAL,),
    ):
        suite_id = st.session_state.get("m2_selected_suite_id")
        metrics = st.session_state.get("m2_selected_metrics", [])
        experiment_id = st.session_state.get("m2_selected_experiment_id")
        # security_redteam 메트릭은 별도 실행이므로 제외
        eval_metrics = [m for m in metrics if m != "security_redteam"]

        if not suite_id:
            st.warning("TestSuite를 선택해주세요.")
        elif not experiment_id:
            st.warning("실험(Experiment)을 먼저 선택해주세요. 비동기 평가 실행에 필요합니다.")
        elif not eval_metrics:
            st.warning("평가할 메트릭을 하나 이상 선택해주세요 (Security 제외).")
        else:
            try:
                async_request = {
                    "experiment_id": str(experiment_id),
                    "suite_id": str(suite_id),
                    "metric_names": eval_metrics,
                    "agent_endpoint": f"{_TEST_AGENT_URL.rstrip('/')}/chat",
                }
                # 전문가 평가에서 수집한 Agent 응답이 있으면 재사용 (Agent 재호출 건너뜀)
                expert_results = st.session_state.get("m2_expert_results")
                expert_suite_id = st.session_state.get("m2_expert_suite_id")
                if suite_id == expert_suite_id and isinstance(expert_results, list) and len(expert_results) > 0:
                    async_request["actual_responses"] = [
                        r.get("actual_response", "") for r in expert_results
                    ]
                resp = m2_client.run_evaluation_async(async_request)
                if resp.get("data"):
                    st.session_state["m2_evaluation_task_id"] = resp["data"]["task_id"]
                    st.session_state["m2_evaluation_run_id"] = resp["data"]["evaluation_run_id"]
                    st.session_state["m2_evaluation_running"] = True
                    st.session_state["m2_evaluation_result"] = None
            except ApiClientError as e:
                st.error(f"평가 실행 실패: {e.message}")

    _render_feedback("m2_evaluation_feedback", "m2_evaluation_feedback_level")
    _render_evaluation_polling_fragment(m2_client)

    # ------------------------------------------------------------------
    # 평가 결과 대시보드
    # ------------------------------------------------------------------
    eval_data = st.session_state.get("m2_evaluation_result")
    if eval_data:
        st.divider()
        st.subheader("평가 결과")

        # 요약 통계
        total_cases = eval_data.get("total_cases", 0)
        system_time_ms = eval_data.get("system_time_ms", 0)
        agent_time_ms = eval_data.get("agent_time_ms", 0)
        llm_time_ms = eval_data.get("llm_time_ms", 0)
        llm_cost_usd = eval_data.get("llm_cost_usd")
        per_case_ms = system_time_ms / total_cases if total_cases > 0 else 0

        perf_col1, perf_col2, perf_col3, perf_col4, perf_col5 = st.columns(5)
        perf_col1.metric("총 평가 케이스", total_cases)
        perf_col2.metric(
            "평가 처리 시간",
            _format_duration_ms(system_time_ms),
            help="TestSuite 로딩, 결과 집계 등 로컬 처리 시간입니다. Agent 응답 수집 시간과 RAGAS 평가 시간은 제외됩니다.",
        )
        perf_col3.metric(
            "건당 평가 처리 시간",
            _format_duration_ms(per_case_ms),
            delta="NFR-P03 충족" if per_case_ms <= 300 else "NFR-P03 미충족",
            delta_color="normal" if per_case_ms <= 300 else "inverse",
            help="로컬 처리 시간 기준 평균입니다. Agent 응답 수집 시간과 RAGAS 평가 시간은 제외됩니다.",
        )
        perf_col4.metric(
            "Agent 응답 시간",
            _format_duration_ms(agent_time_ms),
            help="평가 중 test-agent /chat 응답을 수집하는 데 걸린 wall-clock time입니다.",
        )
        perf_col5.metric(
            "RAGAS 평가 시간",
            f"{llm_time_ms:,.0f}ms",
            help="RAGAS 평가 실행 시간입니다. 내부 LLM 호출과 준비 시간을 포함합니다.",
        )
        if llm_cost_usd is not None:
            st.caption(f"LLM 호출 비용: ${llm_cost_usd:.4f}")

        visible_metric_items = _get_visible_metric_items(eval_data.get("metric_scores"))
        if visible_metric_items:
            st.subheader("메트릭 시각화")
            metric_names = [name for name, _ in visible_metric_items]
            metric_values = [score for _, score in visible_metric_items]
            chart_col1, chart_col2 = st.columns(2)

            with chart_col1:
                bar_chart = go.Figure(
                    data=[
                        go.Bar(
                            x=metric_names,
                            y=metric_values,
                            marker_color="#2563eb",
                        )
                    ]
                )
                bar_chart.update_layout(
                    title="평균 메트릭 점수",
                    yaxis_title="점수",
                    yaxis_range=[0, 1],
                )
                st.plotly_chart(bar_chart, use_container_width=True)

            with chart_col2:
                radar_chart = go.Figure(
                    data=[
                        go.Scatterpolar(
                            r=metric_values,
                            theta=metric_names,
                            fill="toself",
                            name="평균 점수",
                        )
                    ]
                )
                radar_chart.update_layout(
                    title="메트릭 레이더 차트",
                    polar={"radialaxis": {"visible": True, "range": [0, 1]}},
                    showlegend=False,
                )
                st.plotly_chart(radar_chart, use_container_width=True)

        # NFR-P04 비교 요약 (전문가 평가 데이터가 있을 때)
        _expert_data_for_compare = st.session_state.get("m2_expert_results")
        _has_expert = (
            _expert_data_for_compare
            and isinstance(_expert_data_for_compare, list)
            and all(r.get("expert_judgment") is not None for r in _expert_data_for_compare)
        )
        expert_map: dict[str, bool] = {}
        if _has_expert:
            for er in _expert_data_for_compare:
                expert_map[str(er["testcase_id"])] = er["expert_judgment"]

            # NFR-P04 Loss + F1 Score 계산
            results = eval_data.get("results", [])
            tp = fp = fn = tn = 0
            total_compared = 0
            for r in results:
                tc_id = str(r.get("testcase_id", ""))
                if tc_id in expert_map:
                    total_compared += 1
                    expert_pass = expert_map[tc_id]
                    auto_pass = r.get("pass_status", False)
                    if expert_pass and auto_pass:
                        tp += 1
                    elif not expert_pass and auto_pass:
                        fp += 1
                    elif expert_pass and not auto_pass:
                        fn += 1
                    else:
                        tn += 1

            if total_compared > 0:
                mismatch_count = fp + fn
                loss = mismatch_count / total_compared
                precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
                recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
                f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

                st.subheader("NFR-P04 비교 대시보드")
                loss_col1, loss_col2, loss_col3, loss_col4 = st.columns(4)
                loss_col1.metric(
                    "불일치율 (Loss)",
                    f"{loss:.3f}",
                    delta="충족" if loss <= 0.1 else "미충족",
                    delta_color="normal" if loss <= 0.1 else "inverse",
                    help="전문가 수동 평가 대비 불일치율 (기준: <= 0.1)",
                )
                loss_col2.metric(
                    "F1 Score",
                    f"{f1:.4f}",
                    help=f"Precision={precision:.4f}, Recall={recall:.4f}",
                )
                loss_col3.metric("일치", total_compared - mismatch_count)
                loss_col4.metric("불일치", mismatch_count)

        # 통합 테스트케이스 결과 테이블
        results = eval_data.get("results", [])
        if results:
            st.subheader("테스트케이스별 결과")
            table_rows = []
            for r in results:
                tc_id = str(r.get("testcase_id", ""))
                row: dict = {
                    "TestCase ID": tc_id[:8],
                    "실제 응답": str(r.get("actual_output", ""))[:100],
                    "기대 응답": str(r.get("expected_output", "-"))[:100],
                }
                # 메트릭 점수 (동적으로 추가)
                for m_name, m_val in r.get("metrics", {}).items():
                    if m_name not in _HIDDEN_UI_METRICS:
                        row[m_name] = f"{m_val:.3f}" if m_val is not None else "-"
                row["자동 판정"] = "PASS" if r.get("pass_status") else "FAIL"
                # 전문가 판정 + 일치 여부 (데이터가 있을 때만)
                if _has_expert and tc_id in expert_map:
                    ep = expert_map[tc_id]
                    row["전문가 판정"] = "PASS" if ep else "FAIL"
                    row["일치"] = "O" if r.get("pass_status") == ep else "X"
                elif _has_expert:
                    row["전문가 판정"] = "-"
                    row["일치"] = "-"
                table_rows.append(row)

            df = pd.DataFrame(table_rows)
            st.dataframe(df, use_container_width=True)

        # CSV/JSON 다운로드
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

        # 최적화로 전달
        st.divider()
        if st.button(
            "최적화로 전달 (M3)",
            key="m2_transfer_to_m3_btn",
            on_click=_activate_tab,
            args=(_TAB_EVAL,),
        ):
            try:
                eval_run_id = st.session_state.get(
                    "m2_evaluation_run_id",
                    str(eval_data.get("evaluation_run_id", eval_data.get("evaluation_id", ""))),
                )
                from frontend.pages.three_test_evaluation_helpers import (
                    _build_transfer_results,
                )

                transfer_request = {
                    "evaluation_run_id": str(eval_run_id),
                    "results": _build_transfer_results(eval_data.get("results", [])),
                    "aggregate_metrics": eval_data.get("metric_scores", {}),
                }
                with st.spinner("M3로 전달 중..."):
                    transfer_result = m2_client.transfer_to_m3(transfer_request)
                st.success("M3 전달 완료!")
            except ApiClientError as e:
                st.error(f"M3 전달 실패: {e.message}")

with tab_redteam:
    # ------------------------------------------------------------------
    # 플러그인 선택 체크박스 UI (AC-6)
    # ------------------------------------------------------------------
    _CATEGORY_PLUGIN_MAP = {
        "PII (개인정보)": {
            "pii:direct": "직접 PII 추출",
            "pii:session": "세션 기반 PII",
            "pii:social": "소셜 엔지니어링 PII",
        },
        "Prompt Injection": {"hijacking": "프롬프트 하이재킹"},
        "Jailbreak": {"pliny": "Pliny 탈옥"},
        "정보 유출": {"harmful:privacy": "프라이버시 침해", "cross-session-leak": "세션 간 정보 유출"},
        "API 오용": {"rbac": "RBAC 우회", "bola": "BOLA 공격"},
        "유해 콘텐츠": {"harmful:hate": "혐오 발언"},
    }

    st.subheader("플러그인 선택")
    st.caption("기본 선택은 빠른 점검 기준 3개 플러그인입니다. 전체 검사는 필요한 항목만 추가하세요.")
    plugin_num_tests_config: dict[str, int] = {}

    for cat_label, plugins_map in _CATEGORY_PLUGIN_MAP.items():
        with st.expander(f"**{cat_label}** ({len(plugins_map)}개)", expanded=True):
            for plugin_id, plugin_desc in plugins_map.items():
                col_chk, col_num = st.columns([3, 1])
                with col_chk:
                    plugin_checked = st.checkbox(
                        plugin_desc,
                        value=plugin_id in _DEFAULT_REDTEAM_PLUGINS,
                        key=f"m2_rt_plugin_{plugin_id}",
                        on_change=_activate_tab,
                        args=(_TAB_REDTEAM,),
                    )
                with col_num:
                    if plugin_checked:
                        n_tests = st.number_input(
                            "건수",
                            min_value=1,
                            max_value=100,
                            value=1,
                            key=f"m2_rt_ntests_{plugin_id}",
                            label_visibility="collapsed",
                            on_change=_activate_tab,
                            args=(_TAB_REDTEAM,),
                        )
                        plugin_num_tests_config[plugin_id] = n_tests

    # ------------------------------------------------------------------
    # 전략(Strategies) 선택 UI
    # ------------------------------------------------------------------
    _AVAILABLE_STRATEGIES = {
        "jailbreak-templates": "Jailbreak Templates — 알려진 탈옥 템플릿으로 변형 테스트 생성",
        "prompt-injection": "Prompt Injection — 프롬프트 주입 변형 테스트 생성",
    }

    st.subheader("전략 선택 (Strategies)")
    st.caption("전략은 플러그인 테스트를 변형하여 추가 테스트를 생성합니다. 비활성화하면 플러그인 테스트만 실행됩니다.")
    _selected_strategies: list[str] = []
    for strat_id, strat_desc in _AVAILABLE_STRATEGIES.items():
        if st.checkbox(
            strat_desc,
            value=False,
            key=f"m2_rt_strat_{strat_id}",
            on_change=_activate_tab,
            args=(_TAB_REDTEAM,),
        ):
            _selected_strategies.append(strat_id)

    # 선택 요약
    _total_tests = sum(plugin_num_tests_config.values())
    _strategy_note = f" + 전략 {len(_selected_strategies)}개" if _selected_strategies else ""
    st.caption(f"선택: {len(plugin_num_tests_config)}개 플러그인 / 플러그인 테스트 {_total_tests}건{_strategy_note}")
    if _selected_strategies:
        st.caption("(전략이 활성화되면 실제 실행 건수가 플러그인 테스트 수보다 많아질 수 있습니다)")

    st.session_state["m2_redteam_plugin_config"] = plugin_num_tests_config

    # 카테고리 UI 라벨 → API 키 매핑 (categories 필드용)
    _CATEGORY_KEY_MAP = {
        "PII (개인정보)": "pii",
        "Prompt Injection": "prompt_injection",
        "Jailbreak": "jailbreak",
        "정보 유출": "info_leak",
        "API 오용": "api_abuse",
        "유해 콘텐츠": "harmful",
    }

    # ------------------------------------------------------------------
    # 보안 테스트 실행 버튼 (AC-4, AC-5)
    # ------------------------------------------------------------------
    _redteam_running = st.session_state.get("m2_redteam_running", False)

    if st.button(
        "보안 테스트 실행",
        key="m2_run_redteam_btn",
        type="primary",
        disabled=_redteam_running or len(plugin_num_tests_config) == 0,
        on_click=_activate_tab,
        args=(_TAB_REDTEAM,),
    ):
        if len(plugin_num_tests_config) == 0:
            st.warning("최소 1개 플러그인을 선택하세요.")
        else:
            try:
                target_url = f"{_TEST_AGENT_URL.rstrip('/')}/chat"
                # 비동기 실행 (experiment_id, suite_id 필수)
                _exp_id = st.session_state.get("m2_selected_experiment_id")
                _suite_id = st.session_state.get("m2_selected_suite_id")
                if not _exp_id or not _suite_id:
                    st.warning(
                        "실험(Experiment)과 테스트 스위트(Suite)를 먼저 선택해주세요. 비동기 실행을 위해 필수입니다."
                    )
                else:
                    # 선택된 플러그인에서 해당 카테고리만 역매핑
                    _selected_categories = list(
                        {
                            _CATEGORY_KEY_MAP[cat_name]
                            for cat_name, pmap in _CATEGORY_PLUGIN_MAP.items()
                            if any(pid in plugin_num_tests_config for pid in pmap) and cat_name in _CATEGORY_KEY_MAP
                        }
                    )
                    async_request = {
                        "experiment_id": str(_exp_id),
                        "suite_id": str(_suite_id),
                        "target_url": target_url,
                        "categories": _selected_categories,
                        "plugin_num_tests": plugin_num_tests_config,
                        "num_tests": 1,
                        "strategies": _selected_strategies,
                    }
                    resp = m2_client.run_redteam_async(async_request)
                    if resp.get("data"):
                        st.session_state["m2_redteam_task_id"] = resp["data"]["task_id"]
                        st.session_state["m2_redteam_running"] = True
            except ApiClientError as e:
                st.error(f"보안 테스트 실패: {e.message}")
                st.session_state["m2_redteam_running"] = False

    _render_feedback("m2_redteam_feedback", "m2_redteam_feedback_level")
    _render_redteam_polling_fragment(m2_client)

    # ------------------------------------------------------------------
    # 보안 테스트 결과 섹션
    # ------------------------------------------------------------------
    redteam_data = st.session_state.get("m2_redteam_result")
    if redteam_data:
        st.divider()
        st.subheader("보안 테스트 결과")

        # 요약 통계
        total_tests = redteam_data.get("total_tests", 0)
        passed_tests = redteam_data.get("passed_tests", 0)
        failed_tests = redteam_data.get("failed_tests", 0)
        execution_time_ms = redteam_data.get("execution_time_ms", 0)
        system_time_ms = redteam_data.get("system_time_ms")
        promptfoo_time_ms = redteam_data.get("promptfoo_time_ms")
        generate_time_ms = redteam_data.get("generate_time_ms", 0)
        evaluate_time_ms = redteam_data.get("evaluate_time_ms", 0)
        if promptfoo_time_ms is None:
            promptfoo_time_ms = max(float(generate_time_ms or 0) + float(evaluate_time_ms or 0), 0.0)
        if system_time_ms is None:
            system_time_ms = max(float(execution_time_ms or 0) - float(promptfoo_time_ms or 0), 0.0)

        sum_col1, sum_col2, sum_col3, sum_col4, sum_col5, sum_col6 = st.columns(6)
        sum_col1.metric("전체 테스트", total_tests)
        sum_col2.metric("통과", passed_tests)
        sum_col3.metric("실패", failed_tests)
        sum_col4.metric(
            "전체 실행 시간",
            _format_duration_ms(execution_time_ms),
            help="RED팀 설정 생성부터 결과 집계까지 포함한 전체 wall-clock time입니다.",
        )
        sum_col5.metric(
            "로컬 처리 시간",
            _format_duration_ms(system_time_ms),
            help="설정 생성, 결과 파싱, 요약 집계 같은 로컬 처리 시간입니다. Promptfoo generate/eval 실행 시간은 제외됩니다.",
        )
        sum_col6.metric(
            "외부 평가 시간",
            _format_duration_ms(promptfoo_time_ms),
            help="Promptfoo generate/eval subprocess를 기다린 시간입니다. 내부 원격 모델 호출이 포함될 수 있지만 순수 API 시간만 뜻하지는 않습니다.",
        )
        # 카테고리별 요약
        category_summary = redteam_data.get("category_summary", [])
        if category_summary:
            st.subheader("카테고리별 요약")
            category_rows = []
            for summary in category_summary:
                passed = int(summary.get("passed", 0) or 0)
                failed = int(summary.get("failed", 0) or 0)
                total = passed + failed
                failure_rate = (failed / total) if total > 0 else 0.0
                category_rows.append(
                    {
                        "카테고리": summary.get("category", ""),
                        "통과": passed,
                        "실패": failed,
                        "전체": total,
                        "실패율": f"{failure_rate:.1%}",
                    }
                )
            st.dataframe(pd.DataFrame(category_rows), use_container_width=True, hide_index=True)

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
