from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

import llm
import market_data
from models import Comparison, Explanation, NewsPoint, NewsSummary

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
    monkeypatch.setattr(market_data.yf, "Search", NoInternet)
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
        news = []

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
    assert fetches == ["TEST.NS", "TEST.NS"]  # prices once, news once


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


def fake_yahoo(monkeypatch, news=(), missing=()):
    class FakeTicker:
        def __init__(self, symbol):
            self.symbol = symbol
            self.info = {"longName": f"{symbol} Company", "currency": "INR" if symbol.endswith(".NS") else "USD"}

        def history(self, period):
            if self.symbol in missing:
                return pd.DataFrame()
            return pd.DataFrame({"Close": [100.0, 110.0]}, index=pd.to_datetime(["2026-01-01", "2026-12-01"]))

        @property
        def news(self):
            if isinstance(news, Exception):
                raise news
            return list(news)

    monkeypatch.setattr(market_data.yf, "Ticker", FakeTicker)


def fake_ai(system, user, schema):
    return {
        Explanation: Explanation(overview="A simple overview."),
        NewsSummary: NewsSummary(points=[NewsPoint(text="It opened a plant.", sources=[1])]),
        Comparison: Comparison(overview="They differ.", differences=["One grew faster."]),
    }[schema]


STORY = {"content": {"title": "A opens [big] plant", "canonicalUrl": {"url": "https://example.com/a(1)"},
                     "pubDate": "2026-12-01T10:00:00Z", "provider": {"displayName": "Paper"}}}


def research_symbol(symbol):
    page = open_page()
    page.text_input[0].set_value(symbol).run()
    return click(page, "Research")


def compare_symbols(text):
    page = open_page()
    page.text_input[1].set_value(text).run()
    return click(page, "Compare")


def test_news_shows_headline_and_summary_with_links(monkeypatch):
    fake_yahoo(monkeypatch, news=[STORY])
    monkeypatch.setattr(llm, "ask", fake_ai)
    text = all_text(research_symbol("A.NS"))
    assert "It opened a plant. ([source 1](https://example.com/a%281%29))" in text
    assert r"[A opens \[big\] plant](https://example.com/a%281%29) (Paper, 01 Dec 2026)" in text


def test_numbers_still_show_when_news_fails(monkeypatch):
    fake_yahoo(monkeypatch, news=TimeoutError("slow"))
    monkeypatch.setattr(llm, "ask", fake_ai)
    text = all_text(research_symbol("A.NS"))
    assert "10.00%" in text and "A simple overview." in text
    assert "Yahoo Finance is not responding" in text


def test_headlines_still_show_when_ai_has_no_key(monkeypatch):
    fake_yahoo(monkeypatch, news=[STORY])
    text = all_text(research_symbol("A.NS"))
    assert "https://example.com/a%281%29" in text
    assert "is missing" in text


def test_sample_comparison_works_offline_without_key():
    text = all_text(click(open_page(), "Use sample companies"))
    for expected in ("Made-up data", "SAMPLE.NS", "RIVAL.NS", "STEADY.NS", "Not available", "is missing"):
        assert expected in text
    assert "$" not in text


def test_comparison_continues_without_a_bad_symbol(monkeypatch):
    fake_yahoo(monkeypatch, missing=["NOPE"])
    monkeypatch.setattr(llm, "ask", fake_ai)
    page = compare_symbols("A.NS, B, NOPE")
    text = all_text(page)
    assert "A.NS Company" in text and "B Company" in text and "One grew faster." in text
    assert "NOPE: No data found" in page.error[0].value.replace("\\", "")
    assert "different currencies" in page.info[0].value


@pytest.mark.parametrize("text,message", [
    ("A.NS", "Enter 2 to 4 different symbols"),
    ("A.NS, NOPE", "At least 2 companies are needed"),
])
def test_comparison_needs_two_companies(monkeypatch, text, message):
    fake_yahoo(monkeypatch, missing=["NOPE"])
    page = compare_symbols(text)
    assert message in page.error[-1].value
    assert not page.table


def fake_search(monkeypatch, *symbols):
    class FakeSearch:
        def __init__(self, name, **options):
            self.quotes = [{"symbol": s, "longname": "Infosys Limited", "exchDisp": "NSE", "quoteType": "EQUITY"}
                           for s in symbols]

    monkeypatch.setattr(market_data.yf, "Search", FakeSearch)


def options(page):
    return [b.key for b in page.button if b.key]


def type_in(page, box, text):
    page.text_input[box].set_value(text).run()
    assert not page.exception
    return page


def test_typing_a_name_shows_options_and_choosing_one_researches_it(monkeypatch):
    fake_yahoo(monkeypatch)
    fake_search(monkeypatch, "INFY", "INFY.NS")
    monkeypatch.setattr(llm, "ask", fake_ai)
    page = type_in(open_page(), 0, "infosys")
    assert options(page) == ["one INFY", "one INFY.NS"]
    page.button(key="one INFY.NS").click().run()
    assert not page.exception
    assert "INFY.NS Company" in all_text(page)
    assert page.text_input[0].value == "INFY.NS"
    assert options(page) == []


def test_no_options_for_one_letter_no_match_or_failed_search(monkeypatch):
    page = type_in(open_page(), 0, "infosys")  # the search fails here
    assert options(page) == [] and not page.error
    fake_search(monkeypatch)
    assert options(type_in(page, 0, "zzzz")) == []
    fake_search(monkeypatch, "INFY")
    assert options(type_in(page, 0, "i")) == []


def test_comparison_options_fill_in_the_last_name(monkeypatch):
    fake_yahoo(monkeypatch)
    fake_search(monkeypatch, "INFY", "INFY.NS")
    monkeypatch.setattr(llm, "ask", fake_ai)
    page = type_in(open_page(), 1, "A.NS, infosys")
    page.button(key="several INFY.NS").click().run()
    assert page.text_input[1].value == "A.NS, INFY.NS, "
    assert options(page) == []
    assert "INFY.NS Company" in all_text(click(page, "Compare"))


def ask_agent(page, question, monkeypatch, *replies):
    waiting = list(replies)
    monkeypatch.setattr(llm, "chat", lambda *args: waiting.pop(0) if len(waiting) > 1 else waiting[0])
    page.chat_input[0].set_value(question).run()
    assert not page.exception
    return page


def look_up(*names):
    return AIMessage("", tool_calls=[{"name": n, "args": {"symbol": "A.NS"}, "id": n} for n in names])


def test_chat_shows_checked_answer_sources_and_steps(monkeypatch):
    fake_yahoo(monkeypatch, news=[STORY])
    page = ask_agent(open_page(), "Why?", monkeypatch, look_up("get_key_numbers", "get_news"),
                     AIMessage("It rose 10% [S1].\n- It opened a plant [S2]."))
    text = all_text(page)
    assert "It rose 10%" in text and "1 number was checked and found" in text
    assert "Key numbers for A.NS" in text and "Got news for A.NS" in text
    assert text.count("https://example.com/a%281%29") == 2  # in the answer and in Sources
    assert not page.warning


def test_chat_warns_about_a_wrong_number(monkeypatch):
    fake_yahoo(monkeypatch)
    page = ask_agent(open_page(), "Why?", monkeypatch, look_up("get_key_numbers"), AIMessage("It rose 55% [S1]."))
    assert "55%" in page.warning[0].value and "not found in the data" in page.warning[0].value
    assert "checked and found" not in all_text(page)


def test_chat_without_key_shows_message_and_can_be_cleared():
    page = open_page()
    page.chat_input[0].set_value("Why?").run()
    assert not page.exception
    assert "is missing" in page.error[0].value
    click(page, "Clear chat")
    assert not page.error and not page.chat_message
