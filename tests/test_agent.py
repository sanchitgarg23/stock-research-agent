from types import SimpleNamespace

import pandas as pd
import pytest
from langchain_core.messages import AIMessage, ToolMessage

import agent
import llm
from checker import NOT_FOUND, Evidence, Flag
from market_data import MarketDataError, make_facts
from models import Match, NewsItem, YearResult

PRICES = pd.Series([100.0, 80.0, 90.0], index=pd.to_datetime(["2026-01-30", "2026-02-27", "2026-03-31"]))


def fetch(symbol):
    if symbol == "NOPE":
        raise MarketDataError("No data found.")
    return make_facts(symbol, {"currency": "INR", "trailingPE": 17.35}, PRICES.tolist()), PRICES


DATA = SimpleNamespace(
    fetch=fetch,
    fetch_news=lambda s: [NewsItem(title="Tariffs hit exporters", url="https://example.com/1"),
                          NewsItem(title="Top stocks to buy", url="https://example.com/2")],
    fetch_results=lambda s: ("USD", [
        YearResult(year_end="2026-03-31", revenue=120e9, net_profit=30e9),
        YearResult(year_end="2025-03-31", revenue=100e9)]),
    search_symbols=lambda name: [Match(symbol="TCS.NS", name="Tata", exchange="NSE")],
)


def use(name, **args):
    return {"name": name, "args": args, "id": f"{name}-{args}"}


def calls(*items):
    return AIMessage("", tool_calls=list(items))


@pytest.fixture
def play(monkeypatch):
    """Run the agent with a fixed list of AI replies. Returns (answer, requests)."""
    def run(*replies, question="Why?", history=(), evidence=None):
        requests, waiting = [], list(replies)

        def chat(messages, tools, allow_tools=True):
            requests.append((list(messages), allow_tools))
            reply = waiting.pop(0) if len(waiting) > 1 else waiting[0]
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(llm, "chat", chat)
        evidence = Evidence() if evidence is None else evidence
        return agent.answer_question(question, list(history), evidence, DATA), requests

    return run


def test_uses_several_tools_then_answers(play):
    result, requests = play(
        calls(use("find_symbol", company_name="tcs")),
        calls(use("get_key_numbers", symbol="tcs.ns"), use("get_news", symbol="TCS.NS")),
        AIMessage("It fell 10% [S1]. Tariffs may be a reason [S2]."),
    )
    assert result.text == "It fell 10% [S1]. Tariffs may be a reason [S2]."
    assert (result.checked, result.flags, result.corrected, result.error) == (1, [], False, None)
    assert result.steps == [
        "Searched for the symbol of tcs", "Got key numbers for tcs.ns", "Got news for TCS.NS"]
    results = [m.content for m in requests[-1][0] if isinstance(m, ToolMessage)]
    assert results[1].startswith("[S1] Symbol: TCS.NS")
    assert "Top stocks to buy" not in results[2]


def test_wrong_number_is_sent_back_and_fixed(play):
    result, requests = play(
        calls(use("get_key_numbers", symbol="TCS.NS")),
        AIMessage("It fell 15% [S1]."), AIMessage("It fell 10% [S1]."),
    )
    assert "15%: not found in the data" in requests[-1][0][-1].content
    assert (result.text, result.flags, result.corrected) == ("It fell 10% [S1].", [], True)


def test_number_that_stays_wrong_is_flagged_after_one_retry(play):
    result, requests = play(calls(use("get_key_numbers", symbol="TCS.NS")), AIMessage("It fell 15% [S1]."))
    assert result.flags == [Flag("15%", NOT_FOUND)]
    assert len(requests) == 3


def test_ai_error_during_the_fix_keeps_the_flagged_draft(play):
    result, _ = play(
        calls(use("get_key_numbers", symbol="TCS.NS")), AIMessage("It fell 15% [S1]."), RuntimeError("429"))
    assert result.text and result.flags and result.error is None


def test_tool_problems_are_told_to_the_ai(play):
    result, requests = play(
        calls(use("get_key_numbers", symbol="NOPE"), use("get_news"), use("made_up", x=1)),
        AIMessage("No data was found."),
    )
    results = [m.content for m in requests[-1][0] if isinstance(m, ToolMessage)]
    assert results[0] == "No data found."
    assert results[1].startswith("The tool failed")
    assert results[2] == "There is no tool with that name."
    assert all(step.endswith("(no result)") for step in result.steps)


def test_agent_stops_when_the_ai_never_answers(play):
    result, requests = play(calls(use("get_key_numbers", symbol="TCS.NS")))
    assert len(requests) == agent.MAX_AI_REQUESTS
    assert requests[-1][1] is False
    assert result.text == agent.NO_ANSWER


def test_tool_limit(play):
    many = [use("get_key_numbers", symbol=f"A{n}") for n in range(20)]
    result, requests = play(calls(*many), AIMessage("Done."))
    assert len(result.steps) == agent.MAX_TOOL_CALLS
    assert requests[-1][1] is False
    assert len([m for m in requests[-1][0] if isinstance(m, ToolMessage)]) == 20


def test_advice_and_invented_citations_are_removed(play):
    result, _ = play(AIMessage("**Growth** is steady [S9]. You should buy it. [S1]\n- Debt is low."))
    assert result.text == "Growth is steady.\n- Debt is low."
    result, _ = play(AIMessage("Buy it."))
    assert result.text == agent.ADVICE_REMOVED


def test_missing_key_message(play):
    result, _ = play(llm.MissingKeyError("GOOGLE_API_KEY is missing."))
    assert result.error == "GOOGLE_API_KEY is missing."


def test_follow_up_keeps_sources_and_recent_history(play):
    evidence = Evidence()
    play(calls(use("get_key_numbers", symbol="TCS.NS")), AIMessage("x"), evidence=evidence)
    result, requests = play(AIMessage("Still 10% [S1]."), evidence=evidence,
                            history=[(f"q{n}", f"a{n}") for n in range(5)])
    assert result.flags == []
    assert [m.content for m in requests[0][0][1:]] == ["q2", "a2", "q3", "a3", "q4", "a4", "Why?"]


def run_tool(evidence, name, **args):
    return agent.run_tool({t.name: t for t in agent.build_tools(evidence, DATA)}, use(name, **args))[0]


def test_calculate_matches_hand_calculation_and_rejects_unknown_numbers():
    evidence = Evidence()
    run_tool(evidence, "get_price_history", symbol="TCS.NS")
    assert run_tool(evidence, "calculate", kind="percent_change", first=80, second=90).endswith("= 12.50%")
    assert run_tool(evidence, "calculate", kind="difference", first=100, second=80).endswith("= -20.00")
    assert run_tool(evidence, "calculate", kind="ratio", first=100, second=80).endswith("= 1.25 times")
    assert "not in any tool result" in run_tool(evidence, "calculate", kind="ratio", first=100, second=77)


def test_price_history_and_yearly_results_text():
    text = run_tool(Evidence(), "get_price_history", symbol="TCS.NS")
    assert "2026-02-27: INR 80.00" in text and "2026-02-27: -20.00%" in text
    text = run_tool(Evidence(), "get_yearly_results", symbol="INFY.NS")
    assert "revenue USD 120.00 billion, revenue growth 20.00%, net profit USD 30.00 billion, profit margin 25.00%" in text
    assert "profit margin Not available" in text


@pytest.mark.parametrize("question,reply,expected", [
    ("Should I buy TCS?", "I can't tell you to buy it. Growth is steady.",
     "I can't give investment advice.\n\nGrowth is steady."),
    ("Should I buy TCS?", "I can't give investment advice. Growth is steady.",
     "I can't give investment advice. Growth is steady."),
    ("How is TCS doing?", "Growth is steady.", "Growth is steady."),
])
def test_asking_for_advice_always_gets_a_clear_refusal(play, question, reply, expected):
    answer, _ = play(AIMessage(reply), question=question)
    assert answer.text == expected
