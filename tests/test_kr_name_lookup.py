import pytest
from unittest.mock import patch, MagicMock
import pandas as pd

from src.tools.kr_name_lookup import name_to_code, load_kr_stock_list, resolve_tickers


class TestLoadKrStockList:
    def test_returns_dict_with_name_to_code(self):
        """종목 목록이 {이름: (코드, 시장)} dict로 반환되는지 확인"""
        with patch("src.tools.kr_name_lookup._fetch_stock_list") as mock_fetch, \
             patch("src.tools.kr_name_lookup._load_cache", return_value=None), \
             patch("src.tools.kr_name_lookup._save_cache"):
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

    def test_raises_stock_not_found_with_candidates(self):
        """정확히 매칭 안 되면 StockNotFoundError, candidates 포함"""
        from src.tools.kr_name_lookup import StockNotFoundError
        stock_list = {
            "삼성전자": ("005930", "KOSPI"),
            "삼성SDI": ("006400", "KOSPI"),
        }
        with patch("src.tools.kr_name_lookup.load_kr_stock_list", return_value=stock_list):
            with pytest.raises(StockNotFoundError) as exc_info:
                resolve_tickers(["삼성"])
        assert exc_info.value.name == "삼성"
        assert len(exc_info.value.candidates) == 2

    def test_raises_stock_not_found_no_candidates(self):
        """아예 없는 종목명도 StockNotFoundError"""
        from src.tools.kr_name_lookup import StockNotFoundError
        stock_list = {"삼성전자": ("005930", "KOSPI")}
        with patch("src.tools.kr_name_lookup.load_kr_stock_list", return_value=stock_list):
            with pytest.raises(StockNotFoundError):
                resolve_tickers(["없는종목xyz"])
