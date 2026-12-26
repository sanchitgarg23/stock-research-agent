import math

import pandas as pd
import pytest
from yfinance.exceptions import YFPricesMissingError, YFRateLimitError

import market_data
from market_data import MarketDataError, clean_symbol, fetch, make_facts
from sample import SAMPLE_INFO, sample_prices


def fake_ticker(monkeypatch, closes=(), info=None, history_error=None, info_error=None):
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
