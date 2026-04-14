import pytest
from unittest.mock import patch, MagicMock
import pandas as pd

from src.data.models import Price, FinancialMetrics, LineItem, InsiderTrade, CompanyNews
from src.tools.kr_api import search_line_items


@pytest.fixture(autouse=True)
def clear_cache():
    """각 테스트 전 캐시 초기화"""
    from src.data.cache import get_cache
    cache = get_cache()
    cache._prices_cache.clear()
    cache._financial_metrics_cache.clear()
    cache._line_items_cache.clear()
    cache._insider_trades_cache.clear()
    cache._company_news_cache.clear()
    yield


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
             patch("src.tools.kr_api._fetch_market_cap_df") as mock_cap_fn, \
             patch("src.tools.kr_api._get_yfinance_info", return_value={}), \
             patch("src.tools.kr_api._get_yfinance_financials", return_value=(pd.DataFrame(), pd.DataFrame(), pd.DataFrame())):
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

        with patch("src.tools.kr_api._fetch_market_cap_df") as mock_fn:
            mock_fn.return_value = mock_cap
            from src.tools.kr_api import get_market_cap
            result = get_market_cap("005930", "2024-01-31")

        assert result == 400_000_000_000_000

    def test_returns_none_on_failure(self):
        with patch("src.tools.kr_api._fetch_market_cap_df", side_effect=Exception("err")):
            from src.tools.kr_api import get_market_cap
            result = get_market_cap("005930", "2024-01-31")
        assert result is None


class TestSearchLineItems:
    def test_returns_line_items_from_yfinance(self):
        """yfinance 재무제표에서 라인 아이템 반환"""
        mock_income = pd.DataFrame(
            {"2023-12-31": [1_000_000, 200_000]},
            index=["Total Revenue", "Operating Income"],
        )
        mock_income.columns = pd.to_datetime(mock_income.columns)

        with patch("src.tools.kr_api._get_yfinance_financials",
                   return_value=(mock_income, pd.DataFrame(), pd.DataFrame())):
            result = search_line_items("005930", ["revenue", "operating"], "2024-01-31")

        assert len(result) >= 1
        assert isinstance(result[0], LineItem)

    def test_returns_empty_on_failure(self):
        """yfinance 오류 시 빈 리스트"""
        with patch("src.tools.kr_api._get_yfinance_financials",
                   return_value=(pd.DataFrame(), pd.DataFrame(), pd.DataFrame())):
            result = search_line_items("005930", ["revenue"], "2024-01-31")
        assert result == []
