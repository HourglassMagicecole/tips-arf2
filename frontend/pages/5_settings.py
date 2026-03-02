"""설정 관리 Streamlit 페이지.

Story 5.1: 런타임 설정 조회 및 갱신.
- 현재 설정 표시 (API 키 마스킹)
- 설정 갱신 폼 (모델, API 키 등)

fatal_implications #9: DB/S3 직접 접근 금지. 모든 통신은 api_client 경유.
"""

import streamlit as st

from frontend.api_client import ApiClientError, SettingsApiClient

st.set_page_config(page_title="설정", layout="wide")
st.title("설정")

# API 클라이언트 초기화
settings_client = SettingsApiClient()

# ==============================================================================
# session_state 초기화 (AI-P1: settings_ 접두사)
# ==============================================================================
_SESSION_DEFAULTS = {
    "settings_loaded": False,
    "settings_data": {},
}
for key, default in _SESSION_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ==============================================================================
# 현재 설정 표시
# ==============================================================================
st.header("현재 설정")

try:
    result = settings_client.get_settings()
    current_settings = result.get("data", {})
    st.session_state["settings_data"] = current_settings
    st.session_state["settings_loaded"] = True

    col1, col2 = st.columns(2)
    with col1:
        st.write("**OpenAI API Key:**", current_settings.get("openai_api_key", "-"))
        st.write("**Anthropic API Key:**", current_settings.get("anthropic_api_key", "-"))
    with col2:
        st.write("**S3 Endpoint:**", current_settings.get("s3_endpoint_url", "-"))
        st.write("**Database URL:**", current_settings.get("database_url", "-"))
        st.write("**Log Level:**", current_settings.get("log_level", "-"))

    if "default_model" in current_settings:
        st.write("**기본 모델:**", current_settings["default_model"])

except ApiClientError as e:
    st.warning(f"설정 조회 실패: {e.message}")

# ==============================================================================
# 설정 갱신 폼
# ==============================================================================
st.header("설정 갱신")
st.caption("변경된 설정은 FastAPI 프로세스 메모리에만 적용됩니다. Celery Worker에는 반영되지 않습니다.")

with st.form("settings_form"):
    openai_key = st.text_input("OpenAI API Key (변경 시 입력)", type="password")
    anthropic_key = st.text_input("Anthropic API Key (변경 시 입력)", type="password")
    default_model = st.text_input("기본 모델 (예: gpt-4o)")
    s3_endpoint = st.text_input("S3 Endpoint URL")

    submitted = st.form_submit_button("설정 저장")

    if submitted:
        update_payload: dict = {}
        if openai_key:
            update_payload["openai_api_key"] = openai_key
        if anthropic_key:
            update_payload["anthropic_api_key"] = anthropic_key
        if default_model:
            update_payload["default_model"] = default_model
        if s3_endpoint:
            update_payload["s3_endpoint_url"] = s3_endpoint

        if not update_payload:
            st.warning("변경할 설정을 입력하세요.")
        else:
            try:
                result = settings_client.update_settings(update_payload)
                st.success(f"설정이 갱신되었습니다: {list(update_payload.keys())}")
            except ApiClientError as e:
                st.error(f"설정 갱신 실패: {e.message}")
