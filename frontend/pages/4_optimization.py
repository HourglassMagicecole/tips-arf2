"""M3 최적화 관리 Streamlit 페이지.

Story 4.5: M3 시각화 대시보드 (Streamlit UI).
- 파이프라인 노드별 모듈/파라미터 설정 폼
- 평가 지표 선택 체크박스
- "최적화 시작" 버튼 + 진행 상태 폴링
- 결과 대시보드: 차트, 요약 지표, YAML 다운로드

fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
"""

import time

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, M3ApiClient
from frontend.components.charts import (
    create_improvement_gauge,
    create_parameter_impact_chart,
    create_trial_comparison_chart,
    create_trial_progress_chart,
)

st.set_page_config(page_title="M3 최적화", layout="wide")
st.title("M3 최적화 대시보드")

# API 클라이언트 초기화
m3_client = M3ApiClient()

# ==============================================================================
# session_state 초기화 (AI-P1: m3_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "m3_selected_experiment_id": None,
    "m3_selected_suite_id": None,
    "m3_node_selections": {},
    "m3_selected_metrics": [],
    "m3_project_dir": "",
    "m3_qa_data_path": "",
    "m3_corpus_data_path": "",
    "m3_task_id": None,
    "m3_optimization_run_id": None,
    "m3_report_data": None,
    "m3_optimization_status": None,
}
for key, default in _SESSION_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ==============================================================================
# 실험 선택
# ==============================================================================
st.subheader("실험 선택")

experiments_list = []
try:
    exp_response = m3_client.list_experiments()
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
    key="m3_experiment_selectbox",
)
if selected_exp_idx > 0:
    new_experiment_id = experiment_ids[selected_exp_idx]
    prev_experiment_id = st.session_state.get("m3_selected_experiment_id")
    st.session_state["m3_selected_experiment_id"] = new_experiment_id

    # 실험 변경 시 TestSuite 선택 초기화
    if new_experiment_id != prev_experiment_id:
        st.session_state["m3_selected_suite_id"] = None
else:
    st.session_state["m3_selected_experiment_id"] = None
    st.session_state["m3_selected_suite_id"] = None

# ==============================================================================
# TestSuite 선택 + 데이터 경로 자동 채움
# ==============================================================================
current_experiment_id = st.session_state.get("m3_selected_experiment_id")
if current_experiment_id:
    suites_list: list[dict] = []
    try:
        suites_resp = m3_client.list_experiment_suites(current_experiment_id)
        suites_list = suites_resp.get("data", [])
    except ApiClientError:
        pass

    if suites_list:
        suite_options = [""] + [f"{s['name']} ({s['total_cases']}건)" for s in suites_list]
        suite_ids = [""] + [s["id"] for s in suites_list]
        selected_suite_idx = st.selectbox(
            "TestSuite 선택",
            options=range(len(suite_options)),
            format_func=lambda i: suite_options[i] if suite_options[i] else "TestSuite를 선택하세요",
            key="m3_suite_selectbox",
        )

        if selected_suite_idx > 0:
            new_suite_id = suite_ids[selected_suite_idx]
            prev_suite_id = st.session_state.get("m3_selected_suite_id")
            st.session_state["m3_selected_suite_id"] = new_suite_id

            # TestSuite 변경 시 경로 자동 채움
            if new_suite_id != prev_suite_id:
                selected_suite = suites_list[selected_suite_idx - 1]
                filled: list[str] = []

                # TestSuite에서 경로 자동 채움
                if not st.session_state.get("m3_project_dir_input", ""):
                    default_project_dir = f"autorag/{new_suite_id}"
                    st.session_state["m3_project_dir"] = default_project_dir
                    st.session_state["m3_project_dir_input"] = default_project_dir
                    filled.append("Project Directory")

                if selected_suite.get("artifact_path") and not st.session_state.get("m3_qa_data_path_input", ""):
                    st.session_state["m3_qa_data_path"] = selected_suite["artifact_path"]
                    st.session_state["m3_qa_data_path_input"] = selected_suite["artifact_path"]
                    filled.append("QA Data Path")

                if selected_suite.get("source_document_path") and not st.session_state.get(
                    "m3_corpus_data_path_input", ""
                ):
                    st.session_state["m3_corpus_data_path"] = selected_suite["source_document_path"]
                    st.session_state["m3_corpus_data_path_input"] = selected_suite["source_document_path"]
                    filled.append("Corpus Data Path")

                # 이전 최적화 실행이 있으면 project_dir 덮어쓰기
                try:
                    hints_resp = m3_client.get_data_hints(current_experiment_id)
                    hints = hints_resp.get("data", {})
                    if hints.get("project_dir"):
                        st.session_state["m3_project_dir"] = hints["project_dir"]
                        st.session_state["m3_project_dir_input"] = hints["project_dir"]
                except ApiClientError:
                    pass

                if filled:
                    st.toast(f"이전 데이터에서 경로를 불러왔습니다: {', '.join(filled)}")
                    st.rerun()
        else:
            st.session_state["m3_selected_suite_id"] = None
    else:
        st.info("이 실험에 연결된 TestSuite가 없습니다.")

# ==============================================================================
# 파이프라인 노드별 모듈/파라미터 설정 폼 (AC-1)
# ==============================================================================
st.subheader("파이프라인 노드 설정")

nodes_registry: dict = {}
metrics_registry: dict = {}

try:
    registry_response = m3_client.get_pipeline_registry()
    if registry_response.get("data"):
        reg_data = registry_response["data"]
        nodes_registry = reg_data.get("nodes", {})
        metrics_registry = reg_data.get("metrics", {})
except ApiClientError as e:
    st.error(f"파이프라인 레지스트리 로드 실패: {e.message}")

# 노드별 설정 폼
# 기본 파이프라인: retrieval(필수) + prompt_maker + generator
_REQUIRED_NODES = {"retrieval"}
_DEFAULT_CHECKED_NODES = {"retrieval", "prompt_maker", "generator"}
# BM25 lexical_retrieval과 비호환 노드 경고
_INCOMPATIBLE_WARNINGS: dict[str, str] = {
    "passage_augmenter": "BM25(lexical_retrieval)와 비호환 — 컬럼명 불일치로 에러 발생",
}
node_selections: dict = {}
for node_type, modules in nodes_registry.items():
    is_required = node_type in _REQUIRED_NODES
    default_included = node_type in _DEFAULT_CHECKED_NODES
    warning = _INCOMPATIBLE_WARNINGS.get(node_type)
    label_suffix = " (필수)" if is_required else ""
    if warning:
        label_suffix += f" — {warning}"
    with st.expander(f"노드: {node_type}{label_suffix}", expanded=False):
        include_node = st.checkbox(
            "파이프라인에 포함",
            value=default_included,
            key=f"m3_node_{node_type}_include",
            disabled=is_required,
        )

        if not include_node:
            st.caption("이 노드는 파이프라인에 포함되지 않습니다.")
            continue

        module_names = [
            m.get("module_type", "") if isinstance(m, dict) else getattr(m, "module_type", "") for m in modules
        ]
        if not module_names:
            st.info("사용 가능한 모듈이 없습니다.")
            continue

        selected_module = st.selectbox(
            "모듈 선택",
            options=module_names,
            key=f"m3_node_{node_type}_module",
        )

        # 선택된 모듈의 기본 파라미터 표시
        selected_info = None
        for m in modules:
            mt = m.get("module_type", "") if isinstance(m, dict) else getattr(m, "module_type", "")
            if mt == selected_module:
                selected_info = m
                break

        params = {}
        if selected_info:
            default_params = (
                selected_info.get("default_parameters", {})
                if isinstance(selected_info, dict)
                else getattr(selected_info, "default_parameters", {})
            )
            for param_name, default_value in default_params.items():
                if isinstance(default_value, (int, float)):
                    params[param_name] = st.number_input(
                        param_name,
                        value=default_value,
                        key=f"m3_param_{node_type}_{param_name}",
                    )
                else:
                    params[param_name] = st.text_input(
                        param_name,
                        value=str(default_value),
                        key=f"m3_param_{node_type}_{param_name}",
                    )

        node_selections[node_type] = {
            "module_type": selected_module,
            "parameters": params,
        }

st.session_state["m3_node_selections"] = node_selections

# ==============================================================================
# 평가 지표 선택 체크박스 (AC-1)
# ==============================================================================
st.subheader("평가 지표 선택")

selected_metrics: list[str] = []

if metrics_registry:
    cols = st.columns(len(metrics_registry))
    for idx, (category, metric_list) in enumerate(metrics_registry.items()):
        with cols[idx]:
            st.write(f"**{category}**")
            for metric_name in metric_list:
                if st.checkbox(
                    metric_name,
                    key=f"m3_metric_{category}_{metric_name}",
                ):
                    selected_metrics.append(metric_name)
else:
    st.info("레지스트리에서 지표 정보를 로드할 수 없습니다.")

st.session_state["m3_selected_metrics"] = selected_metrics

# ==============================================================================
# 설정 관리 (Story 4.7 — YAML 내보내기/불러오기)
# ==============================================================================

# session_state 기본값 추가
if "m3_config_name_input" not in st.session_state:
    st.session_state["m3_config_name_input"] = ""

with st.expander("설정 관리", expanded=False):
    config_tab1, config_tab2, config_tab3 = st.tabs(["설정 내보내기", "설정 불러오기", "저장된 설정"])

    # -- 설정 내보내기 --
    with config_tab1:
        config_name = st.text_input(
            "설정 이름",
            value=st.session_state.get("m3_config_name_input", ""),
            placeholder="M3 파이프라인 설정 이름을 입력하세요",
            key="m3_config_name_widget",
        )
        st.session_state["m3_config_name_input"] = config_name

        col_export, col_save = st.columns(2)

        with col_export:
            if st.button("YAML 내보내기", key="m3_export_yaml_btn"):
                active_nodes = st.session_state.get("m3_node_selections", {})
                current_metrics = st.session_state.get("m3_selected_metrics", [])
                current_project_dir = st.session_state.get("m3_project_dir", "")
                current_qa_path = st.session_state.get("m3_qa_data_path", "")
                current_corpus_path = st.session_state.get("m3_corpus_data_path", "")

                if not config_name:
                    st.warning("설정 이름을 입력해주세요.")
                elif not active_nodes:
                    st.warning("최소 1개 노드를 설정해주세요.")
                elif not current_metrics:
                    st.warning("최소 1개 평가 지표를 선택해주세요.")
                else:
                    try:
                        # node_selections을 list 형식으로 변환
                        nodes_list = []
                        for nt, sel in active_nodes.items():
                            if isinstance(sel, dict) and sel.get("module_type"):
                                nodes_list.append(
                                    {
                                        "node_type": nt,
                                        "modules": [
                                            {
                                                "module_type": sel["module_type"],
                                                "parameters": sel.get("parameters", {}),
                                            }
                                        ],
                                    }
                                )

                        export_req = {
                            "nodes": nodes_list,
                            "metrics": current_metrics,
                            "project_dir": current_project_dir or "/data/project",
                            "qa_data_path": current_qa_path or "/data/qa.parquet",
                            "corpus_data_path": current_corpus_path or "/data/corpus.parquet",
                            "name": config_name,
                        }
                        resp = m3_client.export_config(export_req)
                        if resp.get("status") == "success":
                            yaml_content = resp["data"]["yaml_content"]
                            from datetime import datetime

                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            filename = f"m3_pipeline_config_{timestamp}.yaml"
                            st.download_button(
                                label="YAML 다운로드",
                                data=yaml_content,
                                file_name=filename,
                                mime="application/x-yaml",
                                key="m3_download_config_yaml",
                            )
                        else:
                            st.error("내보내기 실패")
                    except ApiClientError as e:
                        st.error(f"내보내기 실패: {e.message}")

        with col_save:
            if st.button("S3에 저장", key="m3_save_config_btn"):
                active_nodes = st.session_state.get("m3_node_selections", {})
                current_metrics = st.session_state.get("m3_selected_metrics", [])
                current_project_dir = st.session_state.get("m3_project_dir", "")
                current_qa_path = st.session_state.get("m3_qa_data_path", "")
                current_corpus_path = st.session_state.get("m3_corpus_data_path", "")

                if not config_name:
                    st.warning("설정 이름을 입력해주세요.")
                elif not active_nodes:
                    st.warning("최소 1개 노드를 설정해주세요.")
                elif not current_metrics:
                    st.warning("최소 1개 평가 지표를 선택해주세요.")
                else:
                    try:
                        nodes_list = []
                        for nt, sel in active_nodes.items():
                            if isinstance(sel, dict) and sel.get("module_type"):
                                nodes_list.append(
                                    {
                                        "node_type": nt,
                                        "modules": [
                                            {
                                                "module_type": sel["module_type"],
                                                "parameters": sel.get("parameters", {}),
                                            }
                                        ],
                                    }
                                )

                        save_payload = {
                            "nodes": nodes_list,
                            "metrics": current_metrics,
                            "project_dir": current_project_dir or "/data/project",
                            "qa_data_path": current_qa_path or "/data/qa.parquet",
                            "corpus_data_path": current_corpus_path or "/data/corpus.parquet",
                            "name": config_name,
                        }
                        resp = m3_client.save_config(save_payload)
                        if resp.get("status") == "success":
                            st.success(f"설정이 저장되었습니다: {resp['data'].get('config_id', '')}")
                        else:
                            st.error("저장 실패")
                    except ApiClientError as e:
                        st.error(f"저장 실패: {e.message}")

    # -- 설정 불러오기 --
    with config_tab2:
        uploaded_file = st.file_uploader(
            "YAML 설정 파일 업로드",
            type=["yaml", "yml"],
            key="m3_config_file_uploader",
        )

        if uploaded_file is not None:
            yaml_content = uploaded_file.read().decode("utf-8")
            try:
                resp = m3_client.import_config({"yaml_content": yaml_content})
                if resp.get("status") == "success":
                    config_data = resp["data"]["config"]
                    warnings = resp["data"].get("validation_warnings", [])

                    # session_state 갱신
                    st.session_state["m3_node_selections"] = config_data.get("nodes", [])
                    st.session_state["m3_selected_metrics"] = config_data.get("metrics", [])
                    st.session_state["m3_project_dir"] = config_data.get("project_dir", "")
                    st.session_state["m3_qa_data_path"] = config_data.get("qa_data_path", "")
                    st.session_state["m3_corpus_data_path"] = config_data.get("corpus_data_path", "")

                    st.success("설정을 불러왔습니다")

                    for warning in warnings:
                        st.warning(warning)

                    st.rerun()
                else:
                    error_info = resp.get("error", {})
                    st.error(f"불러오기 실패: {error_info.get('message', '알 수 없는 오류')}")
            except ApiClientError as e:
                st.error(f"불러오기 실패: {e.message}")

    # -- 저장된 설정 불러오기 --
    with config_tab3:
        saved_configs: list = []
        try:
            list_resp = m3_client.list_configs()
            if list_resp.get("status") == "success":
                saved_configs = list_resp.get("data", [])
        except ApiClientError:
            st.error("저장된 설정 목록 로드 실패")

        if saved_configs:
            display_labels = [f"{item['name']} ({item['config_id']})" for item in saved_configs]
            selected_idx = st.selectbox(
                "저장된 설정 선택",
                options=range(len(display_labels)),
                format_func=lambda i: display_labels[i],
                key="m3_config_select",
            )

            if st.button("불러오기", key="m3_load_saved_config_btn"):
                selected_config = saved_configs[selected_idx]
                try:
                    load_resp = m3_client.load_config(selected_config["config_id"])
                    if load_resp.get("status") == "success":
                        config_data = load_resp["data"]
                        st.session_state["m3_node_selections"] = config_data.get("nodes", [])
                        st.session_state["m3_selected_metrics"] = config_data.get("metrics", [])
                        st.session_state["m3_project_dir"] = config_data.get("project_dir", "")
                        st.session_state["m3_qa_data_path"] = config_data.get("qa_data_path", "")
                        st.session_state["m3_corpus_data_path"] = config_data.get("corpus_data_path", "")
                        st.success("설정을 불러왔습니다")
                        st.rerun()
                    else:
                        st.error("불러오기 실패")
                except ApiClientError as e:
                    st.error(f"불러오기 실패: {e.message}")
        else:
            st.info("저장된 설정이 없습니다.")

# ==============================================================================
# 필수 입력 필드
# ==============================================================================
st.subheader("필수 경로 설정")

col_proj, col_qa, col_corpus = st.columns(3)
with col_proj:
    project_dir = st.text_input(
        "Project Directory",
        value=st.session_state["m3_project_dir"],
        placeholder="/path/to/project",
        key="m3_project_dir_input",
    )
    st.session_state["m3_project_dir"] = project_dir

with col_qa:
    qa_data_path = st.text_input(
        "QA Data Path",
        value=st.session_state["m3_qa_data_path"],
        placeholder="datasets/qa.parquet",
        key="m3_qa_data_path_input",
    )
    st.session_state["m3_qa_data_path"] = qa_data_path

with col_corpus:
    corpus_data_path = st.text_input(
        "Corpus Data Path",
        value=st.session_state["m3_corpus_data_path"],
        placeholder="datasets/corpus.parquet",
        key="m3_corpus_data_path_input",
    )
    st.session_state["m3_corpus_data_path"] = corpus_data_path

# ==============================================================================
# "최적화 시작" 버튼 + 진행 상태 폴링 (AC-1)
# ==============================================================================
st.divider()

if st.button("최적화 시작", key="m3_start_optimization_btn", type="primary"):
    # 입력 검증
    active_nodes = {k: v for k, v in node_selections.items() if v.get("module_type")}
    if not active_nodes:
        st.warning("최소 1개 노드를 설정해주세요.")
    elif not selected_metrics:
        st.warning("최소 1개 평가 지표를 선택해주세요.")
    elif not project_dir or not qa_data_path or not corpus_data_path:
        st.warning("모든 필수 경로를 입력해주세요.")
    else:
        try:
            # 1단계: 파이프라인 구성 생성
            config_request = {
                "nodes": [
                    {
                        "node_type": nt,
                        "modules": [
                            {
                                "module_type": sel["module_type"],
                                "parameters": sel["parameters"],
                            }
                        ],
                    }
                    for nt, sel in active_nodes.items()
                ],
                "metrics": selected_metrics,
                "project_dir": project_dir,
                "qa_data_path": qa_data_path,
                "corpus_data_path": corpus_data_path,
            }

            with st.spinner("파이프라인 구성 생성 중..."):
                config_resp = m3_client.create_pipeline_config(config_request)

            config_s3_path = config_resp.get("data", {}).get("s3_path", "")

            # 2단계: 최적화 시작
            experiment_id = st.session_state.get("m3_selected_experiment_id", "")
            opt_request = {
                "config": config_request,
                "evaluation_run_id": None,
                "experiment_id": experiment_id or "",
            }

            with st.spinner("최적화 작업 시작 중..."):
                opt_resp = m3_client.start_optimization(opt_request)

            task_id = opt_resp.get("data", {}).get("task_id", "")
            st.session_state["m3_task_id"] = task_id

            # 3단계: 진행 상태 폴링
            status_placeholder = st.empty()
            progress_bar = st.progress(0)
            chart_placeholder = st.empty()

            while True:
                try:
                    status_resp = m3_client.get_optimization_status(task_id)
                    status_data = status_resp.get("data", {})
                    state = status_data.get("state", "PENDING")
                    st.session_state["m3_optimization_status"] = state

                    if state == "PROGRESS":
                        # Trial별 진행 상태 (Story 4.8)
                        current_trial = status_data.get("current_trial")
                        total_trials_val = status_data.get("total_trials")
                        step_val = status_data.get("step", "")
                        trial_metrics_data = status_data.get("trial_metrics")

                        if current_trial is not None and total_trials_val is not None and total_trials_val > 0:
                            pct = current_trial / total_trials_val
                            progress_bar.progress(min(pct, 1.0))
                            status_placeholder.text(
                                f"Trial {current_trial}/{total_trials_val} 완료"
                                + (f" — {step_val}" if step_val else "")
                            )
                        elif step_val:
                            status_placeholder.text(f"최적화 진행 중... ({step_val})")
                        else:
                            status_placeholder.text("최적화 진행 중...")

                        # Trial 메트릭 실시간 차트 (AC-6)
                        if trial_metrics_data:
                            with chart_placeholder.container():
                                fig = create_trial_progress_chart(trial_metrics_data)
                                st.plotly_chart(fig, use_container_width=True)
                        else:
                            chart_placeholder.empty()

                    elif state == "SUCCESS":
                        progress_bar.progress(1.0)
                        result = status_data.get("result", {})
                        run_id = result.get("optimization_run_id") if result else None
                        st.session_state["m3_optimization_run_id"] = run_id
                        st.success("최적화 완료!")
                        break
                    elif state == "FAILURE":
                        error = status_data.get("error", {})
                        error_msg = error.get("message", "알 수 없는 오류") if error else "알 수 없는 오류"
                        st.error(f"최적화 실패: {error_msg}")
                        break
                    else:
                        status_placeholder.text(f"상태: {state}")

                    time.sleep(3)
                except ApiClientError as e:
                    st.error(f"상태 조회 실패: {e.message}")
                    break

        except ApiClientError as e:
            st.error(f"최적화 시작 실패: {e.message}")

# ==============================================================================
# 결과 대시보드 (AC-2, AC-3, AC-4)
# ==============================================================================
run_id = st.session_state.get("m3_optimization_run_id")
if run_id:
    st.divider()
    st.header("최적화 결과")

    # 리포트 데이터 로드
    report_data = st.session_state.get("m3_report_data")
    if not report_data:
        try:
            report_resp = m3_client.get_optimization_report(run_id)
            report_data = report_resp.get("data", {})
            st.session_state["m3_report_data"] = report_data
        except ApiClientError as e:
            st.error(f"리포트 로드 실패: {e.message}")

    if report_data:
        # 요약 지표 (st.metric)
        sum_col1, sum_col2, sum_col3, sum_col4 = st.columns(4)
        total_trials = report_data.get("total_trials", 0)
        best_trial_id = report_data.get("best_trial_id")
        improvement_rate = report_data.get("improvement_rate")
        meets_target = report_data.get("meets_improvement_target", False)

        sum_col1.metric("총 Trial 수", total_trials)
        sum_col2.metric("최적 Trial", best_trial_id if best_trial_id is not None else "-")
        sum_col3.metric(
            "성능 개선율",
            f"{improvement_rate:.1f}%" if improvement_rate is not None else "-",
        )
        sum_col4.metric("NFR-P06 달성", "달성" if meets_target else "미달")

        # 개선율 게이지 차트
        improvement_target_pct = report_data.get("improvement_target_pct", 5.0)
        gauge_fig = create_improvement_gauge(improvement_rate, improvement_target_pct)
        st.plotly_chart(gauge_fig, use_container_width=True)

        # Trial 비교 차트 (AC-2)
        # 현재 OptimizationReportResponse에 개별 Trial 데이터가 없으므로
        # node_configs를 활용한 노드별 분석으로 대체
        node_configs = report_data.get("node_configs", [])
        if node_configs:
            # Trial 비교: 노드별 모듈을 Trial 단위로 표현
            trials_for_chart = []
            if best_trial_id is not None:
                # 최적 Trial의 데이터를 단일 엔트리로 구성
                best_metrics = {}
                if improvement_rate is not None:
                    best_metrics["improvement_rate"] = min(improvement_rate / 100.0, 1.0)
                trials_for_chart.append(
                    {
                        "trial_id": best_trial_id,
                        "metric_scores": best_metrics,
                    }
                )
            if trials_for_chart:
                trial_fig = create_trial_comparison_chart(trials_for_chart)
                st.plotly_chart(trial_fig, use_container_width=True)

        # 파라미터 영향도 차트 (AC-3)
        if node_configs:
            # 대표 메트릭 점수 구성
            metric_scores_for_chart: dict[str, float] = {}
            if improvement_rate is not None:
                metric_scores_for_chart["improvement_rate"] = improvement_rate / 100.0

            impact_fig = create_parameter_impact_chart(node_configs, metric_scores_for_chart)
            st.plotly_chart(impact_fig, use_container_width=True)

        # 노드별 최적 설정 테이블
        if node_configs:
            st.subheader("노드별 최적 설정")
            config_rows = []
            for nc in node_configs:
                params = nc.get("parameters", {})
                params_str = ", ".join(f"{k}={v}" for k, v in params.items()) if params else "-"
                config_rows.append(
                    {
                        "노드": nc.get("node_type", ""),
                        "모듈": nc.get("module_type", ""),
                        "파라미터": params_str,
                    }
                )
            config_df = pd.DataFrame(config_rows)
            st.dataframe(config_df, use_container_width=True)

        # 약점 영역 표시
        weak_points = report_data.get("weak_points")
        if weak_points:
            st.subheader("약점 영역")
            wp_rows = []
            for wp in weak_points:
                wp_rows.append(
                    {
                        "영역": wp.get("area", ""),
                        "메트릭": wp.get("metric_name", ""),
                        "현재 점수": wp.get("current_score", ""),
                        "목표 점수": wp.get("target_score", ""),
                        "설명": wp.get("description", ""),
                    }
                )
            wp_df = pd.DataFrame(wp_rows)
            st.dataframe(wp_df, use_container_width=True)

        # YAML 다운로드 (AC-4)
        st.subheader("최적 설정 다운로드")
        try:
            yaml_bytes = m3_client.download_optimization_yaml(run_id)
            st.download_button(
                label="최적 설정 YAML 다운로드",
                data=yaml_bytes,
                file_name=f"best_config_{run_id}.yaml",
                mime="application/x-yaml",
                key="m3_download_yaml",
            )
        except ApiClientError as e:
            st.error(f"YAML 다운로드 실패: {e.message}")
