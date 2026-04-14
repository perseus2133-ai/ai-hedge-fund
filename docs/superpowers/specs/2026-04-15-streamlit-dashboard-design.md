# Streamlit 한국 주식 대시보드 설계 문서

**날짜:** 2026-04-15
**목표:** 한국 주식 AI 헤지펀드 분석 결과를 Streamlit으로 시각화하고 Streamlit Cloud에 배포

---

## 1. 범위

- 단일 `streamlit_app.py` 진입점
- 탭 2개: AI 분석 / 데이터 대시보드
- LLM: Gemini 2.5 Flash 고정 (`gemini-2.5-flash`, API 키는 Streamlit Secrets)
- 배포: Streamlit Cloud (public repo, viewer 제한으로 비공개 운영)
- 기존 `src/` 코드 그대로 재사용 — 새 코드 최소화

---

## 2. 파일 구조

```
ai-hedge-fund/
├── streamlit_app.py          # 진입점 (신규)
├── requirements.txt          # Streamlit Cloud 의존성 (신규)
├── .streamlit/
│   └── secrets.toml          # 로컬 개발용 (gitignore)
├── src/
│   ├── tools/kr_api.py       # 기존
│   ├── tools/kr_name_lookup.py  # 기존
│   └── ...                   # 기존 코드 변경 없음
└── docs/
    └── superpowers/specs/    # 이 문서
```

---

## 3. 앱 구조

### 진입점 (`streamlit_app.py`)

```python
st.set_page_config(title="한국 주식 AI 헤지펀드", layout="wide")
tab1, tab2 = st.tabs(["🔍 AI 분석", "📊 데이터 대시보드"])
```

사이드바에 공통 종목 입력 없음 — 각 탭이 독립적으로 종목 입력.

---

## 4. 탭 1: 🔍 AI 분석

### 사이드바

| 요소 | 구현 |
|------|------|
| 종목 입력 | `st.text_input` (쉼표 구분, 한글명 지원) |
| 분석 기간 | `st.date_input` 2개 (시작/종료) |
| 애널리스트 선택 | `st.multiselect` (19명 전체, 기본값: 전체 선택) |
| 초기 자금 | `st.number_input` (기본값: 100,000,000) |
| 분석 시작 버튼 | `st.button("🚀 분석 시작")` |

### 메인 영역

1. **진행상황**: `st.status` 컨텍스트 매니저로 에이전트별 실시간 상태 표시
2. **에이전트 결과**: `st.expander`로 각 에이전트 추론 내용 펼쳐보기
3. **매매 신호 테이블**: `st.dataframe` — 종목 / 신호(BUY·SELL·HOLD) / 신뢰도 / 에이전트별 의견
4. **포트폴리오 결정**: 최종 액션 테이블 (종목 / 액션 / 수량 / 금액)

### 상태 관리

- 분석 결과를 `st.session_state["analysis_result"]`에 저장
- 동일 입력으로 재실행 시 캐시 결과 재사용

### LLM 연결

```python
import os
os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
```

`src/main.py`의 `run_hedge_fund()` 함수 직접 호출. 모델명 `gemini-2.5-flash`, provider `Google` 고정으로 전달.

---

## 5. 탭 2: 📊 데이터 대시보드

### 종목 입력

`st.multiselect` 또는 `st.text_input` (쉼표 구분) — 최대 5종목 비교.

### 주가 차트

- Plotly `go.Scatter` 복수 라인
- x축: 날짜, y축: 종가
- 날짜 범위 슬라이더 (`st.slider` 또는 Plotly rangeslider)
- `pykrx.stock.get_market_ohlcv` + `kr_api.get_prices()` 활용

### 재무지표 비교 테이블

| 지표 | 데이터 소스 |
|------|------------|
| 시가총액 | `kr_api.get_market_cap()` |
| PER | `kr_api.get_financial_metrics()` |
| PBR | `kr_api.get_financial_metrics()` |
| 영업이익률 | `kr_api.get_financial_metrics()` |
| ROE | `kr_api.get_financial_metrics()` |
| 부채비율 | `kr_api.get_financial_metrics()` |
| 현재가 | `kr_api.get_prices()` 마지막 종가 |

`st.dataframe` + `st.dataframe.style`로 수치 높을수록 초록 강조.

### 재무제표 추이

- `st.selectbox`로 종목 선택
- `kr_api.search_line_items()`로 매출 / 영업이익 / 순이익 조회
- Plotly 바차트 (연도별)

---

## 6. 배포 설정

### `requirements.txt`

```
streamlit>=1.32.0
pykrx>=1.0.51
yfinance>=0.2.0
pandas>=2.1.0
plotly>=5.0.0
python-dotenv>=1.0.0
langchain>=0.3.7
langchain-google-genai>=2.0.11
langgraph>=0.2.56
langchain-anthropic>=0.3.5
langchain-openai>=0.3.5
numpy>=1.24.0
tabulate>=0.9.0
colorama>=0.4.6
questionary>=2.1.0
rich>=13.9.4
```

### `.streamlit/secrets.toml` (로컬, gitignore)

```toml
GEMINI_API_KEY = "your-gemini-api-key-here"
```

### `.gitignore` 추가

```
.streamlit/secrets.toml
```

### Streamlit Cloud 설정

- Repository: `perseus2133-ai/ai-hedge-fund`
- Branch: `main`
- Main file: `streamlit_app.py`
- Secrets: `GEMINI_API_KEY` 입력
- Sharing: "Only specific people" → `perseus2133-ai` 계정만

---

## 7. GitHub 설정

1. `gh repo create perseus2133-ai/ai-hedge-fund --public` 으로 새 repo 생성
2. remote를 `perseus2133-ai/ai-hedge-fund`로 변경
3. 모든 변경사항 커밋 후 push

---

## 8. 에러 처리

| 상황 | 처리 |
|------|------|
| 종목명 미매칭 | `st.error`로 후보 종목 목록 표시 |
| pykrx API 실패 | 정적 폴백 자동 적용 (기존 로직) |
| LLM API 키 없음 | `st.error("GEMINI_API_KEY가 설정되지 않았습니다")` |
| 분석 중 예외 | `st.exception`으로 스택 트레이스 표시 |

---

## 9. 구현 순서

1. `requirements.txt` 생성
2. `.streamlit/secrets.toml` 생성 (gitignore 추가)
3. `streamlit_app.py` 구현 (탭 1 → 탭 2 순)
4. 로컬 테스트 (`streamlit run streamlit_app.py`)
5. GitHub repo 생성 및 push
6. Streamlit Cloud 배포 설정
