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


@st.cache_data(ttl=86400)
def _get_stock_list():
    """종목 목록 로드 (하루 캐시)"""
    from src.tools.kr_name_lookup import load_kr_stock_list
    return load_kr_stock_list()


def resolve_names_to_codes(names: list[str]) -> tuple[list[str], list[str]]:
    """
    한글 종목명 리스트를 코드 리스트로 변환.
    Returns: (codes, errors) — errors는 찾지 못한 이름 리스트
    """
    from src.tools.kr_name_lookup import name_to_code, find_candidates
    import src.tools.kr_api as kr_api

    stock_list = _get_stock_list()
    codes = []
    errors = []

    for name in names:
        result = name_to_code(name.strip(), stock_list)
        if result:
            code, market = result
            kr_api.register_ticker_market(code, market)
            codes.append(code)
        else:
            candidates = find_candidates(name.strip(), stock_list)
            if candidates:
                errors.append(
                    f"**'{name}'** 을(를) 찾을 수 없습니다. "
                    f"후보: {', '.join(c[0] for c in candidates[:5])}"
                )
            else:
                errors.append(f"**'{name}'** 종목을 찾을 수 없습니다.")

    return codes, errors


def _render_analysis_result(result: dict, codes: list[str]):
    """분석 결과 렌더링"""
    decisions = result.get("decisions") or {}
    analyst_signals = result.get("analyst_signals") or {}

    st.subheader("📊 매매 신호")

    # 종목별 애널리스트 신호 테이블
    rows = []
    for agent_key, signals_by_ticker in analyst_signals.items():
        if agent_key == "risk_management_agent":
            continue
        agent_display = agent_key.replace("_agent", "").replace("_", " ").title()
        for ticker, sig in signals_by_ticker.items():
            rows.append({
                "종목": ticker,
                "애널리스트": agent_display,
                "신호": sig.get("signal", "").upper(),
                "신뢰도": f"{sig.get('confidence', 0):.0%}",
            })

    if rows:
        df_signals = pd.DataFrame(rows)

        def color_signal(val):
            colors = {"BULLISH": "color: green", "BEARISH": "color: red", "NEUTRAL": "color: orange"}
            return colors.get(val, "")

        st.dataframe(
            df_signals.style.map(color_signal, subset=["신호"]),
            use_container_width=True,
            hide_index=True,
        )

    # 애널리스트별 추론 펼쳐보기
    st.subheader("🧠 애널리스트 추론")
    for agent_key, signals_by_ticker in analyst_signals.items():
        if agent_key == "risk_management_agent":
            continue
        agent_display = agent_key.replace("_agent", "").replace("_", " ").title()
        with st.expander(agent_display):
            for ticker, sig in signals_by_ticker.items():
                st.markdown(f"**{ticker}** — {sig.get('signal','').upper()} ({sig.get('confidence',0):.0%})")
                reasoning = sig.get("reasoning", "")
                if isinstance(reasoning, dict):
                    reasoning = json.dumps(reasoning, ensure_ascii=False, indent=2)
                st.markdown(str(reasoning))

    # 포트폴리오 결정
    if decisions is None:
        st.warning("⚠️ LLM이 유효한 포트폴리오 결정을 반환하지 않았습니다.")
    elif decisions:
        st.subheader("💼 포트폴리오 결정")
        dec_rows = []
        for ticker, dec in decisions.items():
            dec_rows.append({
                "종목": ticker,
                "액션": dec.get("action", "").upper(),
                "수량": dec.get("quantity", 0),
                "신뢰도": f"{dec.get('confidence', 0):.0%}",
                "사유": str(dec.get("reasoning", ""))[:100],
            })
        st.dataframe(pd.DataFrame(dec_rows), use_container_width=True, hide_index=True)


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

    # 분석 결과 표시
    if run_button:
        if not GEMINI_API_KEY:
            st.error("GEMINI_API_KEY가 설정되지 않았습니다. .streamlit/secrets.toml을 확인하세요.")
            st.stop()

        names = [n.strip() for n in tickers_input.split(",") if n.strip()]
        if not names:
            st.error("종목을 입력하세요.")
            st.stop()

        codes, errors = resolve_names_to_codes(names)

        if errors:
            for e in errors:
                st.error(e)
            st.stop()

        portfolio = {
            "cash": float(initial_cash),
            "margin_requirement": 0.0,
            "margin_used": 0.0,
            "positions": {
                code: {
                    "long": 0,
                    "short": 0,
                    "long_cost_basis": 0.0,
                    "short_cost_basis": 0.0,
                    "short_margin_used": 0.0,
                }
                for code in codes
            },
            "realized_gains": {
                code: {"long": 0.0, "short": 0.0}
                for code in codes
            },
        }

        if not selected_analysts:
            st.error("애널리스트를 1명 이상 선택하세요.")
            st.stop()

        with st.status("분석 중...", expanded=True) as status:
            st.write(f"종목: {', '.join(codes)}")
            st.write(f"기간: {start_date} ~ {end_date}")
            st.write(f"애널리스트: {len(selected_analysts)}명")

            try:
                from src.main import run_hedge_fund
                result = run_hedge_fund(
                    tickers=codes,
                    start_date=str(start_date),
                    end_date=str(end_date),
                    portfolio=portfolio,
                    show_reasoning=True,
                    selected_analysts=selected_analysts,
                    model_name="gemini-2.5-flash",
                    model_provider="Google",
                )
                st.session_state["analysis_result"] = result
                st.session_state["analysis_codes"] = codes
                status.update(label="✅ 분석 완료!", state="complete")
            except Exception as e:
                status.update(label="❌ 분석 실패", state="error")
                st.exception(e)
                st.stop()

    # 결과 표시 (세션에 결과 있으면)
    if "analysis_result" in st.session_state:
        result = st.session_state["analysis_result"]
        codes = st.session_state.get("analysis_codes", [])
        _render_analysis_result(result, codes)
    else:
        st.info("사이드바에서 종목과 애널리스트를 선택한 후 '분석 시작'을 누르세요.")

with tab2:
    st.write("탭 2 준비 중")
