"""Get the data from Yahoo Finance and tidy it."""
import math
import re
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFTickerMissingError

from models import Facts


def _number(value, times: float = 1):
    """Return a normal number, or None if the value is missing or unusable."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(value * times, 2) if math.isfinite(value) else None


def make_facts(symbol: str, info: dict, closes: list[float]) -> Facts:
    closes = [float(c) for c in closes if c is not None and math.isfinite(c)]
    if not closes:
        raise ValueError("No prices were found for this symbol.")
    return Facts(
        symbol=symbol,
        name=info.get("longName") or info.get("shortName") or symbol,
        currency=info.get("currency"),
        sector=info.get("sector"),
        price=_number(closes[-1]),
        change_1y_pct=_number((closes[-1] / closes[0] - 1) * 100) if closes[0] else None,
        high_52w=_number(max(closes)),
        low_52w=_number(min(closes)),
        market_cap=_number(info.get("marketCap")),
        pe=_number(info.get("trailingPE")),
        revenue_growth_pct=_number(info.get("revenueGrowth"), 100),
        profit_margin_pct=_number(info.get("profitMargins"), 100),
        debt_to_equity=_number(info.get("debtToEquity")),
        fetched_at=datetime.now(timezone.utc),
    )


INVALID_SYMBOL = "Enter a valid stock symbol."
NOT_FOUND = "No data found. For NSE stocks add .NS, for example TCS.NS."
NOT_RESPONDING = "Yahoo Finance is not responding. Try again in a few minutes."

# By default yfinance hides connection problems and returns an empty table,
# which would look the same as "symbol not found".
yf.config.debug.hide_exceptions = False


class MarketDataError(RuntimeError):
    """The message is safe to show to the user."""


def clean_symbol(text: str) -> str:
    symbol = "".join(text.split()).upper()
    if not re.fullmatch(r"[A-Z0-9.\-^&]+", symbol) or not re.search(r"[A-Z0-9]", symbol):
        raise MarketDataError(INVALID_SYMBOL)
    return symbol


def _is_404(error: Exception) -> bool:
    return getattr(getattr(error, "response", None), "status_code", None) == 404


def fetch(symbol: str) -> tuple[Facts, pd.Series]:
    """Return the facts and one year of daily closing prices."""
    symbol = clean_symbol(symbol)
    ticker = yf.Ticker(symbol)
    try:
        history = ticker.history(period="1y")
    except Exception as error:
        missing = isinstance(error, YFTickerMissingError) or _is_404(error)
        raise MarketDataError(NOT_FOUND if missing else NOT_RESPONDING) from error
    if history is None or history.empty or "Close" not in history:
        raise MarketDataError(NOT_FOUND)
    prices = history["Close"].dropna()
    if prices.empty:
        raise MarketDataError(NOT_FOUND)

    try:
        info = ticker.info or {}
    except Exception as error:
        if not _is_404(error):
            raise MarketDataError(NOT_RESPONDING) from error
        info = {}  # prices exist but there is no company page
    return make_facts(symbol, info, prices.tolist()), prices
