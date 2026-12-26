from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import llm
import market_data
from models import Explanation

APP = str(Path(__file__).parent.parent / "app.py")
DISCLAIMER = "For learning only. Not financial advice. Data may be delayed or wrong."


@pytest.fixture(autouse=True)
def offline_and_no_key(monkeypatch):
    # Empty, not deleted, so a real .env file can never fill them in.
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_MODEL", llm.DEFAULT_MODEL)

    class NoInternet:
        def __init__(self, symbol):
            raise AssertionError("A test tried to use the internet")

    monkeypatch.setattr(market_data.yf, "Ticker", NoInternet)
    st.cache_data.clear()


def open_page():
    page = AppTest.from_file(APP, default_timeout=30).run()
    assert not page.exception
    return page


def click(page, label):
    next(b for b in page.button if b.label == label).click()
    page.run()
    assert not page.exception
    return page


def all_text(page):
    parts = [e.value for kind in ("title", "header", "subheader", "markdown", "caption", "warning", "error")
             for e in page.get(kind)]
    parts += [f"{m.label} {m.value}" for m in page.metric]
    parts += [t.value.to_string() for t in page.table]
    return "\n".join(map(str, parts))


def test_page_opens_without_key():
    page = open_page()
    assert DISCLAIMER in all_text(page)
    assert next(b for b in page.button if b.label == "Research").disabled


def test_sample_shows_numbers_when_ai_has_no_key():
    page = click(open_page(), "Use sample company")
    text = all_text(page)
    assert "Made-up data" in text
    assert "28.40" in text and "INR" in text
    assert "$" not in text
    assert "GOOGLE" in page.error[0].value and "is missing" in page.error[0].value
    assert DISCLAIMER in text


def test_real_symbol_flow_and_15_minute_cache(monkeypatch):
    fetches = []

    class FakeTicker:
        info = {"longName": "Test Company", "currency": "INR"}

        def __init__(self, symbol):
            fetches.append(symbol)

        def history(self, period):
            return pd.DataFrame({"Close": [100.0, 110.0]}, index=pd.to_datetime(["2026-01-01", "2026-12-01"]))

    monkeypatch.setattr(market_data.yf, "Ticker", FakeTicker)
    monkeypatch.setattr(llm, "ask", lambda *a: Explanation(overview="A simple overview.", risks=["One risk."]))
    page = open_page()
    page.text_input[0].set_value(" test.ns ").run()
    click(page, "Research")
    text = all_text(page)
    for expected in ("Test Company", "10.00%", "Not available", "A simple overview.", "One risk."):
        assert expected in text
    assert not page.error
    click(page, "Research")
    assert fetches == ["TEST.NS"]


def test_numbers_still_show_when_ai_fails(monkeypatch):
    def broken(*args):
        raise RuntimeError("SECRET123")

    monkeypatch.setattr(llm, "ask", broken)
    text = all_text(click(open_page(), "Use sample company"))
    assert "28.40" in text
    assert "The AI request failed. Please try again." in text
    assert "SECRET123" not in text


def test_invalid_symbol_shows_message_and_clears_old_result():
    page = click(open_page(), "Use sample company")
    page.text_input[0].set_value("A/B").run()
    click(page, "Research")
    assert [e.value for e in page.error] == ["Enter a valid stock symbol."]
    assert not page.metric
    assert DISCLAIMER in all_text(page)
