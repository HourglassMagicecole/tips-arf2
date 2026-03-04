"""M1 합성데이터 생성 Streamlit 페이지.

Story 2.7: 테스트케이스 생성, 품질 검증, M2 전달 UI.
fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
"""

import json
import time

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, M1ApiClient

st.set_page_config(page_title="합성데이터 생성", layout="wide")
st.title("합성데이터 생성")

# API 클라이언트 초기화
client = M1ApiClient()

# ==============================================================================
# session_state 초기화
# ==============================================================================
if "generation_result" not in st.session_state:
    st.session_state["generation_result"] = None
if "batch_task_id" not in st.session_state:
    st.session_state["batch_task_id"] = None
if "selected_template" not in st.session_state:
    st.session_state["selected_template"] = None
if "validation_result" not in st.session_state:
    st.session_state["validation_result"] = None
if "transfer_result" not in st.session_state:
    st.session_state["transfer_result"] = None
if "seed_data_path" not in st.session_state:
    st.session_state["seed_data_path"] = None
if "experiment_id" not in st.session_state:
    st.session_state["experiment_id"] = None
if "suite_name" not in st.session_state:
    st.session_state["suite_name"] = None
if "uploaded_file_key" not in st.session_state:
    st.session_state["uploaded_file_key"] = None

# ==============================================================================
# 실험 선택/생성 (폼 밖)
# ==============================================================================
st.subheader("실험 관리")

# 실험 목록 로드
experiments_list = []
try:
    exp_response = client.list_experiments()
    if exp_response.get("data"):
        experiments_list = exp_response["data"].get("experiments", [])
except ApiClientError as e:
    st.error(f"실험 목록 로드 실패: {e.message}")

# 새 실험 생성 섹션
col_new_exp1, col_new_exp2 = st.columns([3, 1])
with col_new_exp1:
    new_experiment_name = st.text_input("새 실험 이름", key="new_experiment_name")
with col_new_exp2:
    st.write("")  # 정렬용 빈칸
    st.write("")
    if st.button("새 실험 생성"):
        if new_experiment_name:
            try:
                result = client.create_experiment(new_experiment_name)
                st.success(f"실험 '{new_experiment_name}' 생성 완료")
                st.rerun()
            except ApiClientError as e:
                st.error(f"실험 생성 실패: {e.message}")
        else:
            st.warning("실험 이름을 입력해주세요")

# ==============================================================================
# 파일 업로드 (폼 밖 — st.form 내 file_uploader 제한 회피)
# ==============================================================================
st.subheader("시드 데이터 파일 업로드")
uploaded_file = st.file_uploader(
    "시드 데이터 파일",
    type=["txt", "pdf", "md", "json"],
    help="텍스트, PDF, 마크다운, JSON 파일 지원",
)
if uploaded_file is not None:
    # 이슈 2: 동일 파일 재업로드 방지 — name+size로 중복 확인
    file_key = f"{uploaded_file.name}_{uploaded_file.size}"
    if st.session_state.get("uploaded_file_key") != file_key:
        file_content = uploaded_file.read()
        try:
            upload_result = client.upload_seed_data(file_content, uploaded_file.name)
            s3_path = upload_result.get("data", {}).get("s3_path")
            if s3_path:
                st.session_state["seed_data_path"] = s3_path
                st.session_state["uploaded_file_key"] = file_key
                st.success(f"파일 업로드 완료: {uploaded_file.name}")
        except ApiClientError as e:
            st.session_state["seed_data_path"] = None
            st.session_state["uploaded_file_key"] = None
            st.error(f"파일 업로드 실패: {e.message}")
    else:
        st.info(f"이미 업로드된 파일: {uploaded_file.name}")
else:
    # 이슈 2: 파일 제거 시 seed_data_path도 클리어
    if st.session_state.get("uploaded_file_key") is not None:
        st.session_state["seed_data_path"] = None
        st.session_state["uploaded_file_key"] = None

# ==============================================================================
# 커스텀 템플릿 관리 (Story 2.8: AC-6)
# ==============================================================================

# session_state 초기화 (커스텀 템플릿 관리용)
if "editing_template_id" not in st.session_state:
    st.session_state["editing_template_id"] = None
if "confirm_delete_id" not in st.session_state:
    st.session_state["confirm_delete_id"] = None

with st.expander("커스텀 템플릿 관리"):
    # --- 새 템플릿 생성 폼 ---
    st.subheader("새 템플릿 생성")
    with st.form("create_template_form"):
        new_tmpl_name = st.text_input("템플릿 이름", key="new_tmpl_name")
        new_tmpl_agent_type = st.text_input("Agent 유형", key="new_tmpl_agent_type")
        new_tmpl_category = st.selectbox(
            "카테고리",
            options=["testing", "training", "security"],
            key="new_tmpl_category",
        )
        new_tmpl_prompt_template = st.text_area(
            "프롬프트 템플릿 (prompt_template)",
            key="new_tmpl_prompt_template",
        )
        new_tmpl_parameters = st.text_area(
            "파라미터 (JSON 형식, 선택사항)",
            key="new_tmpl_parameters",
            help='예: {"default_qa_count": 50}',
        )
        create_submitted = st.form_submit_button("생성")

    if create_submitted:
        if not new_tmpl_name:
            st.warning("템플릿 이름을 입력해주세요")
        elif not new_tmpl_agent_type:
            st.warning("Agent 유형을 입력해주세요")
        elif not new_tmpl_prompt_template:
            st.warning("프롬프트 템플릿을 입력해주세요")
        else:
            params = None
            if new_tmpl_parameters:
                try:
                    params = json.loads(new_tmpl_parameters)
                except json.JSONDecodeError:
                    st.error("파라미터는 유효한 JSON 형식이어야 합니다")
                    params = "INVALID"

            if params != "INVALID":
                try:
                    create_req = {
                        "name": new_tmpl_name,
                        "agent_type": new_tmpl_agent_type,
                        "category": new_tmpl_category,
                        "prompt_template": new_tmpl_prompt_template,
                    }
                    if params is not None:
                        create_req["parameters"] = params
                    result = client.create_template(create_req)
                    st.success(f"템플릿 '{new_tmpl_name}' 생성 완료!")
                    st.rerun()
                except ApiClientError as e:
                    st.error(f"템플릿 생성 실패: {e.message}")

    st.divider()

    # --- 기존 템플릿 목록 표시 ---
    st.subheader("기존 템플릿 목록")
    all_templates_for_mgmt = []
    try:
        all_tmpl_response = client.list_templates()
        if all_tmpl_response.get("data"):
            all_templates_for_mgmt = all_tmpl_response["data"].get("templates", [])
    except ApiClientError as e:
        st.error(f"템플릿 목록 로드 실패: {e.message}")

    for tmpl in all_templates_for_mgmt:
        tmpl_id = tmpl.get("id", "")
        tmpl_name = tmpl.get("name", "Unknown")
        tmpl_is_default = tmpl.get("is_default", False)
        tmpl_agent_type = tmpl.get("agent_type", "")
        tmpl_category = tmpl.get("category", "")

        with st.container():
            col_info, col_actions = st.columns([3, 1])
            with col_info:
                badge = "[기본]" if tmpl_is_default else "[커스텀]"
                st.markdown(f"**{badge} {tmpl_name}** — {tmpl_agent_type} / {tmpl_category}")
            with col_actions:
                if not tmpl_is_default:
                    btn_col1, btn_col2 = st.columns(2)
                    with btn_col1:
                        if st.button("수정", key=f"edit_{tmpl_id}"):
                            st.session_state["editing_template_id"] = tmpl_id
                    with btn_col2:
                        if st.button("삭제", key=f"del_{tmpl_id}"):
                            st.session_state["confirm_delete_id"] = tmpl_id
                else:
                    st.caption("(기본 — 수정/삭제 불가)")

            # 수정 폼 (인라인)
            if st.session_state.get("editing_template_id") == tmpl_id:
                with st.form(f"edit_form_{tmpl_id}"):
                    edit_name = st.text_input("이름", value=tmpl_name, key=f"edit_name_{tmpl_id}")
                    edit_agent_type = st.text_input(
                        "Agent 유형", value=tmpl_agent_type, key=f"edit_agent_{tmpl_id}"
                    )
                    edit_category = st.selectbox(
                        "카테고리",
                        options=["testing", "training", "security"],
                        index=["testing", "training", "security"].index(tmpl_category)
                        if tmpl_category in ["testing", "training", "security"]
                        else 0,
                        key=f"edit_cat_{tmpl_id}",
                    )
                    edit_prompt = st.text_area(
                        "프롬프트 템플릿",
                        value=tmpl.get("prompt_template", ""),
                        key=f"edit_prompt_{tmpl_id}",
                    )
                    edit_params = st.text_area(
                        "파라미터 (JSON)",
                        value=json.dumps(tmpl.get("parameters") or {}, ensure_ascii=False, indent=2)
                        if tmpl.get("parameters")
                        else "",
                        key=f"edit_params_{tmpl_id}",
                    )
                    edit_col1, edit_col2 = st.columns(2)
                    with edit_col1:
                        save_btn = st.form_submit_button("저장")
                    with edit_col2:
                        cancel_btn = st.form_submit_button("취소")

                if cancel_btn:
                    st.session_state["editing_template_id"] = None
                    st.rerun()
                if save_btn:
                    update_req = {}
                    if edit_name != tmpl_name:
                        update_req["name"] = edit_name
                    if edit_agent_type != tmpl_agent_type:
                        update_req["agent_type"] = edit_agent_type
                    if edit_category != tmpl_category:
                        update_req["category"] = edit_category
                    if edit_prompt != tmpl.get("prompt_template", ""):
                        update_req["prompt_template"] = edit_prompt
                    if edit_params:
                        try:
                            update_req["parameters"] = json.loads(edit_params)
                        except json.JSONDecodeError:
                            st.error("파라미터는 유효한 JSON 형식이어야 합니다")
                            update_req = None

                    if update_req is not None:
                        if not update_req:
                            st.info("변경된 내용이 없습니다")
                        else:
                            try:
                                client.update_template(tmpl_id, update_req)
                                st.success("템플릿 수정 완료!")
                                st.session_state["editing_template_id"] = None
                                st.rerun()
                            except ApiClientError as e:
                                st.error(f"템플릿 수정 실패: {e.message}")

            # 삭제 확인
            if st.session_state.get("confirm_delete_id") == tmpl_id:
                st.warning(f"정말로 '{tmpl_name}' 템플릿을 삭제하시겠습니까?")
                confirm_col1, confirm_col2 = st.columns(2)
                with confirm_col1:
                    if st.button("확인 삭제", key=f"confirm_del_{tmpl_id}"):
                        try:
                            client.delete_template(tmpl_id)
                            st.success(f"'{tmpl_name}' 삭제 완료!")
                            st.session_state["confirm_delete_id"] = None
                            st.rerun()
                        except ApiClientError as e:
                            st.error(f"삭제 실패: {e.message}")
                with confirm_col2:
                    if st.button("취소", key=f"cancel_del_{tmpl_id}"):
                        st.session_state["confirm_delete_id"] = None
                        st.rerun()

# ==============================================================================
# 템플릿 목록 로드
# ==============================================================================
templates = []
try:
    tmpl_response = client.list_templates()
    if tmpl_response.get("data"):
        templates = tmpl_response["data"].get("templates", [])
except ApiClientError as e:
    st.error(f"템플릿 로드 실패: {e.message}")

# ==============================================================================
# 생성 조건 입력 폼
# ==============================================================================
st.subheader("생성 조건")

with st.form("generation_form"):
    # 실험 선택
    experiment_options = [""] + [f"{exp['name']} ({exp['id']})" for exp in experiments_list]
    experiment_ids = [""] + [exp["id"] for exp in experiments_list]
    selected_exp_idx = st.selectbox(
        "기존 실험 선택",
        options=range(len(experiment_options)),
        format_func=lambda i: experiment_options[i] if experiment_options[i] else "실험을 선택하세요",
    )

    # TestSuite 이름
    suite_name = st.text_input(
        "TestSuite 이름",
        placeholder="예: 역량진단_testing_v1",
    )

    # Agent 유형 필터
    agent_type = st.selectbox(
        "Agent 유형",
        options=["전체", "역량진단", "상담", "학습멘토"],
        index=0,
    )

    # 템플릿 선택
    # agent_type으로 필터링
    if agent_type and agent_type != "전체":
        filtered_templates = [t for t in templates if t.get("agent_type") == agent_type]
    else:
        filtered_templates = templates

    template_names = [t.get("name", "Unknown") for t in filtered_templates]
    template_ids = [t.get("id", "") for t in filtered_templates]

    if template_names:
        # 이슈 5: session_state["selected_template"] 활용
        default_idx = 0
        saved_tmpl = st.session_state.get("selected_template")
        if saved_tmpl and saved_tmpl in template_ids:
            default_idx = template_ids.index(saved_tmpl)
        selected_tmpl_idx = st.selectbox(
            "템플릿",
            options=range(len(template_names)),
            format_func=lambda i: template_names[i],
            index=default_idx,
        )
    else:
        st.info("사용 가능한 템플릿이 없습니다.")
        selected_tmpl_idx = None

    # 테스트 타입 (소문자 enum 값)
    test_types = st.multiselect(
        "테스트 타입",
        options=["testing", "training", "security"],
        default=["testing"],
    )

    # 시드 데이터 텍스트 입력
    seed_text = st.text_area(
        "시드 데이터 (텍스트 입력)",
        help="파일 업로드를 하지 않은 경우 여기에 직접 입력할 수 있습니다.",
    )

    # 도메인 조건
    domain_category = st.selectbox(
        "도메인 카테고리",
        options=["", "금융", "의료", "교육", "기술", "기타"],
        index=0,
    )
    domain_description = st.text_area(
        "도메인 설명",
        placeholder="도메인에 대한 상세 설명을 입력하세요",
    )

    # 질문 수
    num_questions = st.number_input(
        "생성할 질문 수",
        min_value=1,
        max_value=1000,
        value=50,
        step=10,
    )

    # 난이도 분포 슬라이더
    st.write("**난이도 분포** (합이 1.0이어야 합니다)")
    easy = st.slider("쉬운 난이도 비율", 0.0, 1.0, 0.3, 0.05)
    medium = st.slider("보통 난이도 비율", 0.0, 1.0, 0.5, 0.05)
    hard = st.slider("어려운 난이도 비율", 0.0, 1.0, 0.2, 0.05)

    # 언어
    language = st.selectbox("언어", options=["ko", "en"], index=0)

    # 제출 버튼
    submitted = st.form_submit_button("생성 시작")

# ==============================================================================
# 폼 제출 처리
# ==============================================================================
if submitted:
    # 필수 검증
    if not suite_name:
        st.warning("TestSuite 이름을 입력해주세요")
    elif selected_exp_idx == 0:
        st.warning("실험을 선택해주세요")
    elif not test_types:
        st.warning("테스트 타입을 하나 이상 선택해주세요")
    elif selected_tmpl_idx is None:
        st.warning("사용 가능한 템플릿이 없습니다. 템플릿을 먼저 등록해주세요.")
    else:
        # 난이도 분포 합계 검증
        total_difficulty = easy + medium + hard
        if abs(total_difficulty - 1.0) > 0.01:
            st.warning(f"난이도 분포 합이 1.0이어야 합니다 (현재: {total_difficulty:.2f})")
        else:
            # 실험 ID 저장
            experiment_id = experiment_ids[selected_exp_idx]
            st.session_state["experiment_id"] = experiment_id
            st.session_state["suite_name"] = suite_name
            # 이슈 5: 선택한 템플릿 ID를 session_state에 저장
            st.session_state["selected_template"] = template_ids[selected_tmpl_idx]

            # 시드 데이터 경로 확보
            seed_data_path = st.session_state.get("seed_data_path")

            # 파일 업로드와 텍스트 입력 모두 있는 경우
            if seed_data_path and seed_text:
                st.info("파일 업로드가 우선 적용됩니다. 텍스트 입력은 무시됩니다.")
            elif not seed_data_path and seed_text:
                # 텍스트만 있는 경우: bytes로 변환하여 업로드
                try:
                    upload_result = client.upload_seed_data(seed_text.encode("utf-8"), "seed_text.txt")
                    seed_data_path = upload_result.get("data", {}).get("s3_path")
                except ApiClientError as e:
                    st.error(f"시드 데이터 업로드 실패: {e.message}")
                    seed_data_path = None
            elif not seed_data_path and not seed_text:
                st.warning("시드 데이터를 입력하거나 파일을 업로드해주세요")
                seed_data_path = None

            if seed_data_path:
                template_id = template_ids[selected_tmpl_idx]
                difficulty_distribution = {
                    "easy": round(easy, 2),
                    "medium": round(medium, 2),
                    "hard": round(hard, 2),
                }

                try:
                    if len(test_types) == 1:
                        # 단건 생성
                        request = {
                            "template_id": template_id,
                            "test_type": test_types[0],
                            "num_questions": num_questions,
                            "difficulty_distribution": difficulty_distribution,
                            "domain": domain_category if domain_category else None,
                            "domain_description": domain_description if domain_description else None,
                            "seed_data_path": seed_data_path,
                            "language": language,
                        }
                        with st.spinner("테스트케이스 생성 중..."):
                            gen_result = client.generate_test_cases(request)
                        if gen_result.get("data"):
                            st.session_state["generation_result"] = gen_result["data"]
                            st.success("생성 완료!")
                    else:
                        # 배치 생성 (테스트 타입 2개 이상)
                        items = []
                        for tt in test_types:
                            items.append(
                                {
                                    "template_id": template_id,
                                    "test_type": tt,
                                    "num_questions": num_questions,
                                    "difficulty_distribution": difficulty_distribution,
                                    "domain": domain_category if domain_category else None,
                                    "domain_description": domain_description if domain_description else None,
                                    "seed_data_path": seed_data_path,
                                    "language": language,
                                }
                            )
                        batch_request = {
                            "experiment_id": experiment_id,
                            "suite_name": suite_name,
                            "items": items,
                        }
                        batch_response = client.start_batch_generation(batch_request)
                        task_id = batch_response.get("data", {}).get("task_id")

                        if task_id:
                            st.session_state["batch_task_id"] = task_id
                            progress_bar = st.progress(0, text="배치 생성 준비 중...")
                            while True:
                                progress = client.get_batch_progress(task_id)
                                progress_data = progress.get("data", {})
                                percent = progress_data.get("progress_percent", 0.0)
                                status = progress_data.get("status", "PENDING")
                                progress_bar.progress(
                                    min(percent / 100.0, 1.0),
                                    text=f"진행률: {percent}%",
                                )
                                if status == "SUCCESS":
                                    batch_result = progress_data.get("result") or {}
                                    # BatchResultResponse에는 test_cases가 없으므로
                                    # 배치 결과를 generation_result에 저장할 때
                                    # test_cases 빈 배열을 명시하여 결과 섹션에서 분기
                                    if "test_cases" not in batch_result:
                                        batch_result["test_cases"] = []
                                    st.session_state["generation_result"] = batch_result
                                    st.success("배치 생성 완료!")
                                    break
                                elif status == "FAILURE":
                                    error_msg = progress_data.get("error", "알 수 없는 오류")
                                    st.error(f"배치 생성 실패: {error_msg}")
                                    break
                                time.sleep(2)
                except ApiClientError as e:
                    st.error(f"생성 실패: {e.message}")

# ==============================================================================
# 결과 표시 (AC-3)
# ==============================================================================
gen_data = st.session_state.get("generation_result")
if gen_data:
    st.subheader("생성 결과")

    # test_cases 추출
    test_cases = gen_data.get("test_cases", [])

    # 이슈 1: 배치 결과(BatchResultResponse)에는 test_cases가 없으므로
    # 배치 요약 정보가 있으면 먼저 표시
    batch_suite_id = gen_data.get("suite_id")
    batch_total_cases = gen_data.get("total_cases")
    if batch_suite_id and not test_cases:
        # 배치 완료 결과 — test_cases는 S3에 저장됨 (요약만 표시)
        st.info(f"배치 생성 완료: Suite ID {str(batch_suite_id)[:8]}..., " f"총 {batch_total_cases}건 생성됨")
        gen_time = gen_data.get("generation_time_seconds", 0)
        llm_time = gen_data.get("llm_time_seconds", 0)
        cost = gen_data.get("estimated_cost_usd")
        col1, col2, col3 = st.columns(3)
        col1.metric("생성 건수", batch_total_cases)
        col2.metric("처리 시간", f"{gen_time * 1000:.0f}ms")
        col3.metric("LLM 시간", f"{llm_time * 1000:.0f}ms")
        if cost is not None:
            st.caption(f"추정 비용: ${cost:.4f}")
        st.divider()
        st.info(
            "배치 생성 시 TestSuite가 자동으로 생성됩니다. "
            "M2 테스트 실행 페이지에서 해당 Suite를 선택하여 테스트를 실행할 수 있습니다."
        )

    elif test_cases:
        # 단건 생성 결과 — test_cases 테이블 표시
        # 성능 지표
        gen_time = gen_data.get("generation_time_seconds", 0)
        llm_time = gen_data.get("llm_time_seconds", 0)

        st.subheader("성능 지표")
        col1, col2, col3 = st.columns(3)
        col1.metric("생성 건수", len(test_cases))
        col2.metric("시스템 처리", f"{gen_time * 1000:.0f}ms")
        col3.metric("LLM 호출", f"{llm_time * 1000:.0f}ms")

        # 건당 소요 시간 (wall clock 기준 — 병렬 실행 반영)
        # gen_time = system-only time (전체 - LLM), llm_time = LLM wall clock
        n_items = len(test_cases)
        if n_items > 0 and llm_time > 0:
            wall_llm_per_item = llm_time / n_items
            wall_sys_per_item = gen_time / n_items

            mc1, mc2 = st.columns(2)
            mc1.metric("건당 LLM 호출", f"{wall_llm_per_item * 1000:.0f}ms")
            mc2.metric("건당 시스템 처리", f"{wall_sys_per_item * 1_000_000:.0f}μs")

        st.divider()

        # 요약 통계
        total = len(test_cases)
        passed = sum(1 for tc in test_cases if tc.get("validation_status") == "PASSED")
        failed = sum(1 for tc in test_cases if tc.get("validation_status") == "FAILED")
        pending = total - passed - failed

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("전체", total)
        col2.metric("통과 (PASSED)", passed)
        col3.metric("실패 (FAILED)", failed)
        col4.metric("대기 (PENDING)", pending)

        # 이슈 4: validation_status 색상 표시 (이모지 prefix)
        def _status_display(status: str) -> str:
            """검증 상태에 이모지 prefix를 추가한다."""
            status_map = {
                "PASSED": "\u2705 PASSED",
                "FAILED": "\u274c FAILED",
                "PENDING": "\u23f3 PENDING",
            }
            return status_map.get(status, status)

        # DataFrame 생성
        df = pd.DataFrame(
            [
                {
                    "ID": str(tc.get("id", ""))[:8],
                    "질문": str(tc.get("input", {}).get("query", "")),
                    "답변": str(tc.get("expected_output", {}).get("response", "")),
                    "타입": tc.get("test_type", ""),
                    "상태": _status_display(tc.get("validation_status", "PENDING")),
                    "난이도": (
                        tc.get("metadata", {}).get("difficulty", "-") if isinstance(tc.get("metadata"), dict) else "-"
                    ),
                }
                for tc in test_cases
            ]
        )
        st.dataframe(
            df,
            use_container_width=True,
            height=min(len(df) * 35 + 38, 600),
            column_config={
                "ID": st.column_config.TextColumn(width="small"),
                "질문": st.column_config.TextColumn(width="large"),
                "답변": st.column_config.TextColumn(width="large"),
                "타입": st.column_config.TextColumn(width="small"),
                "상태": st.column_config.TextColumn(width="small"),
                "난이도": st.column_config.TextColumn(width="small"),
            },
        )

        # 품질 검증 버튼
        # 이슈 3: PENDING 상태인 케이스만 필터링하여 검증
        pending_cases = [tc for tc in test_cases if tc.get("validation_status", "PENDING") == "PENDING"]
        if pending_cases and st.button("품질 검증 실행"):
            try:
                with st.spinner("품질 검증 중..."):
                    validate_result = client.validate_test_cases({"test_cases": pending_cases})
                if validate_result.get("data"):
                    st.session_state["validation_result"] = validate_result["data"]
                    # 결과 갱신: 검증된 케이스로 PENDING 케이스를 교체
                    validated = validate_result["data"].get("validated_cases", [])
                    if validated:
                        validated_ids = {str(vc.get("id")) for vc in validated}
                        # PENDING이 아닌 기존 케이스 유지 + 검증 결과로 교체
                        updated_cases = [tc for tc in test_cases if str(tc.get("id")) not in validated_ids]
                        updated_cases.extend(validated)
                        st.session_state["generation_result"]["test_cases"] = updated_cases
                    st.success("품질 검증 완료!")
                    st.rerun()
            except ApiClientError as e:
                st.error(f"품질 검증 실패: {e.message}")
        elif not pending_cases and pending == 0:
            st.info("검증 대상이 없습니다")

        # M2 전달 버튼
        if st.button("테스트 실행으로 전달"):
            experiment_id = st.session_state.get("experiment_id")
            suite_name_val = st.session_state.get("suite_name")
            if not experiment_id or not suite_name_val:
                st.warning("실험과 TestSuite 이름이 설정되어야 합니다.")
            else:
                try:
                    transfer_request = {
                        "experiment_id": experiment_id,
                        "suite_name": suite_name_val,
                        "test_cases": test_cases,
                    }
                    with st.spinner("M2로 전달 중..."):
                        transfer_result = client.transfer_to_m2(transfer_request)
                    if transfer_result.get("data"):
                        tr_data = transfer_result["data"]
                        st.session_state["transfer_result"] = tr_data
                        total_received = tr_data.get("total_received", 0)
                        total_passed = tr_data.get("total_passed", 0)
                        total_excluded = tr_data.get("total_excluded", 0)
                        st.success(
                            f"M2로 {total_passed}건 전달 완료 " f"(원본 {total_received}건 중 {total_excluded}건 제외)"
                        )
                except ApiClientError as e:
                    st.error(f"M2 전달 실패: {e.message}")
    else:
        st.info("생성된 테스트케이스가 없습니다.")
