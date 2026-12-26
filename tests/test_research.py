import pytest

import llm
import research
from market_data import make_facts
from models import Explanation
from sample import SAMPLE_INFO, sample_prices


@pytest.fixture
def facts():
    return make_facts("SAMPLE.NS", SAMPLE_INFO, sample_prices().tolist())


def fake_ask(monkeypatch, answer=None, error=None):
    calls = []

    def ask(system, user, schema):
        calls.append((system, user, schema))
        if error:
            raise error
        return answer

    monkeypatch.setattr(llm, "ask", ask)
    return calls


def test_rupee_stock_never_shows_dollar(facts):
    text = research.facts_to_text(facts)
    assert "$" not in text
    assert "INR 250.00 billion" in text
    assert "Debt compared with equity: 45.00%" in text


def test_missing_items_are_marked_not_zero():
    text = research.facts_to_text(make_facts("X.NS", {}, [1, 2]))
    assert "Market value: not available" in text
    assert "Revenue growth: not available" in text
    assert "Sector: not available" in text


def test_london_market_value_is_in_pounds_not_pence():
    rows = research.number_rows(make_facts("X.L", {"currency": "GBp", "marketCap": 2e9}, [100, 200]))
    assert rows["52-week high (close)"] == "GBp 200.00"
    assert rows["Market value"] == "GBP 2.00 billion"


@pytest.mark.parametrize("advice", [
    "You should buy now.", "SELL it!", "Investors may hold.", "The target price is 500.",
])
def test_advice_sentence_is_removed(advice):
    assert research.remove_advice(f"Growth is 12.5%. {advice} Debt is low.") == "Growth is 12.5%. Debt is low."


def test_shareholders_sentence_is_kept():
    text = "Profit belongs to shareholders. Household products sell."
    assert research.remove_advice(text) == "Profit belongs to shareholders."


def test_explain_cleans_the_answer(monkeypatch, facts):
    calls = fake_ask(monkeypatch, Explanation(
        overview="It makes food. Buy it.",
        strengths=["a", "b", "c", "d"],
        risks=["Sell now."],
        check_next=["Check debt."],
    ))
    result, error = research.explain(facts)
    assert error is None
    assert result == Explanation(
        overview="It makes food.", strengths=["a", "b", "c"], risks=[], check_next=["Check debt."]
    )
    assert calls == [(research.SYSTEM_PROMPT, research.facts_to_text(facts), Explanation)]


class GoogleRateLimitError(Exception):
    pass


@pytest.mark.parametrize("error,message", [
    (llm.MissingKeyError("GOOGLE_API_KEY is missing."), "GOOGLE_API_KEY is missing."),
    (GoogleRateLimitError("quota"), research.RATE_LIMIT),
    (RuntimeError("Error 429 RESOURCE_EXHAUSTED"), research.RATE_LIMIT),
    (RuntimeError("bad key SECRET123"), "The AI request failed. Please try again. (RuntimeError)"),
])
def test_ai_errors_become_safe_messages(monkeypatch, facts, error, message):
    fake_ask(monkeypatch, error=error)
    assert research.explain(facts) == (None, message)
