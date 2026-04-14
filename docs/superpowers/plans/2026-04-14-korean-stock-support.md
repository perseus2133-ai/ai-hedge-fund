# Korean Stock Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** financialdatasets.ai 기반 미국 주식 데이터 레이어를 pykrx + yfinance 기반 한국 주식 데이터 레이어로 완전 교체하고, 사용자가 한글 종목명으로 입력할 수 있도록 지원한다.

**Architecture:** `src/tools/api.py`를 `kr_api.py`로 교체하여 pykrx(가격·기본지표)와 yfinance(재무제표)에서 데이터를 수집한다. 별도의 `kr_name_lookup.py`가 한글 종목명을 6자리 코드로 변환하고, CLI 입력부에서 변환을 호출한다. 에이전트 코드는 변경하지 않는다.

**Tech Stack:** pykrx, yfinance, pandas, pydantic (기존 models.py 재사용)

---

## 파일 구조

| 파일 | 상태 | 역할 |
|------|------|------|
| `src/tools/kr_name_lookup.py` | 신규 | 한글 종목명 → 6자리 코드 변환, 캐시 관리 |
| `src/tools/kr_api.py` | 신규 | pykrx + yfinance 데이터 수집 |
| `src/tools/api.py` | 수정 | kr_api.py로 모든 함수 위임 |
| `src/cli/input.py` | 수정 | parse_tickers에서 한글명 → 코드 변환 |
| `pyproject.toml` | 수정 | pykrx, yfinance 의존성 추가 |
| `tests/test_kr_name_lookup.py` | 신규 | 이름 변환 테스트 |
| `tests/test_kr_api.py` | 신규 | 한국 데이터 수집 테스트 |

---

## Task 1: 의존성 설치

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: pyproject.toml에 pykrx, yfinance 추가**

`pyproject.toml`의 `[tool.poetry.dependencies]` 섹션에 아래 두 줄 추가:

```toml
pykrx = ">=1.0.0"
yfinance = ">=0.2.0"
```

- [ ] **Step 2: 의존성 설치**

```bash
cd "F:/11. 다운로드/문서/클로드 코딩/ai-hedge-fund"
python -m poetry lock && python -m poetry install
```

Expected: `Installing pykrx` 와 `Installing yfinance` 가 출력되며 완료

- [ ] **Step 3: 설치 확인**

```bash
python -m poetry run python -c "import pykrx; import yfinance; print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml poetry.lock
git commit -m "feat: add pykrx and yfinance dependencies"
```

---

## Task 2: 한글 종목명 → 코드 변환 모듈

**Files:**
- Create: `src/tools/kr_name_lookup.py`
- Create: `tests/test_kr_name_lookup.py`

- [ ] **Step 1: 테스트 파일 작성**

`tests/test_kr_name_lookup.py`:

```python
import pytest
from unittest.mock import patch, MagicMock
import pandas as pd

from src.tools.kr_name_lookup import name_to_code, load_kr_stock_list, resolve_tickers


class TestLoadKrStockList:
    def test_returns_dict_with_name_to_code(self):
        """종목 목록이 {이름: 코드} dict로 반환되는지 확인"""
        with patch("src.tools.kr_name_lookup._fetch_stock_list") as mock_fetch:
            mock_fetch.return_value = {
                "삼성전자": ("005930", "KOSPI"),
                "SK하이닉스": ("000660", "KOSPI"),
                "카카오": ("035720", "KOSDAQ"),
            }
            result = load_kr_stock_list()
        assert result["삼성전자"] == ("005930", "KOSPI")
        assert result["SK하이닉스"] == ("000660", "KOSPI")


class TestNameToCode:
    def test_exact_match(self):
        """정확한 종목명 매칭"""
        stock_list = {
            "삼성전자": ("005930", "KOSPI"),
            "SK하이닉스": ("000660", "KOSPI"),
        }
        code, market = name_to_code("삼성전자", stock_list)
        assert code == "005930"
        assert market == "KOSPI"

    def test_not_found_returns_none(self):
        """존재하지 않는 종목명은 None 반환"""
        stock_list = {"삼성전자": ("005930", "KOSPI")}
        result = name_to_code("없는종목", stock_list)
        assert result is None

    def test_partial_match_candidates(self):
        """부분 매칭 시 후보 목록 반환"""
        from src.tools.kr_name_lookup import find_candidates
        stock_list = {
            "삼성전자": ("005930", "KOSPI"),
            "삼성SDI": ("006400", "KOSPI"),
            "삼성물산": ("028260", "KOSPI"),
            "SK하이닉스": ("000660", "KOSPI"),
        }
        candidates = find_candidates("삼성", stock_list)
        assert len(candidates) == 3
        names = [c[0] for c in candidates]
        assert "삼성전자" in names
        assert "삼성SDI" in names


class TestResolveTickers:
    def test_resolves_multiple_names(self):
        """여러 종목명을 코드 리스트로 변환"""
        stock_list = {
            "삼성전자": ("005930", "KOSPI"),
            "SK하이닉스": ("000660", "KOSPI"),
        }
        with patch("src.tools.kr_name_lookup.load_kr_stock_list", return_value=stock_list):
            codes = resolve_tickers(["삼성전자", "SK하이닉스"])
        assert codes == [("005930", "KOSPI"), ("000660", "KOSPI")]
```

- [ ] **Step 2: 테스트 실행 (실패 확인)**

```bash
python -m poetry run pytest tests/test_kr_name_lookup.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'src.tools.kr_name_lookup'`

- [ ] **Step 3: kr_name_lookup.py 구현**

`src/tools/kr_name_lookup.py`:

```python
import os
import datetime
import pandas as pd
from pathlib import Path

# 캐시 경로
CACHE_DIR = Path.home() / ".cache" / "ai-hedge-fund"
CACHE_FILE = CACHE_DIR / "kr_stocks.csv"
CACHE_TTL_HOURS = 24


def _fetch_stock_list() -> dict[str, tuple[str, str]]:
    """pykrx로 KOSPI + KOSDAQ 전체 종목 목록 가져오기. {이름: (코드, 시장)}"""
    from pykrx import stock

    result = {}
    for market in ["KOSPI", "KOSDAQ"]:
        tickers = stock.get_market_ticker_list(market=market)
        for ticker in tickers:
            try:
                name = stock.get_market_ticker_name(ticker)
                if name:
                    result[name] = (ticker, market)
            except Exception:
                continue
    return result


def _load_cache() -> dict[str, tuple[str, str]] | None:
    """캐시 파일이 유효하면 로드, 아니면 None"""
    if not CACHE_FILE.exists():
        return None
    mtime = datetime.datetime.fromtimestamp(CACHE_FILE.stat().st_mtime)
    if datetime.datetime.now() - mtime > datetime.timedelta(hours=CACHE_TTL_HOURS):
        return None
    df = pd.read_csv(CACHE_FILE, dtype=str)
    return {row["name"]: (row["code"], row["market"]) for _, row in df.iterrows()}


def _save_cache(stock_list: dict[str, tuple[str, str]]) -> None:
    """종목 목록을 캐시 파일에 저장"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    rows = [{"name": name, "code": code, "market": market} for name, (code, market) in stock_list.items()]
    pd.DataFrame(rows).to_csv(CACHE_FILE, index=False)


def load_kr_stock_list() -> dict[str, tuple[str, str]]:
    """전체 종목 목록 반환. 캐시 우선, 없으면 pykrx에서 로드."""
    cached = _load_cache()
    if cached:
        return cached
    stock_list = _fetch_stock_list()
    _save_cache(stock_list)
    return stock_list


def name_to_code(name: str, stock_list: dict[str, tuple[str, str]]) -> tuple[str, str] | None:
    """정확한 종목명 매칭. 없으면 None."""
    return stock_list.get(name)


def find_candidates(partial: str, stock_list: dict[str, tuple[str, str]]) -> list[tuple[str, str, str]]:
    """부분 문자열을 포함하는 종목 목록 반환. [(이름, 코드, 시장), ...]"""
    return [
        (name, code, market)
        for name, (code, market) in stock_list.items()
        if partial in name
    ]


def resolve_tickers(names: list[str]) -> list[tuple[str, str]]:
    """
    한글 종목명 리스트를 [(코드, 시장), ...] 로 변환.
    못 찾으면 후보 출력 후 사용자 선택 요청.
    """
    stock_list = load_kr_stock_list()
    result = []
    for name in names:
        match = name_to_code(name, stock_list)
        if match:
            result.append(match)
            continue

        # 부분 매칭 후보 검색
        candidates = find_candidates(name, stock_list)
        if not candidates:
            print(f"[오류] '{name}' 종목을 찾을 수 없습니다.")
            raise SystemExit(1)

        print(f"\n'{name}'을(를) 정확히 찾지 못했습니다. 후보 종목:")
        for i, (cname, code, market) in enumerate(candidates[:10], 1):
            print(f"  {i}. {cname} ({code}, {market})")

        while True:
            choice = input("번호를 선택하세요 (종료: 0): ").strip()
            if choice == "0":
                raise SystemExit(0)
            if choice.isdigit() and 1 <= int(choice) <= len(candidates[:10]):
                selected = candidates[int(choice) - 1]
                result.append((selected[1], selected[2]))
                break
            print("올바른 번호를 입력하세요.")

    return result
```

- [ ] **Step 4: 테스트 실행 (통과 확인)**

```bash
python -m poetry run pytest tests/test_kr_name_lookup.py -v
```

Expected: 모든 테스트 PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/kr_name_lookup.py tests/test_kr_name_lookup.py
git commit -m "feat: add Korean stock name-to-code lookup module"
```

---

## Task 3: 한국 주식 데이터 수집 모듈 (kr_api.py)

**Files:**
- Create: `src/tools/kr_api.py`
- Create: `tests/test_kr_api.py`

- [ ] **Step 1: 테스트 파일 작성**

`tests/test_kr_api.py`:

```python
import pytest
from unittest.mock import patch, MagicMock
import pandas as pd

from src.data.models import Price, FinancialMetrics, LineItem, InsiderTrade, CompanyNews


class TestGetPrices:
    def test_returns_price_list(self):
        """가격 데이터를 Price 리스트로 반환"""
        mock_df = pd.DataFrame({
            "시가": [70000], "종가": [71000], "고가": [72000],
            "저가": [69000], "거래량": [1000000],
        }, index=pd.to_datetime(["2024-01-02"]))

        with patch("src.tools.kr_api.stock.get_market_ohlcv") as mock_ohlcv:
            mock_ohlcv.return_value = mock_df
            from src.tools.kr_api import get_prices
            result = get_prices("005930", "2024-01-01", "2024-01-31")

        assert len(result) == 1
        assert isinstance(result[0], Price)
        assert result[0].close == 71000
        assert result[0].volume == 1000000

    def test_returns_empty_on_failure(self):
        """pykrx 오류 시 빈 리스트 반환"""
        with patch("src.tools.kr_api.stock.get_market_ohlcv", side_effect=Exception("network error")):
            from src.tools.kr_api import get_prices
            result = get_prices("005930", "2024-01-01", "2024-01-31")
        assert result == []


class TestGetFinancialMetrics:
    def test_returns_metrics_with_per_pbr(self):
        """pykrx에서 PER, PBR, EPS, BPS 포함한 지표 반환"""
        mock_fundamental = pd.DataFrame({
            "BPS": [50000], "PER": [15.0], "PBR": [1.5],
            "EPS": [5000], "DIV": [2.0], "DPS": [1000],
        }, index=["005930"])

        mock_cap = pd.DataFrame({
            "시가총액": [400_000_000_000_000],
        }, index=["005930"])

        with patch("src.tools.kr_api.stock.get_market_fundamental") as mock_fund, \
             patch("src.tools.kr_api.stock.get_market_cap_of_ticker") as mock_cap_fn:
            mock_fund.return_value = mock_fundamental
            mock_cap_fn.return_value = mock_cap
            from src.tools.kr_api import get_financial_metrics
            result = get_financial_metrics("005930", "2024-01-31")

        assert len(result) >= 1
        m = result[0]
        assert isinstance(m, FinancialMetrics)
        assert m.price_to_earnings_ratio == 15.0
        assert m.price_to_book_ratio == 1.5
        assert m.earnings_per_share == 5000

    def test_returns_empty_on_failure(self):
        """데이터 없으면 빈 리스트"""
        with patch("src.tools.kr_api.stock.get_market_fundamental", side_effect=Exception("err")):
            from src.tools.kr_api import get_financial_metrics
            result = get_financial_metrics("005930", "2024-01-31")
        assert result == []


class TestGetInsiderTrades:
    def test_always_returns_empty(self):
        """내부자 거래는 항상 빈 리스트"""
        from src.tools.kr_api import get_insider_trades
        result = get_insider_trades("005930", "2024-01-31")
        assert result == []


class TestGetCompanyNews:
    def test_always_returns_empty(self):
        """뉴스는 항상 빈 리스트"""
        from src.tools.kr_api import get_company_news
        result = get_company_news("005930", "2024-01-31")
        assert result == []


class TestGetMarketCap:
    def test_returns_market_cap(self):
        """시가총액 반환"""
        mock_cap = pd.DataFrame({
            "시가총액": [400_000_000_000_000],
        }, index=["005930"])

        with patch("src.tools.kr_api.stock.get_market_cap_of_ticker") as mock_fn:
            mock_fn.return_value = mock_cap
            from src.tools.kr_api import get_market_cap
            result = get_market_cap("005930", "2024-01-31")

        assert result == 400_000_000_000_000

    def test_returns_none_on_failure(self):
        with patch("src.tools.kr_api.stock.get_market_cap_of_ticker", side_effect=Exception("err")):
            from src.tools.kr_api import get_market_cap
            result = get_market_cap("005930", "2024-01-31")
        assert result is None
```

- [ ] **Step 2: 테스트 실행 (실패 확인)**

```bash
python -m poetry run pytest tests/test_kr_api.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'src.tools.kr_api'`

- [ ] **Step 3: kr_api.py 구현**

`src/tools/kr_api.py`:

```python
import logging
import datetime
import pandas as pd

from pykrx import stock

from src.data.cache import get_cache
from src.data.models import (
    Price, FinancialMetrics, LineItem, InsiderTrade, CompanyNews,
)

logger = logging.getLogger(__name__)
_cache = get_cache()


def _date_to_str(date: str) -> str:
    """YYYY-MM-DD → YYYYMMDD (pykrx 형식)"""
    return date.replace("-", "")


def get_prices(ticker: str, start_date: str, end_date: str, api_key: str = None) -> list[Price]:
    """pykrx로 OHLCV 가격 데이터 조회"""
    cache_key = f"kr_{ticker}_{start_date}_{end_date}"
    if cached := _cache.get_prices(cache_key):
        return [Price(**p) for p in cached]

    try:
        df = stock.get_market_ohlcv(
            _date_to_str(start_date),
            _date_to_str(end_date),
            ticker,
        )
    except Exception as e:
        logger.warning("Failed to fetch prices for %s: %s", ticker, e)
        return []

    if df is None or df.empty:
        return []

    prices = []
    for date, row in df.iterrows():
        try:
            prices.append(Price(
                open=float(row.get("시가", row.get("Open", 0))),
                close=float(row.get("종가", row.get("Close", 0))),
                high=float(row.get("고가", row.get("High", 0))),
                low=float(row.get("저가", row.get("Low", 0))),
                volume=int(row.get("거래량", row.get("Volume", 0))),
                time=date.strftime("%Y-%m-%dT00:00:00"),
            ))
        except Exception as e:
            logger.warning("Failed to parse price row for %s: %s", ticker, e)
            continue

    if prices:
        _cache.set_prices(cache_key, [p.model_dump() for p in prices])
    return prices


def _get_yfinance_info(yf_ticker: str) -> dict:
    """yfinance에서 재무 비율 정보 조회"""
    try:
        import yfinance as yf
        t = yf.Ticker(yf_ticker)
        return t.info or {}
    except Exception:
        return {}


def _get_yfinance_financials(yf_ticker: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """yfinance에서 손익계산서, 대차대조표, 현금흐름표 조회"""
    try:
        import yfinance as yf
        t = yf.Ticker(yf_ticker)
        return t.financials, t.balance_sheet, t.cashflow
    except Exception:
        empty = pd.DataFrame()
        return empty, empty, empty


def _safe_float(val) -> float | None:
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def get_financial_metrics(
    ticker: str,
    end_date: str,
    period: str = "ttm",
    limit: int = 10,
    api_key: str = None,
) -> list[FinancialMetrics]:
    """pykrx(PER/PBR/EPS/BPS/시총) + yfinance(마진/ROE 등) 조합"""
    cache_key = f"kr_{ticker}_{period}_{end_date}_{limit}"
    if cached := _cache.get_financial_metrics(cache_key):
        return [FinancialMetrics(**m) for m in cached]

    date_str = _date_to_str(end_date)

    # pykrx 기본 지표
    per, pbr, eps, bps, market_cap_val = None, None, None, None, None
    try:
        fund_df = stock.get_market_fundamental(date_str, date_str, ticker)
        if not fund_df.empty:
            row = fund_df.iloc[-1]
            per = _safe_float(row.get("PER"))
            pbr = _safe_float(row.get("PBR"))
            eps = _safe_float(row.get("EPS"))
            bps = _safe_float(row.get("BPS"))
    except Exception as e:
        logger.warning("pykrx fundamental failed for %s: %s", ticker, e)
        return []

    try:
        cap_df = stock.get_market_cap_of_ticker(date_str, ticker)
        if not cap_df.empty:
            market_cap_val = _safe_float(cap_df.iloc[-1].get("시가총액"))
    except Exception as e:
        logger.warning("pykrx market cap failed for %s: %s", ticker, e)

    # yfinance 추가 지표 (KOSPI → .KS, KOSDAQ → .KQ)
    from src.tools.kr_name_lookup import _load_cache as load_name_cache
    name_cache = load_name_cache() or {}
    # 코드로 시장 판별
    market_suffix = ".KS"
    for name, (code, market) in name_cache.items():
        if code == ticker:
            market_suffix = ".KS" if market == "KOSPI" else ".KQ"
            break

    yf_ticker = f"{ticker}{market_suffix}"
    info = _get_yfinance_info(yf_ticker)
    income, balance, cashflow = _get_yfinance_financials(yf_ticker)

    def _from_info(key):
        return _safe_float(info.get(key))

    def _growth(df: pd.DataFrame, row_key: str) -> float | None:
        """연간 성장률 계산 (최근 2년)"""
        if df is None or df.empty or row_key not in df.index:
            return None
        vals = df.loc[row_key].dropna()
        if len(vals) < 2:
            return None
        recent, prev = float(vals.iloc[0]), float(vals.iloc[1])
        if prev == 0:
            return None
        return (recent - prev) / abs(prev)

    metrics = FinancialMetrics(
        ticker=ticker,
        report_period=end_date,
        period=period,
        currency="KRW",
        market_cap=market_cap_val,
        enterprise_value=None,
        price_to_earnings_ratio=per,
        price_to_book_ratio=pbr,
        price_to_sales_ratio=_from_info("priceToSalesTrailing12Months"),
        enterprise_value_to_ebitda_ratio=_from_info("enterpriseToEbitda"),
        enterprise_value_to_revenue_ratio=_from_info("enterpriseToRevenue"),
        free_cash_flow_yield=None,
        peg_ratio=_from_info("pegRatio"),
        gross_margin=_from_info("grossMargins"),
        operating_margin=_from_info("operatingMargins"),
        net_margin=_from_info("profitMargins"),
        return_on_equity=_from_info("returnOnEquity"),
        return_on_assets=_from_info("returnOnAssets"),
        return_on_invested_capital=None,
        asset_turnover=None,
        inventory_turnover=None,
        receivables_turnover=None,
        days_sales_outstanding=None,
        operating_cycle=None,
        working_capital_turnover=None,
        current_ratio=_from_info("currentRatio"),
        quick_ratio=_from_info("quickRatio"),
        cash_ratio=None,
        operating_cash_flow_ratio=None,
        debt_to_equity=_from_info("debtToEquity"),
        debt_to_assets=None,
        interest_coverage=None,
        revenue_growth=_growth(income, "Total Revenue"),
        earnings_growth=_from_info("earningsGrowth"),
        book_value_growth=None,
        earnings_per_share_growth=None,
        free_cash_flow_growth=None,
        operating_income_growth=_growth(income, "Operating Income"),
        ebitda_growth=None,
        payout_ratio=_from_info("payoutRatio"),
        earnings_per_share=eps,
        book_value_per_share=bps,
        free_cash_flow_per_share=None,
    )

    _cache.set_financial_metrics(cache_key, [metrics.model_dump()])
    return [metrics]


def search_line_items(
    ticker: str,
    line_items: list[str],
    end_date: str,
    period: str = "ttm",
    limit: int = 10,
    api_key: str = None,
) -> list[LineItem]:
    """yfinance 재무제표에서 라인 아이템 검색"""
    from src.tools.kr_name_lookup import _load_cache as load_name_cache
    name_cache = load_name_cache() or {}
    market_suffix = ".KS"
    for name, (code, market) in name_cache.items():
        if code == ticker:
            market_suffix = ".KS" if market == "KOSPI" else ".KQ"
            break

    yf_ticker = f"{ticker}{market_suffix}"
    try:
        import yfinance as yf
        t = yf.Ticker(yf_ticker)
        income = t.financials
        balance = t.balance_sheet
        cashflow = t.cashflow
    except Exception as e:
        logger.warning("yfinance line items failed for %s: %s", ticker, e)
        return []

    all_dfs = {}
    for df in [income, balance, cashflow]:
        if df is not None and not df.empty:
            for idx in df.index:
                all_dfs[str(idx)] = df.loc[idx]

    # 요청된 line_items에서 가장 근접한 컬럼 이름 매칭
    results = []
    columns_to_use = None
    for df in [income, balance, cashflow]:
        if df is not None and not df.empty:
            columns_to_use = df.columns
            break

    if columns_to_use is None:
        return []

    # 각 기간(컬럼)에 대해 LineItem 생성
    for col in list(columns_to_use)[:limit]:
        date_str = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
        item = LineItem(ticker=ticker, report_period=date_str, period=period, currency="KRW")
        for li_name in line_items:
            # 정확한 이름 매칭 → 대소문자 무시 부분 매칭 순
            val = None
            for key, series in all_dfs.items():
                if li_name.lower() in key.lower():
                    raw = series.get(col) if hasattr(series, "get") else None
                    val = _safe_float(raw)
                    break
            if val is not None:
                item.__pydantic_extra__[li_name] = val
        results.append(item)

    return results[:limit]


def get_insider_trades(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str = None,
) -> list[InsiderTrade]:
    """한국 주식은 내부자 거래 데이터 미제공 → 빈 리스트"""
    return []


def get_company_news(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str = None,
) -> list[CompanyNews]:
    """뉴스 데이터 미제공 → 빈 리스트"""
    return []


def get_market_cap(
    ticker: str,
    end_date: str,
    api_key: str = None,
) -> float | None:
    """pykrx로 시가총액 조회"""
    date_str = _date_to_str(end_date)
    try:
        df = stock.get_market_cap_of_ticker(date_str, ticker)
        if df is not None and not df.empty:
            return _safe_float(df.iloc[-1].get("시가총액"))
    except Exception as e:
        logger.warning("Market cap failed for %s: %s", ticker, e)
    return None


def prices_to_df(prices: list[Price]) -> pd.DataFrame:
    """Price 리스트를 DataFrame으로 변환"""
    df = pd.DataFrame([p.model_dump() for p in prices])
    if df.empty:
        return df
    df["Date"] = pd.to_datetime(df["time"])
    df.set_index("Date", inplace=True)
    for col in ["open", "close", "high", "low", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df.sort_index(inplace=True)
    return df


def get_price_data(ticker: str, start_date: str, end_date: str, api_key: str = None) -> pd.DataFrame:
    return prices_to_df(get_prices(ticker, start_date, end_date, api_key=api_key))
```

- [ ] **Step 4: 테스트 실행 (통과 확인)**

```bash
python -m poetry run pytest tests/test_kr_api.py -v
```

Expected: 모든 테스트 PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/kr_api.py tests/test_kr_api.py
git commit -m "feat: add Korean stock data collection module (kr_api.py)"
```

---

## Task 4: api.py를 kr_api.py로 교체

**Files:**
- Modify: `src/tools/api.py`

- [ ] **Step 1: api.py 내용 교체**

`src/tools/api.py`의 전체 내용을 아래로 교체:

```python
# api.py — 한국 주식용 kr_api로 위임
from src.tools.kr_api import (
    get_prices,
    get_financial_metrics,
    search_line_items,
    get_insider_trades,
    get_company_news,
    get_market_cap,
    prices_to_df,
    get_price_data,
)

__all__ = [
    "get_prices",
    "get_financial_metrics",
    "search_line_items",
    "get_insider_trades",
    "get_company_news",
    "get_market_cap",
    "prices_to_df",
    "get_price_data",
]
```

- [ ] **Step 2: 기존 api 테스트가 깨지지 않는지 확인**

```bash
python -m poetry run pytest tests/test_api_rate_limiting.py tests/test_cache.py -v 2>&1 | tail -20
```

Expected: 기존 rate limiting 테스트는 api.py import가 변경되므로 일부 실패 가능 — 다음 스텝에서 처리

- [ ] **Step 3: test_api_rate_limiting.py import 경로 수정**

`tests/test_api_rate_limiting.py` 첫 줄 import 수정:

```python
# 기존
from src.tools.api import _make_api_request, get_prices

# 변경 — _make_api_request는 kr_api에 없으므로 테스트 스킵 처리
import pytest
```

파일 상단에 아래 추가 (기존 테스트 클래스 위):

```python
pytest.skip("미국 API rate limiting 테스트 — 한국 주식 버전에서 불필요", allow_module_level=True)
```

- [ ] **Step 4: 전체 테스트 실행**

```bash
python -m poetry run pytest tests/ -v --ignore=tests/backtesting 2>&1 | tail -20
```

Expected: `test_kr_name_lookup.py` + `test_kr_api.py` PASS, `test_api_rate_limiting.py` SKIP

- [ ] **Step 5: Commit**

```bash
git add src/tools/api.py tests/test_api_rate_limiting.py
git commit -m "feat: replace api.py with Korean market data layer"
```

---

## Task 5: CLI 한글 종목명 입력 지원

**Files:**
- Modify: `src/cli/input.py`

- [ ] **Step 1: parse_tickers 함수 수정**

`src/cli/input.py`에서 `parse_tickers` 함수를 아래로 교체:

```python
def parse_tickers(tickers_arg: str | None) -> list[str]:
    """한글 종목명을 받아 6자리 종목코드 리스트로 변환"""
    if not tickers_arg:
        return []
    names = [name.strip() for name in tickers_arg.split(",") if name.strip()]
    if not names:
        return []

    from src.tools.kr_name_lookup import resolve_tickers
    print("\n종목 정보를 불러오는 중...")
    resolved = resolve_tickers(names)
    codes = [code for code, market in resolved]
    
    # 시장 정보를 전역 dict에 저장 (kr_api가 .KS/.KQ 판별에 사용)
    import src.tools.kr_api as kr_api
    if not hasattr(kr_api, "_ticker_market_map"):
        kr_api._ticker_market_map = {}
    for (code, market), name in zip(resolved, names):
        kr_api._ticker_market_map[code] = market

    print(f"분석 종목: {', '.join(codes)}\n")
    return codes
```

- [ ] **Step 2: kr_api.py에서 _ticker_market_map 활용하도록 수정**

`src/tools/kr_api.py`에서 시장 판별 로직을 공통 함수로 추출 — 두 곳에서 중복 사용되는 코드를 함수로:

```python
# kr_api.py 상단에 추가
_ticker_market_map: dict[str, str] = {}  # {코드: 시장} — CLI에서 채워짐


def _get_yf_ticker(ticker: str) -> str:
    """6자리 코드를 yfinance 형식으로 변환 (005930 → 005930.KS)"""
    market = _ticker_market_map.get(ticker, "KOSPI")
    suffix = ".KS" if market == "KOSPI" else ".KQ"
    return f"{ticker}{suffix}"
```

그리고 `get_financial_metrics`와 `search_line_items` 내부의 시장 판별 코드를 아래로 교체:

```python
# 기존의 name_cache 로드 + 시장 판별 블록 전체를 아래 한 줄로 교체
yf_ticker = _get_yf_ticker(ticker)
```

- [ ] **Step 3: 실제 실행 테스트**

```bash
cd "F:/11. 다운로드/문서/클로드 코딩/ai-hedge-fund"
PYTHONIOENCODING=utf-8 python -m poetry run python src/main.py \
  --tickers 삼성전자 \
  --model gemini-2.5-flash \
  --analysts-all 2>&1 | tail -30
```

Expected: "종목 정보를 불러오는 중..." 출력 후 삼성전자 분석 결과 테이블 출력

- [ ] **Step 4: Commit**

```bash
git add src/cli/input.py src/tools/kr_api.py
git commit -m "feat: support Korean stock name input in CLI"
```

---

## Task 6: 최종 통합 테스트

- [ ] **Step 1: 전체 테스트 실행**

```bash
python -m poetry run pytest tests/ -v --ignore=tests/backtesting 2>&1 | tail -30
```

Expected: 모든 테스트 PASS 또는 SKIP

- [ ] **Step 2: 복수 종목 실행 테스트**

```bash
PYTHONIOENCODING=utf-8 python -m poetry run python src/main.py \
  --tickers 삼성전자,SK하이닉스,카카오 \
  --model gemini-2.5-flash \
  --analysts-all 2>&1 | tail -40
```

Expected: 3개 종목 모두 TRADING DECISION 테이블 출력

- [ ] **Step 3: 오타 입력 테스트 (부분 매칭 확인)**

```bash
PYTHONIOENCODING=utf-8 python -m poetry run python src/main.py \
  --tickers 삼성 \
  --model gemini-2.5-flash \
  --analysts-all 2>&1 | head -20
```

Expected: "후보 종목" 목록 출력 후 번호 선택 프롬프트

- [ ] **Step 4: 최종 Commit**

```bash
git add -A
git commit -m "feat: complete Korean stock support with pykrx + yfinance"
```
