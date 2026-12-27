"""Get the data from Yahoo Finance and tidy it."""
import math
import re
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFTickerMissingError

from models import Facts, Match, NewsItem, YearResult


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
COMPARE_COUNT = "Enter 2 to 4 different symbols, separated by commas."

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


def make_news(raw: list) -> list[NewsItem]:
    """Tidy Yahoo's news. Items without a title or a normal web link are dropped."""
    items = []
    for entry in raw or []:
        content = (entry or {}).get("content") or {}
        title = " ".join(str(content.get("title") or "").split())
        links = [(content.get(key) or {}).get("url") for key in ("canonicalUrl", "clickThroughUrl")]
        url = next((u for u in links if u and u.startswith(("https://", "http://"))), None)
        if not title or not url:
            continue
        published = pd.to_datetime(content.get("pubDate"), utc=True, errors="coerce")
        items.append(NewsItem(
            title=title,
            url=url,
            publisher=(content.get("provider") or {}).get("displayName"),
            published=None if pd.isna(published) else published.to_pydatetime(),
            summary=content.get("summary") or None,
        ))
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(items, key=lambda item: item.published or oldest, reverse=True)


def fetch_news(symbol: str) -> list[NewsItem]:
    try:
        return make_news(yf.Ticker(clean_symbol(symbol)).news)
    except MarketDataError:
        raise
    except Exception as error:
        raise MarketDataError(NOT_RESPONDING) from error


def split_symbols(text: str) -> list[str]:
    """Turn "TCS.NS, infy.ns" into clean symbols, without repeats."""
    symbols = list(dict.fromkeys(clean_symbol(part) for part in text.split(",") if part.strip()))
    if not 2 <= len(symbols) <= 4:
        raise MarketDataError(COMPARE_COUNT)
    return symbols


def start_at_100(prices: dict[str, pd.Series]) -> pd.DataFrame:
    """Rescale prices to start at 100 on the first day that every company has one."""
    columns = {}
    for symbol, series in prices.items():
        # Exchanges use different time zones, so compare by calendar day.
        days = pd.DatetimeIndex([pd.Timestamp(day.date()) for day in series.index])
        columns[symbol] = pd.Series(series.to_numpy(), index=days).groupby(level=0).last()
    # Fill days when only some exchanges were open with the last known price.
    table = pd.DataFrame(columns).sort_index().ffill().dropna()
    return table if table.empty else table / table.iloc[0] * 100


def fetch_results(symbol: str) -> tuple[str | None, list[YearResult]]:
    """Return the reporting currency and yearly results, newest first.

    The reporting currency can differ from the share price currency: Infosys
    trades in rupees in India but reports its results in US dollars.
    """
    rows = {
        "revenue": ("income_stmt", "Total Revenue"),
        "net_profit": ("income_stmt", "Net Income"),
        "total_debt": ("balance_sheet", "Total Debt"),
        "free_cash_flow": ("cashflow", "Free Cash Flow"),
    }
    ticker = yf.Ticker(clean_symbol(symbol))
    years: dict[str, dict] = {}
    try:
        currency = (ticker.info or {}).get("financialCurrency")
        for field, (table_name, row) in rows.items():
            table = getattr(ticker, table_name)
            if table is None or row not in table.index:
                continue
            for day, value in table.loc[row].items():
                number = _number(value)
                if number is not None:
                    years.setdefault(f"{day:%Y-%m-%d}", {})[field] = number
    except Exception as error:
        raise MarketDataError(NOT_FOUND if _is_404(error) else NOT_RESPONDING) from error
    return currency, [YearResult(year_end=day, **years[day]) for day in sorted(years, reverse=True)]


def search_symbols(name: str) -> list[Match]:
    """Find stock symbols from a company name."""
    try:
        quotes = yf.Search(name, max_results=8, news_count=0).quotes
    except Exception as error:
        raise MarketDataError(NOT_RESPONDING) from error
    return [
        Match(
            symbol=quote["symbol"],
            name=quote.get("longname") or quote.get("shortname") or quote["symbol"],
            exchange=quote.get("exchDisp") or "",
        )
        for quote in quotes
        if quote.get("symbol") and quote.get("quoteType") in {"EQUITY", "INDEX", "ETF"}
    ]
