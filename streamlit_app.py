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


@st.cache_data(ttl=3600)
def _fetch_prices(code: str, market: str, start: str, end: str) -> pd.DataFrame:
    """주가 데이터 조회 (1시간 캐시)"""
    import src.tools.kr_api as kr_api
    kr_api.register_ticker_market(code, market)
    return kr_api.get_price_data(code, start, end)


@st.cache_data(ttl=3600)
def _fetch_metrics(code: str, market: str, end: str) -> dict:
    """재무지표 조회 (1시간 캐시)"""
    import src.tools.kr_api as kr_api
    kr_api.register_ticker_market(code, market)
    metrics_list = kr_api.get_financial_metrics(code, end)
    if not metrics_list:
        return {}
    m = metrics_list[0]
    return {
        "시가총액(조)": round(m.market_cap / 1e12, 1) if m.market_cap else None,
        "PER": round(m.price_to_earnings_ratio, 2) if m.price_to_earnings_ratio else None,
        "PBR": round(m.price_to_book_ratio, 2) if m.price_to_book_ratio else None,
        "영업이익률": f"{m.operating_margin:.1%}" if m.operating_margin else None,
        "ROE": f"{m.return_on_equity:.1%}" if m.return_on_equity else None,
        "부채비율": round(m.debt_to_equity, 1) if m.debt_to_equity else None,
    }


@st.cache_data(ttl=3600)
def _fetch_line_items(code: str, market: str, end: str) -> pd.DataFrame:
    """재무제표 라인아이템 조회 (1시간 캐시)"""
    import src.tools.kr_api as kr_api
    kr_api.register_ticker_market(code, market)
    items = kr_api.search_line_items(
        code,
        ["Total Revenue", "Operating Income", "Net Income"],
        end,
        limit=5,
    )
    if not items:
        return pd.DataFrame()
    rows = []
    for item in items:
        extra = item.__pydantic_extra__ or {}
        rows.append({
            "기간": item.report_period,
            "매출": extra.get("Total Revenue"),
            "영업이익": extra.get("Operating Income"),
            "순이익": extra.get("Net Income"),
        })
    return pd.DataFrame(rows)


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
    st.subheader("종목 입력")
    dash_input = st.text_input(
        "비교할 종목 (쉼표 구분, 최대 5개)",
        value="삼성전자,SK하이닉스",
        key="dashboard_tickers",
    )
    col_start, col_end, col_btn = st.columns([2, 2, 1])
    with col_start:
        dash_start = st.date_input("시작일", value=datetime.now() - timedelta(days=180), key="dash_start")
    with col_end:
        dash_end = st.date_input("종료일", value=datetime.now(), key="dash_end")
    with col_btn:
        st.write("")
        st.write("")
        dash_run = st.button("📊 조회", use_container_width=True)

    if dash_run:
        names = [n.strip() for n in dash_input.split(",") if n.strip()][:5]
        stock_list = _get_stock_list()
        codes, errors = resolve_names_to_codes(names)

        if errors:
            for e in errors:
                st.error(e)
            st.stop()

        # 주가 차트
        st.subheader("📈 주가 차트")
        fig = go.Figure()
        for code in codes:
            market = next((m for _, (c, m) in stock_list.items() if c == code), "KOSPI")
            name = next((n for n, (c, _) in stock_list.items() if c == code), code)
            df_price = _fetch_prices(code, market, str(dash_start), str(dash_end))
            if not df_price.empty:
                fig.add_trace(go.Scatter(
                    x=df_price.index,
                    y=df_price["close"],
                    mode="lines",
                    name=name,
                ))
        fig.update_layout(
            xaxis_title="날짜",
            yaxis_title="종가 (KRW)",
            hovermode="x unified",
            height=400,
        )
        st.plotly_chart(fig, use_container_width=True)

        # 재무지표 비교 테이블
        st.subheader("📋 재무지표 비교")
        metrics_rows = {}
        for code in codes:
            market = next((m for _, (c, m) in stock_list.items() if c == code), "KOSPI")
            name = next((n for n, (c, _) in stock_list.items() if c == code), code)
            metrics_rows[name] = _fetch_metrics(code, market, str(dash_end))

        if metrics_rows:
            df_metrics = pd.DataFrame(metrics_rows).T
            st.dataframe(df_metrics, use_container_width=True)

        st.session_state["dashboard_codes"] = codes
        st.session_state["dashboard_stock_list"] = stock_list
        st.session_state["dashboard_end"] = str(dash_end)

# 재무제표 추이 (selectbox가 바뀔 때도 re-render)
if "dashboard_codes" in st.session_state:
    st.subheader("📊 재무제표 추이")
    dash_codes = st.session_state["dashboard_codes"]
    dash_sl = st.session_state["dashboard_stock_list"]
    dash_end_str = st.session_state["dashboard_end"]

    if dash_codes:
        selected_code = st.selectbox(
            "종목 선택",
            options=dash_codes,
            format_func=lambda c: next((n for n, (cd, _) in dash_sl.items() if cd == c), c),
            key="lineitem_selectbox",
        )
        sel_market = next((m for _, (c, m) in dash_sl.items() if c == selected_code), "KOSPI")
        df_li = _fetch_line_items(selected_code, sel_market, dash_end_str)

        if not df_li.empty:
            fig2 = go.Figure()
            for col in ["매출", "영업이익", "순이익"]:
                if col in df_li.columns and df_li[col].notna().any():
                    fig2.add_trace(go.Bar(
                        x=df_li["기간"],
                        y=df_li[col],
                        name=col,
                    ))
            fig2.update_layout(
                barmode="group",
                xaxis_title="기간",
                yaxis_title="금액 (KRW)",
                height=350,
            )
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("재무제표 데이터를 불러올 수 없습니다.")
