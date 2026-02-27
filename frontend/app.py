"""Streamlit 프론트엔드 진입점.

후속 Story에서 페이지별로 구현.
현재는 docker compose up 시 기동 확인용 최소 앱만 제공.
"""

import streamlit as st

st.set_page_config(
    page_title="tips-arf2",
    page_icon="🔬",
    layout="wide",
)

st.title("tips-arf2")
st.write("AI Agent 신뢰성 평가 및 최적화 프레임워크")
st.info("개발 환경 설정 완료. 후속 Story에서 각 모듈을 구현합니다.")
