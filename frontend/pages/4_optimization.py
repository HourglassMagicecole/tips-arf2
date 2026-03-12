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

from frontend.api_client import ApiClientError, M2ApiClient, M3ApiClient
from frontend.components.charts import (
    create_improvement_gauge,
    create_parameter_impact_chart,
    create_trial_comparison_chart,
    create_trial_progress_chart,
)
from frontend.components.m3_config_utils import (
    build_auto_recommendation_rows,
    build_candidate_summary_rows,
    build_node_widget_state_updates,
    format_metric_scores,
    format_parameter_value,
    get_pipeline_contract_warning,
    normalize_node_selections,
    resolve_parameter_input,
    serialize_node_selections,
    split_metric_scores,
)

st.set_page_config(page_title="M3 최적화", layout="wide")
st.title("M3 최적화 대시보드")

# API 클라이언트 초기화
m3_client = M3ApiClient()
m2_client = M2ApiClient()

# ==============================================================================
# session_state 초기화 (AI-P1: m3_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "m3_selected_experiment_id": None,
    "m3_selected_suite_id": None,
    "m3_selected_evaluation_run_id": None,
    "m3_node_selections": {},
    "m3_selected_metrics": [],
    "m3_selected_objective_metrics": [],
    "m3_project_dir": "",
    "m3_qa_data_path": "",
    "m3_corpus_data_path": "",
    "m3_task_id": None,
    "m3_optimization_run_id": None,
    "m3_report_data": None,
    "m3_optimization_status": None,
    "m3_last_run_node_selections": {},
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

nodes_registry: dict = {}
metrics_registry: dict = {}
objective_metrics_registry: dict[str, list[str]] = {}

try:
    registry_response = m3_client.get_pipeline_registry()
    if registry_response.get("data"):
        reg_data = registry_response["data"]
        nodes_registry = reg_data.get("nodes", {})
        metrics_registry = reg_data.get("metrics", {})
except ApiClientError as e:
    st.error(f"파이프라인 레지스트리 로드 실패: {e.message}")

try:
    m2_metrics_response = m2_client.get_available_metrics()
    m2_metrics = m2_metrics_response.get("data", [])
    for metric in m2_metrics:
        category = str(metric.get("category", "other"))
        metric_name = str(metric.get("name", ""))
        if not metric_name or category == "security":
            continue
        objective_metrics_registry.setdefault(category, []).append(metric_name)
except ApiClientError as e:
    st.warning(f"M2 메트릭 목록 로드 실패: {e.message}")

# ==============================================================================
# M2 baseline 평가 선택
# ==============================================================================
selected_suite_id = st.session_state.get("m3_selected_suite_id")
selected_evaluation_run_id = None
completed_suite_evaluations: list[dict] = []
if current_experiment_id and selected_suite_id:
    try:
        eval_runs_resp = m2_client.list_evaluation_runs(current_experiment_id)
        eval_runs = eval_runs_resp.get("data", [])
        completed_suite_evaluations = [
            run
            for run in eval_runs
            if str(run.get("suite_id", "")) == str(selected_suite_id) and run.get("status") == "completed"
        ]
        completed_suite_evaluations.sort(key=lambda item: item.get("completed_at") or "", reverse=True)
    except ApiClientError as e:
        st.warning(f"M2 평가 목록 로드 실패: {e.message}")

    st.subheader("M2 기준 평가 선택")
    if completed_suite_evaluations:
        current_selected_eval = st.session_state.get("m3_selected_evaluation_run_id")
        evaluation_options = [""] + [
            (
                f"{run['id']} | 완료: {run.get('completed_at', '-')}"
                f" | metrics: {', '.join(sorted((run.get('aggregate_metrics') or {}).keys())) or '-'}"
            )
            for run in completed_suite_evaluations
        ]
        evaluation_ids = [""] + [str(run["id"]) for run in completed_suite_evaluations]
        if current_selected_eval not in evaluation_ids:
            st.session_state["m3_selected_evaluation_run_id"] = evaluation_ids[1]
            current_selected_eval = evaluation_ids[1]

        current_eval_idx = evaluation_ids.index(current_selected_eval) if current_selected_eval in evaluation_ids else 0
        selected_eval_idx = st.selectbox(
            "완료된 M2 평가 선택",
            options=range(len(evaluation_options)),
            index=current_eval_idx,
            format_func=lambda i: evaluation_options[i] if evaluation_options[i] else "평가를 선택하세요",
            key="m3_evaluation_run_selectbox",
        )
        selected_evaluation_run_id = evaluation_ids[selected_eval_idx] if selected_eval_idx > 0 else None
        st.session_state["m3_selected_evaluation_run_id"] = selected_evaluation_run_id
    else:
        st.session_state["m3_selected_evaluation_run_id"] = None
        st.info("이 TestSuite에 연결된 완료된 M2 평가가 없습니다. 먼저 M2 평가를 실행해야 baseline 비교가 가능합니다.")

# 노드별 설정 폼
# 기본 파이프라인: retrieval(필수) + prompt_maker + generator
_REQUIRED_NODES = {"retrieval"}
_DEFAULT_CHECKED_NODES = {"retrieval", "prompt_maker", "generator"}
_DEFAULT_SELECTED_MODULES: dict[str, list[str]] = {
    "retrieval": ["bm25"],
    "prompt_maker": ["fstring"],
    "generator": ["openai_llm"],
}
normalized_session_nodes = normalize_node_selections(st.session_state.get("m3_node_selections", {}))
selected_evaluation_run = next(
    (run for run in completed_suite_evaluations if str(run.get("id", "")) == str(selected_evaluation_run_id)),
    None,
)
auto_recommendation_rows = build_auto_recommendation_rows((selected_evaluation_run or {}).get("aggregate_metrics"))

st.subheader("자동 추천된 최적화 대상")
st.caption(
    "아래 추천은 선택한 M2 평가의 aggregate_metrics를 기준으로 만든 참고 제안입니다. "
    "바로 아래 '사용자 직접 선택한 비교 대상'에서 그대로 수용하거나 수정할 수 있습니다."
)
current_selected_node_types = set(normalized_session_nodes)
if auto_recommendation_rows:
    recommendation_rows = []
    recommendation_status_summaries: list[str] = []
    for row in auto_recommendation_rows:
        recommended_nodes = row["recommended_nodes"]
        recommended_node_set = set(recommended_nodes)
        current_status = "추천 유지됨" if recommended_node_set.issubset(current_selected_node_types) else "수정됨"
        recommendation_status_summaries.append(f"{row['focus_area']}: {current_status}")
        recommendation_rows.append(
            {
                "추천 영역": row["focus_area"],
                "추천 노드": ", ".join(recommended_nodes),
                "근거 메트릭": row["trigger_metrics"],
                "source": row["source"],
                "현재 상태": current_status,
            }
        )
    st.dataframe(pd.DataFrame(recommendation_rows), use_container_width=True, hide_index=True)
    st.caption(f"추천 반영 상태: {', '.join(recommendation_status_summaries)}")
else:
    if selected_evaluation_run_id:
        st.info("자동 추천 없음: 선택한 M2 평가에서 임계값 미만 약점이 없어 추천 대상이 없습니다.")
    else:
        st.info("자동 추천 없음: 완료된 M2 평가를 선택하면 약점 기반 추천 대상이 표시됩니다.")

# ==============================================================================
# 파이프라인 노드별 모듈/파라미터 설정 폼 (AC-1)
# ==============================================================================
st.subheader("사용자 직접 선택한 비교 대상")
st.caption("아래 노드/모듈은 현재 사용자가 실제 비교 대상으로 선택한 설정입니다.")

node_selections: dict = {}
for node_type, modules in nodes_registry.items():
    is_required = node_type in _REQUIRED_NODES
    default_included = node_type in _DEFAULT_CHECKED_NODES
    saved_modules = normalized_session_nodes.get(node_type, {}).get("modules", [])
    saved_module_types = [module["module_type"] for module in saved_modules]
    include_key = f"m3_node_{node_type}_include"
    if include_key not in st.session_state:
        st.session_state[include_key] = bool(saved_module_types) or default_included
    label_suffix = " (필수)" if is_required else ""
    with st.expander(f"노드: {node_type}{label_suffix}", expanded=False):
        include_node = st.checkbox(
            "파이프라인에 포함",
            key=include_key,
            disabled=is_required,
        )

        if not include_node:
            st.caption("이 노드는 파이프라인에 포함되지 않습니다.")
            continue

        module_info_by_type: dict[str, dict] = {}
        for m in modules:
            mt = m.get("module_type", "") if isinstance(m, dict) else getattr(m, "module_type", "")
            if mt:
                module_info_by_type[mt] = (
                    m
                    if isinstance(m, dict)
                    else {
                        "module_type": mt,
                        "default_parameters": getattr(m, "default_parameters", {}),
                        "required_env_vars": getattr(m, "required_env_vars", []),
                        "missing_env_vars": getattr(m, "missing_env_vars", []),
                        "is_available": getattr(m, "is_available", True),
                    }
                )

        module_names = list(module_info_by_type.keys())
        available_module_names = [
            module_name
            for module_name in module_names
            if module_info_by_type.get(module_name, {}).get("is_available", True)
        ]
        unavailable_modules = [
            module_name
            for module_name in module_names
            if not module_info_by_type.get(module_name, {}).get("is_available", True)
        ]

        if not available_module_names:
            st.info("현재 환경에서 사용할 수 있는 모듈이 없습니다.")
            if unavailable_modules:
                unavailable_descriptions = ", ".join(
                    f"{module_name} ({', '.join(module_info_by_type[module_name].get('missing_env_vars', []))})"
                    for module_name in unavailable_modules
                )
                st.caption(f"필요한 API 키가 없어 제외된 모듈: {unavailable_descriptions}")
            continue

        module_widget_key = f"m3_node_{node_type}_modules"
        default_selected_modules = [
            module_type
            for module_type in (saved_module_types or _DEFAULT_SELECTED_MODULES.get(node_type, []))
            if module_type in available_module_names
        ]
        if module_widget_key not in st.session_state:
            st.session_state[module_widget_key] = default_selected_modules
        else:
            st.session_state[module_widget_key] = [
                module_type
                for module_type in st.session_state.get(module_widget_key, [])
                if module_type in available_module_names
            ]

        selected_modules = st.multiselect(
            "모듈 선택",
            options=available_module_names,
            key=module_widget_key,
        )
        if node_type == "retrieval":
            st.caption("hybrid_rrf / hybrid_cc를 고르면 실행 시 bm25와 vectordb가 자동 포함됩니다.")
        if unavailable_modules:
            unavailable_descriptions = ", ".join(
                f"{module_name} ({', '.join(module_info_by_type[module_name].get('missing_env_vars', []))})"
                for module_name in unavailable_modules
            )
            st.caption(f"필요한 API 키가 없어 제외된 모듈: {unavailable_descriptions}")
        if not selected_modules:
            st.caption("최소 1개 모듈을 선택해주세요.")
            continue

        selected_module_configs: list[dict] = []
        for selected_module in selected_modules:
            st.caption(f"모듈 파라미터: {selected_module}")
            selected_info = module_info_by_type.get(selected_module, {})
            default_params = dict(selected_info.get("default_parameters", {}))
            saved_params = next(
                (
                    dict(module.get("parameters", {}))
                    for module in saved_modules
                    if module.get("module_type") == selected_module
                ),
                {},
            )
            param_names = list(dict.fromkeys([*default_params.keys(), *saved_params.keys()]))

            params: dict = {}
            for param_name in param_names:
                raw_default_value = saved_params.get(param_name, default_params.get(param_name, ""))
                candidate_input_default = ""
                fixed_default_value = raw_default_value
                if isinstance(raw_default_value, list) and raw_default_value:
                    candidate_input_default = ", ".join(str(value) for value in raw_default_value)
                    fixed_default_value = raw_default_value[0]

                param_key = f"m3_param_{node_type}_{selected_module}_{param_name}"
                candidate_key = f"m3_param_candidates_{node_type}_{selected_module}_{param_name}"
                if isinstance(fixed_default_value, (int, float)):
                    fixed_value = st.number_input(
                        param_name,
                        value=fixed_default_value,
                        key=param_key,
                    )
                else:
                    fixed_value = st.text_input(
                        param_name,
                        value=str(fixed_default_value),
                        key=param_key,
                    )
                candidate_input = st.text_input(
                    f"{param_name} 탐색 후보 (쉼표 구분, 선택)",
                    value=candidate_input_default,
                    placeholder="예: 5, 10, 20",
                    key=candidate_key,
                )
                params[param_name] = resolve_parameter_input(fixed_value, candidate_input)
                mode_label = "탐색 후보" if isinstance(params[param_name], list) else "고정값"
                st.caption(
                    f"{param_name} 입력 모드: {mode_label} | 현재 값: {format_parameter_value(params[param_name])}"
                )

            selected_module_configs.append(
                {
                    "module_type": selected_module,
                    "parameters": params,
                }
            )

        node_selections[node_type] = {"modules": selected_module_configs}

st.session_state["m3_node_selections"] = node_selections

# ==============================================================================
# 평가 지표 선택 체크박스 (AC-1)
# ==============================================================================
st.subheader("평가 지표 선택")

selected_metrics: list[str] = []
selected_objective_metrics: list[str] = []

if objective_metrics_registry:
    st.caption("최종 `best trial` 선택과 headline 개선율은 아래 M2 메트릭으로 계산합니다.")
    objective_cols = st.columns(max(len(objective_metrics_registry), 1))
    for idx, (category, metric_list) in enumerate(objective_metrics_registry.items()):
        with objective_cols[idx]:
            st.write(f"**최종 평가용 / M2 {category}**")
            for metric_name in metric_list:
                if st.checkbox(
                    metric_name,
                    key=f"m3_objective_metric_{category}_{metric_name}",
                ):
                    selected_objective_metrics.append(metric_name)
else:
    st.info("M2 메트릭 정보를 불러오지 못했습니다.")

st.divider()

if metrics_registry:
    st.caption("아래 AutoRAG 메트릭은 내부 탐색용입니다. prompt/generator를 비교하려면 generation 메트릭이 필요합니다.")
    internal_cols = st.columns(max(len(metrics_registry), 1))
    for idx, (category, metric_list) in enumerate(metrics_registry.items()):
        with internal_cols[idx]:
            st.write(f"**내부 탐색용 / AutoRAG {category}**")
            for metric_name in metric_list:
                if st.checkbox(
                    metric_name,
                    key=f"m3_metric_{category}_{metric_name}",
                ):
                    selected_metrics.append(metric_name)
else:
    st.info("레지스트리에서 지표 정보를 로드할 수 없습니다.")

st.session_state["m3_selected_metrics"] = selected_metrics
st.session_state["m3_selected_objective_metrics"] = selected_objective_metrics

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
                active_nodes = normalize_node_selections(st.session_state.get("m3_node_selections", {}))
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
                        export_req = {
                            "nodes": serialize_node_selections(active_nodes),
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
                active_nodes = normalize_node_selections(st.session_state.get("m3_node_selections", {}))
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
                        save_payload = {
                            "nodes": serialize_node_selections(active_nodes),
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
                    normalized_nodes = normalize_node_selections(config_data.get("nodes", []))

                    # session_state 갱신
                    st.session_state["m3_node_selections"] = normalized_nodes
                    st.session_state["m3_selected_metrics"] = config_data.get("metrics", [])
                    st.session_state["m3_project_dir"] = config_data.get("project_dir", "")
                    st.session_state["m3_qa_data_path"] = config_data.get("qa_data_path", "")
                    st.session_state["m3_corpus_data_path"] = config_data.get("corpus_data_path", "")
                    st.session_state["m3_project_dir_input"] = config_data.get("project_dir", "")
                    st.session_state["m3_qa_data_path_input"] = config_data.get("qa_data_path", "")
                    st.session_state["m3_corpus_data_path_input"] = config_data.get("corpus_data_path", "")
                    for key, value in build_node_widget_state_updates(normalized_nodes).items():
                        st.session_state[key] = value
                    for category, metric_list in metrics_registry.items():
                        for metric_name in metric_list:
                            st.session_state[f"m3_metric_{category}_{metric_name}"] = metric_name in config_data.get(
                                "metrics", []
                            )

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
                        normalized_nodes = normalize_node_selections(config_data.get("nodes", []))
                        st.session_state["m3_node_selections"] = normalized_nodes
                        st.session_state["m3_selected_metrics"] = config_data.get("metrics", [])
                        st.session_state["m3_project_dir"] = config_data.get("project_dir", "")
                        st.session_state["m3_qa_data_path"] = config_data.get("qa_data_path", "")
                        st.session_state["m3_corpus_data_path"] = config_data.get("corpus_data_path", "")
                        st.session_state["m3_project_dir_input"] = config_data.get("project_dir", "")
                        st.session_state["m3_qa_data_path_input"] = config_data.get("qa_data_path", "")
                        st.session_state["m3_corpus_data_path_input"] = config_data.get("corpus_data_path", "")
                        for key, value in build_node_widget_state_updates(normalized_nodes).items():
                            st.session_state[key] = value
                        for category, metric_list in metrics_registry.items():
                            for metric_name in metric_list:
                                st.session_state[f"m3_metric_{category}_{metric_name}"] = (
                                    metric_name in config_data.get("metrics", [])
                                )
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
# 실행 전 비교 대상 요약
# ==============================================================================
st.subheader("비교 대상 요약")
st.caption("파라미터 입력 안내: 값만 입력하면 고정값으로 처리되고, 쉼표로 여러 값을 넣으면 탐색 후보로 처리됩니다.")

summary_rows = build_candidate_summary_rows(node_selections)
summary_col1, summary_col2, summary_col3 = st.columns(3)
summary_col1.metric("비교 노드 수", len(summary_rows))
summary_col2.metric("최종 평가용 메트릭 수", len(selected_objective_metrics))
summary_col3.metric("내부 탐색용 메트릭 수", len(selected_metrics))

if selected_evaluation_run_id:
    st.caption(f"Baseline 상태: 연결됨 ({selected_evaluation_run_id})")
else:
    st.info("Baseline 상태: 비교 불가. 완료된 M2 평가를 선택하면 기준 비교를 사용할 수 있습니다.")

if summary_rows:
    summary_df = pd.DataFrame(
        [
            {
                "노드": row["node_type"],
                "후보 모듈 수": row["candidate_count"],
                "비교 모듈": row["module_types"],
            }
            for row in summary_rows
        ]
    )
    st.dataframe(summary_df, use_container_width=True, hide_index=True)
else:
    st.info("아직 선택된 비교 노드가 없습니다.")

if selected_objective_metrics or selected_metrics:
    objective_text = ", ".join(selected_objective_metrics) if selected_objective_metrics else "없음"
    internal_text = ", ".join(selected_metrics) if selected_metrics else "없음"
    st.markdown(
        "\n".join(
            [
                f"- 최종 평가용 메트릭: {objective_text}",
                f"- 내부 탐색용 메트릭: {internal_text}",
            ]
        )
    )

# ==============================================================================
# "최적화 시작" 버튼 + 진행 상태 폴링 (AC-1)
# ==============================================================================
st.divider()

if st.button("최적화 시작", key="m3_start_optimization_btn", type="primary"):
    # 입력 검증
    active_nodes = {k: v for k, v in node_selections.items() if v.get("modules")}
    selected_internal_generation_metrics = set(metrics_registry.get("generation", [])) & set(selected_metrics)
    uses_generation_nodes = any(node_type in active_nodes for node_type in ("prompt_maker", "generator"))
    uses_generation_objectives = bool({"answer_relevancy", "faithfulness"} & set(selected_objective_metrics))
    pipeline_contract_warning = get_pipeline_contract_warning(active_nodes)
    if not active_nodes:
        st.warning("최소 1개 노드를 설정해주세요.")
    elif "retrieval" not in active_nodes:
        st.warning("retrieval 노드에서 최소 1개 모듈을 선택해주세요.")
    elif not selected_metrics:
        st.warning("AutoRAG 내부 탐색용 메트릭을 최소 1개 선택해주세요.")
    elif not selected_objective_metrics:
        st.warning("M2 최종 평가용 메트릭을 최소 1개 선택해주세요.")
    elif pipeline_contract_warning:
        st.warning(pipeline_contract_warning)
    elif uses_generation_nodes and not selected_internal_generation_metrics:
        st.warning("prompt/generator 노드를 포함하면 AutoRAG generation 메트릭을 최소 1개 선택해야 합니다.")
    elif uses_generation_objectives and "generator" not in active_nodes:
        st.warning("answer_relevancy/faithfulness를 평가하려면 generator 노드를 포함해야 합니다.")
    elif not st.session_state.get("m3_selected_evaluation_run_id"):
        st.warning("M2 baseline 비교를 위해 완료된 M2 평가를 선택해주세요.")
    elif not project_dir or not qa_data_path or not corpus_data_path:
        st.warning("모든 필수 경로를 입력해주세요.")
    else:
        try:
            # 1단계: 파이프라인 구성 생성
            config_request = {
                "nodes": serialize_node_selections(active_nodes),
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
                "evaluation_run_id": st.session_state.get("m3_selected_evaluation_run_id"),
                "experiment_id": experiment_id or "",
                "objective_metrics": selected_objective_metrics,
            }

            with st.spinner("최적화 작업 시작 중..."):
                opt_resp = m3_client.start_optimization(opt_request)

            task_id = opt_resp.get("data", {}).get("task_id", "")
            st.session_state["m3_task_id"] = task_id
            st.session_state["m3_report_data"] = None
            st.session_state["m3_last_run_node_selections"] = {
                item["node_type"]: {"modules": item["modules"]} for item in config_request["nodes"]
            }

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
        improvement_reference = report_data.get("improvement_reference")
        meets_target = report_data.get("meets_improvement_target", False)
        best_trial_display = f"ID {best_trial_id}" if best_trial_id is not None else "-"
        trial_comparisons = report_data.get("trial_comparisons", [])
        candidate_comparisons = report_data.get("candidate_comparisons", [])

        sum_col1.metric("총 Trial 수", total_trials)
        sum_col2.metric("최적 Trial ID", best_trial_display)
        sum_col3.metric(
            "성능 개선율",
            f"{improvement_rate:.1f}%" if improvement_rate is not None else "-",
        )
        sum_col4.metric("NFR-P06 달성", "달성" if meets_target else "미달")

        if improvement_reference:
            st.caption(improvement_reference)
        elif improvement_rate is None:
            st.warning(
                "비교 불가: baseline 또는 비교 가능한 최종 평가용 메트릭이 없어 성능 개선율을 계산할 수 없습니다."
            )

        if trial_comparisons:
            st.caption("아래 표는 이번 최적화에서 실제로 평가된 Trial 결과입니다.")
            st.caption("표 기준: 최종 평가용 메트릭 / 참고용 메트릭 / 선택 기준 평균")
            st.subheader("Trial별 조합 비교")
            trial_rows = []
            improvement_metric_names = report_data.get("improvement_metric_names", [])
            for row in trial_comparisons:
                node_configs_for_trial = row.get("node_configs", [])
                node_summary = " | ".join(
                    f"{node_config.get('node_type', '')}: {node_config.get('module_type', '')}"
                    for node_config in node_configs_for_trial
                )
                param_summary = " | ".join(
                    (
                        (
                            f"{node_config.get('node_type', '')}: "
                            + ", ".join(f"{key}={value}" for key, value in node_config.get("parameters", {}).items())
                        )
                        if node_config.get("parameters")
                        else f"{node_config.get('node_type', '')}: -"
                    )
                    for node_config in node_configs_for_trial
                )
                metric_scores = row.get("metrics", {})
                objective_scores, reference_scores = split_metric_scores(metric_scores, improvement_metric_names)
                avg_score = row.get("average_score")
                improvement_vs_worst = row.get("improvement_vs_worst_pct")
                trial_rows.append(
                    {
                        "Trial ID": row.get("trial_id"),
                        "노드 조합": node_summary or "-",
                        "파라미터": param_summary or "-",
                        "최종 평가용 메트릭": format_metric_scores(objective_scores),
                        "참고용 메트릭": format_metric_scores(reference_scores),
                        "선택 기준 평균": f"{avg_score:.4f}" if isinstance(avg_score, (int, float)) else "-",
                        "최저 Trial 대비 개선율": (
                            f"{improvement_vs_worst:.1f}%" if isinstance(improvement_vs_worst, (int, float)) else "-"
                        ),
                        "실행 시간(초)": row.get("duration_seconds", "-"),
                        "상태": row.get("status", "-"),
                        "최종 선택": "선택됨" if row.get("is_selected") else "-",
                    }
                )

            trial_df = pd.DataFrame(trial_rows)
            if not trial_df.empty:
                st.dataframe(trial_df, use_container_width=True, hide_index=True)

        if candidate_comparisons:
            with st.expander("참고: 노드별 후보 비교", expanded=False):
                comparison_rows = []
                for row in candidate_comparisons:
                    params = row.get("parameters", {})
                    metric_scores = row.get("metric_scores", {})
                    primary_metric = row.get("primary_metric_name") or next(iter(metric_scores), "")
                    primary_score = metric_scores.get(primary_metric) if primary_metric else None
                    params_str = ", ".join(f"{k}={v}" for k, v in params.items()) if params else "-"
                    all_scores_str = (
                        ", ".join(f"{key}={value:.4f}" for key, value in metric_scores.items())
                        if metric_scores
                        else "-"
                    )
                    improvement_vs_worst = row.get("improvement_vs_worst_pct")
                    comparison_rows.append(
                        {
                            "노드": row.get("node_type", ""),
                            "모듈": row.get("module_type", ""),
                            "파라미터": params_str,
                            "대표 메트릭": primary_metric or "-",
                            "대표 점수": f"{primary_score:.4f}" if isinstance(primary_score, (int, float)) else "-",
                            "최저 후보 대비 개선율": (
                                f"{improvement_vs_worst:.1f}%"
                                if isinstance(improvement_vs_worst, (int, float))
                                else "-"
                            ),
                            "전체 메트릭": all_scores_str,
                            "최종 선택": "선택됨" if row.get("is_selected") else "-",
                        }
                    )

                comparison_df = pd.DataFrame(comparison_rows)
                if not comparison_df.empty:
                    st.dataframe(comparison_df, use_container_width=True, hide_index=True)

        # 개선율 게이지 차트
        improvement_target_pct = report_data.get("improvement_target_pct", 5.0)
        gauge_fig = create_improvement_gauge(improvement_rate, improvement_target_pct)
        st.plotly_chart(gauge_fig, use_container_width=True)

        # Trial 비교 차트 (AC-2)
        node_configs = report_data.get("node_configs", [])
        if trial_comparisons:
            trials_for_chart = [
                {
                    "trial_id": row.get("trial_id"),
                    "metric_scores": row.get("metrics", {}),
                }
                for row in trial_comparisons
            ]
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
        suggested_testcases = report_data.get("suggested_testcases")
        if weak_points or suggested_testcases:
            st.caption("아래 피드백은 최종 Trial 기준 결과입니다.")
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

        if suggested_testcases:
            st.subheader("제안 테스트케이스")
            suggestion_rows = []
            for suggestion in suggested_testcases:
                suggestion_rows.append(
                    {
                        "테스트 유형": suggestion.get("test_type", ""),
                        "집중 영역": suggestion.get("focus_area", ""),
                        "설명": suggestion.get("description", ""),
                        "우선순위": suggestion.get("priority", ""),
                    }
                )
            suggestion_df = pd.DataFrame(suggestion_rows)
            st.dataframe(suggestion_df, use_container_width=True)
        elif suggested_testcases == []:
            st.info("제안 테스트케이스 데이터 없음: 최종 Trial 기준으로 추가 피드백이 생성되지 않았습니다.")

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
