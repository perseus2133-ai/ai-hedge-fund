# Streamlit 한국 주식 대시보드 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 한국 주식 AI 헤지펀드 분석 결과를 Streamlit으로 시각화하고 Streamlit Cloud(perseus2133-ai/ai-hedge-fund)에 배포한다.

**Architecture:** 단일 `streamlit_app.py`가 기존 `src/` 코드를 직접 import해서 사용. 탭 2개(AI 분석 / 데이터 대시보드)로 구성. Gemini 2.5 Flash 모델 고정, API 키는 Streamlit Secrets.

**Tech Stack:** streamlit, plotly, pykrx, yfinance, langchain-google-genai, langgraph

---

## 파일 구조

| 파일 | 상태 | 역할 |
|------|------|------|
| `requirements.txt` | 신규 | Streamlit Cloud 의존성 |
| `.streamlit/secrets.toml` | 신규 (gitignore) | 로컬 개발용 API 키 |
| `streamlit_app.py` | 신규 | 앱 진입점 + 탭 1(AI 분석) + 탭 2(대시보드) |
| `.gitignore` | 수정 | `.streamlit/secrets.toml` 추가 |

---

## Task 1: 프로젝트 설정

**Files:**
- Create: `requirements.txt`
- Create: `.streamlit/secrets.toml`
- Modify: `.gitignore`

- [ ] **Step 1: requirements.txt 생성**

`requirements.txt`:

```
streamlit>=1.32.0
plotly>=5.0.0
pykrx>=1.0.51
yfinance>=0.2.0
pandas>=2.1.0
numpy>=1.24.0
python-dotenv>=1.0.0
langchain>=0.3.7
langchain-core>=0.3.0
langchain-google-genai>=2.0.11
langgraph>=0.2.56
langchain-anthropic>=0.3.5
langchain-openai>=0.3.5
langchain-groq>=0.2.3
langchain-ollama>=0.3.6
tabulate>=0.9.0
colorama>=0.4.6
questionary>=2.1.0
rich>=13.9.4
python-dateutil>=2.8.0
```

- [ ] **Step 2: .streamlit 폴더 및 secrets.toml 생성**

`.streamlit/secrets.toml`:

```toml
GEMINI_API_KEY = "여기에_실제_키_입력"
```

- [ ] **Step 3: .gitignore에 secrets.toml 추가**

`.gitignore` 파일에서 `# Environment Variables` 섹션 아래에 추가:

```
.streamlit/secrets.toml
```

- [ ] **Step 4: streamlit 설치 확인**

```bash
cd "F:/11. 다운로드/문서/클로드 코딩/ai-hedge-fund"
python -m poetry add streamlit plotly
python -m poetry run python -c "import streamlit; print(streamlit.__version__)"
```

Expected: `1.xx.x` 버전 출력

- [ ] **Step 5: Commit**

```bash
git add requirements.txt .gitignore pyproject.toml poetry.lock
git commit -m "feat: add Streamlit and Plotly dependencies"
```

---

## Task 2: streamlit_app.py 뼈대 + 탭 1 사이드바

**Files:**
- Create: `streamlit_app.py`

- [ ] **Step 1: 앱 뼈대 작성**

`streamlit_app.py`:

```python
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
    st.write("탭 1 준비 중")

with tab2:
    st.write("탭 2 준비 중")
```

- [ ] **Step 2: 로컬 실행 확인**

```bash
cd "F:/11. 다운로드/문서/클로드 코딩/ai-hedge-fund"
python -m poetry run streamlit run streamlit_app.py
```

Expected: 브라우저에서 `http://localhost:8501` 열리고 "한국 주식 AI 헤지펀드" 제목 + 탭 2개 표시

- [ ] **Step 3: 탭 1 사이드바 구현**

`streamlit_app.py`의 `with tab1:` 블록을 아래로 교체:

```python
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
```

- [ ] **Step 4: 로컬 실행 확인**

```bash
python -m poetry run streamlit run streamlit_app.py
```

Expected: 사이드바에 종목 입력, 날짜, 애널리스트 멀티셀렉트, 초기자금, 버튼이 표시됨

- [ ] **Step 5: Commit**

```bash
git add streamlit_app.py
git commit -m "feat: add Streamlit app skeleton with tab1 sidebar"
```

---

## Task 3: 탭 1 — 분석 실행 및 결과 표시

**Files:**
- Modify: `streamlit_app.py`

- [ ] **Step 1: 종목명 → 코드 변환 헬퍼 추가**

`streamlit_app.py`의 import 블록 아래(탭 코드 전)에 추가:

```python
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
```

- [ ] **Step 2: 분석 실행 및 결과 표시 구현**

`with tab1:` 블록의 `# 메인 영역 플레이스홀더` 줄을 아래로 교체:

```python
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
            "stock": {code: 0 for code in codes},
        }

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
```

- [ ] **Step 3: _render_analysis_result 함수 추가**

`resolve_names_to_codes` 함수 아래에 추가:

```python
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
            df_signals.style.applymap(color_signal, subset=["신호"]),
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
    if decisions:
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
```

- [ ] **Step 4: 로컬 실행 확인**

```bash
python -m poetry run streamlit run streamlit_app.py
```

Expected: 사이드바에서 "삼성전자" 입력 후 "분석 시작" 클릭 시 `st.status`에 진행 상황 표시, 완료 후 테이블 출력

- [ ] **Step 5: Commit**

```bash
git add streamlit_app.py
git commit -m "feat: implement tab1 AI analysis with result display"
```

---

## Task 4: 탭 2 — 주가 차트 + 재무지표

**Files:**
- Modify: `streamlit_app.py`

- [ ] **Step 1: 데이터 캐싱 헬퍼 추가**

`_render_analysis_result` 함수 아래에 추가:

```python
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
        rows.append({
            "기간": item.report_period,
            "매출": getattr(item, "Total Revenue", None),
            "영업이익": getattr(item, "Operating Income", None),
            "순이익": getattr(item, "Net Income", None),
        })
    return pd.DataFrame(rows)
```

- [ ] **Step 2: 탭 2 주가 차트 + 재무지표 구현**

`with tab2:` 블록을 아래로 교체:

```python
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
            entry = next(
                ((c, m) for _, (c, m) in stock_list.items() if c == code),
                (code, "KOSPI"),
            )
            df_price = _fetch_prices(code, entry[1], str(dash_start), str(dash_end))
            if not df_price.empty:
                name = next((n for n, (c, _) in stock_list.items() if c == code), code)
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
            entry = next(
                ((c, m) for _, (c, m) in stock_list.items() if c == code),
                (code, "KOSPI"),
            )
            name = next((n for n, (c, _) in stock_list.items() if c == code), code)
            metrics_rows[name] = _fetch_metrics(code, entry[1], str(dash_end))

        if metrics_rows:
            df_metrics = pd.DataFrame(metrics_rows).T
            st.dataframe(df_metrics, use_container_width=True)

        st.session_state["dashboard_codes"] = codes
        st.session_state["dashboard_stock_list"] = stock_list
        st.session_state["dashboard_end"] = str(dash_end)
```

- [ ] **Step 3: 로컬 실행 확인**

```bash
python -m poetry run streamlit run streamlit_app.py
```

Expected: 탭 2에서 "삼성전자,SK하이닉스" 조회 시 Plotly 주가 차트 + 재무지표 테이블 표시

- [ ] **Step 4: Commit**

```bash
git add streamlit_app.py
git commit -m "feat: implement tab2 price chart and financial metrics"
```

---

## Task 5: 탭 2 — 재무제표 추이 차트

**Files:**
- Modify: `streamlit_app.py`

- [ ] **Step 1: 재무제표 추이 섹션 추가**

`with tab2:` 블록에서 `st.session_state["dashboard_end"] = ...` 줄 바로 뒤에 추가:

```python
        # 재무제표 추이
        st.subheader("📊 재무제표 추이")
        if len(codes) > 0:
            selected_code = st.selectbox(
                "종목 선택",
                options=codes,
                format_func=lambda c: next((n for n, (cd, _) in stock_list.items() if cd == c), c),
                key="lineitem_selectbox",
            )
            entry = next(
                ((c, m) for _, (c, m) in stock_list.items() if c == selected_code),
                (selected_code, "KOSPI"),
            )
            df_li = _fetch_line_items(selected_code, entry[1], str(dash_end))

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
```

- [ ] **Step 2: 로컬 실행 확인**

```bash
python -m poetry run streamlit run streamlit_app.py
```

Expected: 탭 2 하단에 종목 선택 → 매출/영업이익/순이익 연도별 바차트 표시

- [ ] **Step 3: Commit**

```bash
git add streamlit_app.py
git commit -m "feat: add financial statement bar chart to dashboard tab"
```

---

## Task 6: GitHub repo 생성 및 push

**Files:** 없음 (git 작업)

- [ ] **Step 1: 현재까지 모든 변경사항 커밋**

```bash
cd "F:/11. 다운로드/문서/클로드 코딩/ai-hedge-fund"
git add -A
git status
```

아래 파일들이 untracked/modified로 보여야 함:
- `src/tools/kr_api.py`
- `src/tools/kr_name_lookup.py`
- `src/tools/kr_stocks_static.csv`
- `src/tools/api.py`
- `src/cli/input.py`
- `src/llm/api_models.json`
- `tests/test_kr_api.py`
- `tests/test_kr_name_lookup.py`
- `tests/test_api_rate_limiting.py`
- `pyproject.toml`, `poetry.lock`

```bash
git add src/tools/kr_api.py src/tools/kr_name_lookup.py src/tools/kr_stocks_static.csv \
        src/tools/api.py src/cli/input.py src/llm/api_models.json \
        tests/test_kr_api.py tests/test_kr_name_lookup.py tests/test_api_rate_limiting.py \
        pyproject.toml poetry.lock
git commit -m "feat: add Korean stock support with pykrx + yfinance"
```

- [ ] **Step 2: GitHub CLI로 새 repo 생성**

```bash
gh repo create perseus2133-ai/ai-hedge-fund --public --description "한국 주식 AI 헤지펀드 (pykrx + yfinance + Streamlit)" --source=. --remote=origin --push
```

Expected: `https://github.com/perseus2133-ai/ai-hedge-fund` 생성 및 push 완료

만약 위 명령이 실패하면 단계별로:

```bash
# remote 변경
git remote set-url origin https://github.com/perseus2133-ai/ai-hedge-fund.git
# GitHub에서 수동으로 빈 repo 생성 후
git push -u origin main
```

- [ ] **Step 3: push 확인**

```bash
gh repo view perseus2133-ai/ai-hedge-fund --web
```

Expected: 브라우저에서 GitHub repo가 열리고 파일들이 보임

---

## Task 7: Streamlit Cloud 배포

**Files:** 없음 (Streamlit Cloud 웹 설정)

- [ ] **Step 1: Streamlit Cloud 접속**

브라우저에서 `https://share.streamlit.io` 접속 → GitHub 계정(`perseus2133-ai`)으로 로그인

- [ ] **Step 2: 새 앱 배포**

"New app" 클릭 후:

| 항목 | 값 |
|------|-----|
| Repository | `perseus2133-ai/ai-hedge-fund` |
| Branch | `main` |
| Main file path | `streamlit_app.py` |
| App URL | `kr-hedge-fund` (원하는 이름) |

- [ ] **Step 3: Secrets 설정**

"Advanced settings" → "Secrets" 탭에 입력:

```toml
GEMINI_API_KEY = "실제_Gemini_API_키"
```

- [ ] **Step 4: 배포 확인**

배포 완료 후 앱 URL 접속 → 탭 1에서 "삼성전자" 입력 후 분석 실행 → 결과 테이블 확인

- [ ] **Step 5: 앱 비공개 설정**

Streamlit Cloud 앱 설정 → "Sharing" → "Only specific people" → `perseus2133-ai` 이메일 추가

---

## 검증 체크리스트

- [ ] `python -m poetry run pytest tests/test_kr_api.py tests/test_kr_name_lookup.py -v` → 전체 통과
- [ ] 로컬 Streamlit 실행 후 탭 1 분석 정상 동작
- [ ] 탭 2 주가 차트 복수 종목 표시
- [ ] 탭 2 재무지표 비교 테이블
- [ ] 탭 2 재무제표 추이 바차트
- [ ] GitHub repo `perseus2133-ai/ai-hedge-fund` 생성 확인
- [ ] Streamlit Cloud 배포 및 앱 접속 확인
