import logging
import pandas as pd

from pykrx import stock

from src.data.cache import get_cache
from src.data.models import (
    Price, FinancialMetrics, LineItem, InsiderTrade, CompanyNews,
)

logger = logging.getLogger(__name__)
_cache = get_cache()

# CLI에서 채워지는 시장 정보 맵 {코드: 시장}
_ticker_market_map: dict[str, str] = {}


def _date_to_str(date: str) -> str:
    """YYYY-MM-DD → YYYYMMDD (pykrx 형식)"""
    return date.replace("-", "")


def register_ticker_market(ticker: str, market: str) -> None:
    """ticker의 시장 정보를 등록. CLI에서 resolve_tickers_interactive 후 호출."""
    _ticker_market_map[ticker] = market


def _get_yf_ticker(ticker: str) -> str:
    """6자리 코드를 yfinance 형식으로 변환 (005930 → 005930.KS)"""
    market = _ticker_market_map.get(ticker, "KOSPI")
    suffix = ".KS" if market == "KOSPI" else ".KQ"
    return f"{ticker}{suffix}"


def _safe_float(val) -> float | None:
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def get_prices(ticker: str, start_date: str, end_date: str, api_key: str = None) -> list[Price]:
    """pykrx로 OHLCV 가격 데이터 조회"""
    cache_key = f"{ticker}_{start_date}_{end_date}"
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
    except Exception as e:
        logger.warning("yfinance info failed for %s: %s", yf_ticker, e)
        return {}


def _get_yfinance_financials(yf_ticker: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """yfinance에서 손익계산서, 대차대조표, 현금흐름표 조회"""
    try:
        import yfinance as yf
        t = yf.Ticker(yf_ticker)
        return t.financials, t.balance_sheet, t.cashflow
    except Exception as e:
        logger.warning("yfinance financials failed for %s: %s", yf_ticker, e)
        empty = pd.DataFrame()
        return empty, empty, empty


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


def _fetch_market_cap_df(date_str: str, ticker: str) -> pd.DataFrame | None:
    """pykrx에서 시가총액 DataFrame 조회 (래퍼 — 테스트에서 mock 가능)"""
    return stock.get_market_cap(date_str, date_str, ticker)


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
        if fund_df is not None and not fund_df.empty:
            row = fund_df.iloc[-1]
            per = _safe_float(row.get("PER"))
            pbr = _safe_float(row.get("PBR"))
            eps = _safe_float(row.get("EPS"))
            bps = _safe_float(row.get("BPS"))
    except Exception as e:
        logger.warning("pykrx fundamental failed for %s: %s", ticker, e)
        return []

    try:
        cap_df = _fetch_market_cap_df(date_str, ticker)
        if cap_df is not None and not cap_df.empty:
            market_cap_val = _safe_float(cap_df.iloc[-1].get("시가총액"))
    except Exception as e:
        logger.warning("pykrx market cap failed for %s: %s", ticker, e)

    # yfinance 추가 지표
    yf_ticker = _get_yf_ticker(ticker)
    info = _get_yfinance_info(yf_ticker)
    income, balance, cashflow = _get_yfinance_financials(yf_ticker)

    def _from_info(key):
        return _safe_float(info.get(key))

    # yfinance fallback: pykrx가 빈 데이터 반환 시 대체
    if market_cap_val is None:
        market_cap_val = _from_info("marketCap")
    if per is None:
        per = _from_info("trailingPE") or _from_info("forwardPE")
    if pbr is None:
        pbr = _from_info("priceToBook")

    metrics = FinancialMetrics(
        ticker=ticker,
        report_period=end_date,
        period=period,
        currency="KRW",
        market_cap=market_cap_val,
        enterprise_value=_from_info("enterpriseValue"),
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
    yf_ticker = _get_yf_ticker(ticker)
    income, balance, cashflow = _get_yfinance_financials(yf_ticker)

    # 전체 재무제표 행을 하나의 dict로 통합
    all_series: dict[str, pd.Series] = {}
    for df in [income, balance, cashflow]:
        if df is not None and not df.empty:
            for idx in df.index:
                all_series[str(idx)] = df.loc[idx]

    # 기간(컬럼) 목록 결정
    columns_to_use = None
    for df in [income, balance, cashflow]:
        if df is not None and not df.empty:
            columns_to_use = df.columns
            break

    if columns_to_use is None:
        return []

    results = []
    for col in list(columns_to_use)[:limit]:
        date_str = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
        item = LineItem(ticker=ticker, report_period=date_str, period=period, currency="KRW")
        for li_name in line_items:
            val = None
            for key, series in all_series.items():
                if li_name.lower() in key.lower():
                    raw = series.get(col) if hasattr(series, "get") else None
                    val = _safe_float(raw)
                    break
            if val is not None:
                setattr(item, li_name, val)
        results.append(item)

    return results[:limit]


def get_insider_trades(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str = None,
) -> list[InsiderTrade]:
    """한국 주식은 내부자 거래 데이터 미제공"""
    return []


def get_company_news(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str = None,
) -> list[CompanyNews]:
    """뉴스 데이터 미제공"""
    return []


def get_market_cap(
    ticker: str,
    end_date: str,
    api_key: str = None,
) -> float | None:
    """pykrx로 시가총액 조회"""
    date_str = _date_to_str(end_date)
    try:
        df = _fetch_market_cap_df(date_str, ticker)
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
