import logging
import os
import datetime
import pandas as pd
from pathlib import Path

logger = logging.getLogger(__name__)

# 캐시 경로
CACHE_DIR = Path.home() / ".cache" / "ai-hedge-fund"
CACHE_FILE = CACHE_DIR / "kr_stocks.csv"
CACHE_TTL_HOURS = 24

# 번들 정적 종목 목록 (pykrx KRX API 실패 시 폴백)
_STATIC_CSV = Path(__file__).parent / "kr_stocks_static.csv"


class StockNotFoundError(ValueError):
    """종목명을 찾을 수 없을 때 발생"""
    def __init__(self, name: str, candidates: list[tuple[str, str, str]]):
        self.name = name
        self.candidates = candidates  # [(이름, 코드, 시장), ...]
        super().__init__(f"'{name}' 종목을 찾을 수 없습니다. 후보: {[c[0] for c in candidates[:5]]}")


def _load_static_fallback() -> dict[str, tuple[str, str]]:
    """번들 정적 CSV에서 종목 목록 로드"""
    if not _STATIC_CSV.exists():
        logger.warning("Static stock list CSV not found: %s", _STATIC_CSV)
        return {}
    try:
        df = pd.read_csv(_STATIC_CSV, dtype=str)
        return dict(zip(df["name"], zip(df["code"], df["market"])))
    except Exception as e:
        logger.warning("Failed to load static stock list: %s", e)
        return {}


def _fetch_stock_list() -> dict[str, tuple[str, str]]:
    """pykrx로 KOSPI + KOSDAQ 전체 종목 목록 가져오기. {이름: (코드, 시장)}

    pykrx의 get_market_ticker_list는 KRX 데이터 API를 사용합니다.
    KRX API가 응답하지 않거나(HTTP 400), get_nearest_business_day_in_a_week
    IndexError 발생 시 정적 폴백 목록을 사용합니다.
    """
    from pykrx import stock

    result = {}
    try:
        import datetime as _dt
        # 최근 거래일 계산 (주말 제외)
        today = _dt.date.today()
        weekday = today.weekday()
        if weekday == 5:  # 토요일
            today -= _dt.timedelta(days=1)
        elif weekday == 6:  # 일요일
            today -= _dt.timedelta(days=2)
        date_str = today.strftime("%Y%m%d")

        for market in ["KOSPI", "KOSDAQ"]:
            try:
                tickers = stock.get_market_ticker_list(date=date_str, market=market)
            except Exception as e:
                logger.warning("get_market_ticker_list failed for %s: %s", market, e)
                tickers = []

            if not tickers:
                logger.warning("Empty ticker list from pykrx for %s on %s", market, date_str)
                continue

            for ticker in tickers:
                try:
                    name = stock.get_market_ticker_name(ticker)
                    if name:
                        result[name] = (ticker, market)
                except Exception as e:
                    logger.warning("Failed to get ticker name for %s: %s", ticker, e)
                    continue
    except Exception as e:
        logger.warning("pykrx stock list fetch failed: %s", e)

    if not result:
        logger.warning("pykrx returned no stocks — using static fallback list")
        result = _load_static_fallback()

    return result


def _load_cache() -> dict[str, tuple[str, str]] | None:
    """캐시 파일이 유효하면 로드, 아니면 None"""
    if not CACHE_FILE.exists():
        return None
    mtime = datetime.datetime.fromtimestamp(CACHE_FILE.stat().st_mtime)
    if datetime.datetime.now() - mtime > datetime.timedelta(hours=CACHE_TTL_HOURS):
        return None
    df = pd.read_csv(CACHE_FILE, dtype=str)
    return dict(zip(df["name"], zip(df["code"], df["market"])))


def _save_cache(stock_list: dict[str, tuple[str, str]]) -> None:
    """종목 목록을 캐시 파일에 저장"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    rows = [{"name": name, "code": code, "market": market} for name, (code, market) in stock_list.items()]
    pd.DataFrame(rows).to_csv(CACHE_FILE, index=False)


def load_kr_stock_list() -> dict[str, tuple[str, str]]:
    """전체 종목 목록 반환. 캐시 우선, 없으면 pykrx에서 로드."""
    cached = _load_cache()
    if cached is not None:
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
    한글 종목명 리스트를 [(코드, 시장), ...]로 변환.
    정확히 매칭되지 않으면 StockNotFoundError raise.
    """
    stock_list = load_kr_stock_list()
    result = []
    for name in names:
        match = name_to_code(name, stock_list)
        if match:
            result.append(match)
            continue
        candidates = find_candidates(name, stock_list)
        raise StockNotFoundError(name, candidates)
    return result


def resolve_tickers_interactive(names: list[str]) -> list[tuple[str, str]]:
    """
    CLI용: resolve_tickers와 같지만, 매칭 실패 시 사용자에게 선택 요청.
    """
    stock_list = load_kr_stock_list()
    result = []
    for name in names:
        match = name_to_code(name, stock_list)
        if match:
            result.append(match)
            continue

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
