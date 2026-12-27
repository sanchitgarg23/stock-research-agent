"""A made-up company, so the app can be tried without internet."""
import random
from datetime import date, timedelta

import pandas as pd

SAMPLE_SYMBOL = "SAMPLE.NS"

SAMPLE_INFO = {
    "longName": "Sample Foods Limited (made-up)",
    "currency": "INR",
    "sector": "Consumer Defensive",
    "marketCap": 250_000_000_000,
    "trailingPE": 28.4,
    "revenueGrowth": 0.12,
    "profitMargins": 0.145,
    "debtToEquity": 45.0,
}


# Two more made-up companies, used only on the Compare tab.
SAMPLE_PEERS = {
    "RIVAL.NS": (11, {
        "longName": "Rival Snacks Limited (made-up)", "currency": "INR", "sector": "Consumer Defensive",
        "marketCap": 90_000_000_000, "trailingPE": 41.2, "revenueGrowth": 0.24,
        "profitMargins": 0.06, "debtToEquity": 110.0,
    }),
    "STEADY.NS": (23, {
        "longName": "Steady Grains Limited (made-up)", "currency": "INR", "sector": "Consumer Defensive",
        "marketCap": 400_000_000_000, "trailingPE": 17.9, "revenueGrowth": 0.03,
        "profitMargins": 0.19,
    }),
}


def sample_prices(seed: int = 7) -> pd.Series:
    """250 weekday prices. The fixed seed gives the same prices every time."""
    rng = random.Random(seed)
    day, price = date(2025, 1, 1), 500.0
    days, prices = [], []
    while len(prices) < 250:
        if day.weekday() < 5:
            price *= 1 + rng.gauss(0.0006, 0.012)
            days.append(day)
            prices.append(round(price, 2))
        day += timedelta(days=1)
    return pd.Series(prices, index=pd.to_datetime(days), name="Close")
