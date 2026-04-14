# 한국 주식 지원 설계 문서

**날짜:** 2026-04-14  
**목표:** financialdatasets.ai(미국 전용) 데이터 레이어를 pykrx + yfinance 기반 한국 주식 데이터 레이어로 교체

---

## 1. 범위

- 미국 주식 지원 완전 제거
- 한국 주식(KOSPI + KOSDAQ) 지원 추가
- 사용자가 한글 종목명으로 입력 (`삼성전자`, `SK하이닉스` 등)
- 에이전트 코드 수정 없음 — 데이터 레이어만 교체

---

## 2. 아키텍처

```
[사용자 입력: "삼성전자,SK하이닉스"]
        ↓
[한글명 → 종목코드 변환] src/tools/kr_name_lookup.py
   삼성전자 → 005930
   SK하이닉스 → 000660
        ↓
[한국 데이터 레이어] src/tools/kr_api.py  (api.py 대체)
  ├─ 가격 데이터       → pykrx
  ├─ 재무지표          → pykrx + yfinance
  ├─ 재무제표 라인     → yfinance
  ├─ 내부자 거래       → 빈 리스트 반환
  └─ 뉴스             → 빈 리스트 반환
        ↓
[기존 Pydantic 모델 재사용] src/data/models.py (변경 없음)
```

---

## 3. 신규 파일

### `src/tools/kr_name_lookup.py`

- 앱 시작 시 pykrx로 KOSPI + KOSDAQ 전체 종목 목록 로드
- 캐시 위치: `~/.cache/ai-hedge-fund/kr_stocks.csv` (하루 1회 갱신)
- 정확히 일치하는 종목명 → 바로 코드 반환
- 일치하지 않으면 유사 후보 목록 출력 후 사용자 선택 요청

```python
def name_to_code(name: str) -> str:
    """한글 종목명을 6자리 종목코드로 변환"""

def load_kr_stock_list() -> dict[str, str]:
    """전체 종목 목록 로드 (캐시 우선)"""
```

### `src/tools/kr_api.py`

기존 `api.py`와 동일한 함수 시그니처 유지 (에이전트 코드 변경 불필요):

| 함수 | 데이터 소스 | 비고 |
|------|-----------|------|
| `get_prices()` | pykrx | OHLCV 일별 |
| `get_financial_metrics()` | pykrx + yfinance | PER/PBR은 pykrx, 나머지는 yfinance |
| `search_line_items()` | yfinance | income_stmt, balance_sheet, cashflow |
| `get_insider_trades()` | — | 빈 리스트 반환 |
| `get_company_news()` | — | 빈 리스트 반환 |
| `get_market_cap()` | pykrx | 원화(KRW) 단위 |
| `prices_to_df()` | — | 기존 로직 그대로 |
| `get_price_data()` | — | 기존 로직 그대로 |

---

## 4. 변경 파일

### `src/tools/api.py`
- 전체 내용을 `kr_api.py`로 교체 (import 경로 유지)

### `src/cli/input.py`
- ticker 입력 받는 부분에서 한글명 → 코드 변환 호출
- 변환 실패 시 후보 출력 및 재입력 요청

### `pyproject.toml`
- `pykrx` 의존성 추가
- `yfinance` 의존성 추가

---

## 5. 데이터 매핑 상세

### FinancialMetrics 매핑

| 필드 | 소스 | 방법 |
|------|------|------|
| `market_cap` | pykrx | `get_market_cap()` |
| `price_to_earnings_ratio` | pykrx | `get_market_ohlcv_by_ticker()` PER |
| `price_to_book_ratio` | pykrx | PBR |
| `earnings_per_share` | pykrx | EPS |
| `book_value_per_share` | pykrx | BPS |
| `gross_margin` | yfinance | `financials` |
| `operating_margin` | yfinance | `financials` |
| `net_margin` | yfinance | `financials` |
| `return_on_equity` | yfinance | `info` |
| `return_on_assets` | yfinance | `info` |
| `debt_to_equity` | yfinance | `info` |
| `current_ratio` | yfinance | `info` |
| `revenue_growth` | yfinance | `financials` 계산 |
| `earnings_growth` | yfinance | `financials` 계산 |
| 나머지 | — | None |

### LineItem 매핑 (yfinance)

에이전트가 요청하는 line_item 이름을 yfinance의 `income_stmt`, `balance_sheet`, `cashflow` DataFrame 컬럼에서 탐색. 없으면 해당 항목 제외.

---

## 6. 종목코드 처리

- 내부적으로 항상 6자리 코드 사용 (`005930`)
- yfinance 호출 시 자동으로 `.KS` 또는 `.KQ` 접미사 추가
  - KOSPI 종목 → `005930.KS`
  - KOSDAQ 종목 → `035720.KQ`
- 시장 구분은 pykrx 종목 목록에서 판별

---

## 7. 에러 처리

- pykrx 데이터 없음 → 빈 리스트/None 반환 (에이전트가 기존 방식대로 처리)
- yfinance 데이터 없음 → 해당 필드 None 처리
- 종목명 미매칭 → 후보 출력 후 사용자 선택, 선택 없으면 종료
- 장 휴장일 → pykrx가 자동으로 가장 가까운 거래일 데이터 반환

---

## 8. 설치 의존성 추가

```toml
pykrx = ">=1.0.0"
yfinance = ">=0.2.0"
```
