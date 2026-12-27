import math

import pandas as pd
import pytest
from yfinance.exceptions import YFPricesMissingError, YFRateLimitError

import market_data
from market_data import MarketDataError, clean_symbol, fetch, make_facts
from sample import SAMPLE_INFO, sample_prices


def fake_ticker(monkeypatch, closes=(), info=None, history_error=None, info_error=None, news=None):
    class FakeTicker:
        def __init__(self, symbol):
            pass

        def history(self, period):
            assert period == "1y"
            if history_error:
                raise history_error
            return pd.DataFrame({"Close": list(closes)}, dtype=float)

        @property
        def info(self):
            if info_error:
                raise info_error
            return info or {}

        @property
        def news(self):
            if isinstance(news, Exception):
                raise news
            return news

    monkeypatch.setattr(market_data.yf, "Ticker", FakeTicker)


def test_one_year_change_matches_hand_calculation():
    # 200 to 250 is a rise of 50, and 50 / 200 = 25%
    facts = make_facts("X.NS", {}, [200, 180, 300, 250])
    assert facts.change_1y_pct == 25.0
    assert (facts.price, facts.high_52w, facts.low_52w) == (250, 300, 180)


@pytest.mark.parametrize("bad", [None, "n/a", math.nan, math.inf, -math.inf, True])
def test_unusable_values_become_none_not_zero(bad):
    keys = ["marketCap", "trailingPE", "revenueGrowth", "profitMargins", "debtToEquity"]
    facts = make_facts("X.NS", dict.fromkeys(keys, bad), [1, 2])
    assert facts.market_cap is None
    assert facts.pe is None
    assert facts.revenue_growth_pct is None
    assert facts.profit_margin_pct is None
    assert facts.debt_to_equity is None


def test_fractions_become_percentages():
    facts = make_facts("X.NS", {"revenueGrowth": 0.12, "profitMargins": -0.05}, [1, 2])
    assert facts.revenue_growth_pct == 12
    assert facts.profit_margin_pct == -5


def test_real_zero_is_kept():
    assert make_facts("X.NS", {"debtToEquity": 0}, [1, 2]).debt_to_equity == 0


@pytest.mark.parametrize("closes", [[], [math.nan]])
def test_no_prices_gives_not_found(monkeypatch, closes):
    fake_ticker(monkeypatch, closes=closes)
    with pytest.raises(MarketDataError, match="No data found. For NSE stocks add .NS"):
        fetch("NOPE")


def test_missing_ticker_error_gives_not_found(monkeypatch):
    fake_ticker(monkeypatch, history_error=YFPricesMissingError("NOPE", ""))
    with pytest.raises(MarketDataError, match="No data found"):
        fetch("NOPE")


@pytest.mark.parametrize("where", ["history_error", "info_error"])
@pytest.mark.parametrize("error", [YFRateLimitError(), TimeoutError("slow")])
def test_blocked_or_timeout_message(monkeypatch, where, error):
    fake_ticker(monkeypatch, closes=[1, 2], **{where: error})
    with pytest.raises(MarketDataError, match="Yahoo Finance is not responding"):
        fetch("TCS.NS")


def test_fetch_returns_facts_and_prices(monkeypatch):
    fake_ticker(monkeypatch, closes=[100, math.nan, 110], info={"longName": "Test", "currency": "INR"})
    facts, prices = fetch(" tcs.ns ")
    assert (facts.symbol, facts.name, facts.change_1y_pct) == ("TCS.NS", "Test", 10)
    assert prices.tolist() == [100, 110]


@pytest.mark.parametrize("text,expected", [(" tcs .ns ", "TCS.NS"), ("m&m.ns", "M&M.NS"), ("^nsei", "^NSEI")])
def test_clean_symbol(text, expected):
    assert clean_symbol(text) == expected


@pytest.mark.parametrize("text", ["", "  ", "TCS/NS", "A;B", "../X", "..", "टीसीएस"])
def test_invalid_symbol(text):
    with pytest.raises(MarketDataError, match="Enter a valid stock symbol."):
        clean_symbol(text)


def test_sample_is_250_repeatable_prices():
    prices = sample_prices()
    assert len(prices) == 250
    assert prices.equals(sample_prices())
    assert make_facts("SAMPLE.NS", SAMPLE_INFO, prices.tolist()).currency == "INR"


def story(title="T", url="https://example.com/a", date="2026-12-01T10:00:00Z"):
    return {"content": {"title": title, "canonicalUrl": {"url": url}, "pubDate": date,
                        "provider": {"displayName": "Paper"}, "summary": ""}}


def test_news_is_tidied_and_newest_first(monkeypatch):
    fake_ticker(monkeypatch, news=[
        story("Old"), story("New", date="2026-12-05T10:00:00Z"), story("No date", date=None),
        story(""), story("Bad link", url="javascript:alert(1)"), {"content": None}, None,
    ])
    news = market_data.fetch_news("TCS.NS")
    assert [item.title for item in news] == ["New", "Old", "No date"]
    assert news[0].publisher == "Paper"
    assert news[2].published is None


def test_news_falls_back_to_second_link():
    entry = story(url=None)
    entry["content"]["clickThroughUrl"] = {"url": "https://example.com/b"}
    assert market_data.make_news([entry])[0].url == "https://example.com/b"


def test_no_news_is_an_empty_list(monkeypatch):
    fake_ticker(monkeypatch, news=None)
    assert market_data.fetch_news("TCS.NS") == []


def test_news_failure_message(monkeypatch):
    fake_ticker(monkeypatch, news=YFRateLimitError())
    with pytest.raises(MarketDataError, match="not responding"):
        market_data.fetch_news("TCS.NS")


def test_split_symbols():
    assert market_data.split_symbols("tcs.ns, INFY.NS,, tcs.ns ,") == ["TCS.NS", "INFY.NS"]


@pytest.mark.parametrize("text", ["", "A", "A, a", "A,B,C,D,E"])
def test_compare_needs_two_to_four_symbols(text):
    with pytest.raises(MarketDataError, match="Enter 2 to 4 different symbols"):
        market_data.split_symbols(text)


def test_start_at_100_matches_hand_calculation():
    # A starts a day earlier, so both must start at 100 on 2 January.
    # B's exchange is shut on 3 January, so its last price is carried forward.
    a = pd.Series([50.0, 100, 110, 120], index=pd.date_range("2026-01-01", periods=4, tz="Asia/Kolkata"))
    b = pd.Series([20.0, 10], index=pd.DatetimeIndex(["2026-01-02", "2026-01-04"], tz="America/New_York"))
    table = market_data.start_at_100({"A": a, "B": b})
    assert table["A"].round(6).tolist() == [100, 110, 120]
    assert table["B"].tolist() == [100, 100, 50]


def test_start_at_100_with_no_shared_days_is_empty():
    assert market_data.start_at_100({"A": pd.Series([1.0], index=pd.to_datetime(["2026-01-01"])),
                                     "B": pd.Series([], index=pd.to_datetime([]), dtype=float)}).empty


def test_yearly_results(monkeypatch):
    days = pd.to_datetime(["2025-03-31", "2026-03-31", "2024-03-31"])

    class FakeTicker:
        info = {"currency": "INR", "financialCurrency": "USD"}
        income_stmt = pd.DataFrame([[100.0, 120.0, math.nan]], index=["Total Revenue"], columns=days)
        balance_sheet = pd.DataFrame([[5.0, 0.0, math.nan]], index=["Total Debt"], columns=days)
        cashflow = pd.DataFrame()

        def __init__(self, symbol):
            pass

    monkeypatch.setattr(market_data.yf, "Ticker", FakeTicker)
    currency, years = market_data.fetch_results("INFY.NS")
    assert currency == "USD"
    assert [(y.year_end, y.revenue, y.total_debt, y.net_profit) for y in years] == [
        ("2026-03-31", 120, 0, None), ("2025-03-31", 100, 5, None)]


def test_search_keeps_only_shares_indexes_and_funds(monkeypatch):
    class FakeSearch:
        quotes = [
            {"symbol": "AAPL", "longname": "Apple Inc.", "exchDisp": "NASDAQ", "quoteType": "EQUITY"},
            {"symbol": "SAAPL=F", "quoteType": "FUTURE"},
        ]

        def __init__(self, *args, **kwargs):
            pass

    monkeypatch.setattr(market_data.yf, "Search", FakeSearch)
    assert [m.symbol for m in market_data.search_symbols("apple")] == ["AAPL"]
