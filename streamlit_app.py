import os
import sys
import json
from datetime import datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Streamlit Cloud에서 src/ 경로 접근 가능하게 설정
sys.path.insert(0, os.path.dirname(__file__))

# Gemini API 키 설정 (Streamlit Secrets 우선, .env 폴백)
def _setup_api_key():
    try:
        key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        from dotenv import load_dotenv
        load_dotenv()
        key = os.getenv("GEMINI_API_KEY", "")
    if key:
        os.environ["GEMINI_API_KEY"] = key
    return key

GEMINI_API_KEY = _setup_api_key()

st.set_page_config(
    page_title="한국 주식 AI 헤지펀드",
    page_icon="📈",
    layout="wide",
)

st.title("📈 한국 주식 AI 헤지펀드")

tab1, tab2 = st.tabs(["🔍 AI 분석", "📊 데이터 대시보드"])

with tab1:
    from src.utils.analysts import ANALYST_ORDER

    ANALYST_NAMES = [(display, key) for display, key in ANALYST_ORDER]

    with st.sidebar:
        st.header("⚙️ 분석 설정")

        tickers_input = st.text_input(
            "종목 입력 (쉼표 구분, 한글명)",
            value="삼성전자,SK하이닉스",
            help="예: 삼성전자,SK하이닉스,카카오",
        )

        col1, col2 = st.columns(2)
        with col1:
            start_date = st.date_input(
                "시작일",
                value=datetime.now() - timedelta(days=90),
            )
        with col2:
            end_date = st.date_input(
                "종료일",
                value=datetime.now(),
            )

        selected_analysts = st.multiselect(
            "애널리스트 선택",
            options=[key for _, key in ANALYST_NAMES],
            default=[key for _, key in ANALYST_NAMES],
            format_func=lambda key: next(d for d, k in ANALYST_NAMES if k == key),
        )

        initial_cash = st.number_input(
            "초기 자금 (KRW)",
            value=100_000_000,
            step=10_000_000,
            format="%d",
        )

        run_button = st.button("🚀 분석 시작", use_container_width=True, type="primary")

    # 메인 영역 플레이스홀더
    st.info("사이드바에서 종목과 애널리스트를 선택한 후 '분석 시작'을 누르세요.")

with tab2:
    st.write("탭 2 준비 중")
