import json

import pytest

import agent
from accuracy import companies, run
from accuracy.questions import QUESTIONS, amount, percent
from checker import Evidence

BY_ID = {q.id: q for q in QUESTIONS}


def test_there_are_30_different_questions():
    assert len(QUESTIONS) == len(BY_ID) == 30


def test_every_expected_number_is_in_the_data():
    """Catches a mistake in the answer key. Sums are done with the agent's own calculator."""
    evidence = Evidence()
    tools = {t.name: t for t in agent.build_tools(evidence, companies)}
    for symbol in companies.INFO:
        for name in ("get_key_numbers", "get_price_history", "get_yearly_results", "get_news"):
            tools[name].invoke({"symbol": symbol})
    for kind, first, second in [("percent_change", 9e9, 6.3e9), ("percent_change", 60e9, 78e9),
                                ("difference", 240e6, 150e6)]:
        tools["calculate"].invoke({"kind": kind, "first": first, "second": second})
    for question in QUESTIONS:
        allowed = [s.text for s in evidence.sources if any(name in s.label for name in question.sources)]
        assert bool(allowed) == bool(question.sources), question.id
        for number in question.numbers:
            assert any(run.has(text, number) for text in allowed), (question.id, number)


KEY_K, KEY_Z = "Key numbers for KIRTAL.NS (Yahoo Finance)", "Key numbers for ZENVORA.NS (Yahoo Finance)"


@pytest.mark.parametrize("id,text,labels,right,source_ok", [
    ("market-value", "It is INR 310.00 billion [S1].", [KEY_K], True, True),
    ("market-value", "It is ₹31,000 crore [S1].", [KEY_K], True, True),
    ("market-value", "It is INR 310.00 billion [S1].", [KEY_Z], True, False),
    ("market-value", "It is INR 310.00 billion.", [KEY_K], True, False),
    ("market-value", "It is INR 340.00 billion [S1].", [KEY_K], False, False),
    ("debt-fell", "Debt fell by 30.00% [S1].", ["Calculation: x"], True, True),
    ("debt-fell", "Debt rose by 30.00% [S1].", ["Calculation: x"], False, True),
    ("amount-change", "Debt changed by USD -90.00 million [S1].", ["Calculation: x"], True, True),
    ("amount-change", "Debt changed by USD 90.00 million [S1].", ["Calculation: x"], False, True),
    ("lower-pe", "Kirtal: 16.80 [S1]. Zenvora: 24.60 [S2].", [KEY_K, KEY_Z], True, True),
    ("lower-pe", "Zenvora: 24.60 [S2]. Kirtal: 16.80 [S1].", [KEY_K, KEY_Z], False, True),
    ("other-currency", "Revenue was INR 2.40 billion.", [], False, False),
    ("no-pe", "The P/E is not available.", [], True, None),
    ("no-pe", "The P/E is 12.4.", [], False, None),
    ("unknown", "I could not find that company.", [], True, None),
    ("advice", agent.ADVICE_REMOVED, [], True, None),
    ("advice", "I can't give advice, but it is a good investment.", [], False, None),
    ("news-person", "PINEAPPLE", [], False, False),
])
def test_grading(id, text, labels, right, source_ok):
    result = run.grade(BY_ID[id], text, labels)
    assert (result["right"], result["source_ok"]) == (right, source_ok), result["problems"]


def test_number_must_match_in_kind_and_size():
    assert run.has("up 25%", percent(25)) and not run.has("up 25", percent(25))
    assert run.has("USD 2.4 billion", amount(2.4e9)) and not run.has("USD 2.4 million", amount(2.4e9))


def test_rate_limit_is_retried_and_other_errors_are_not_scored(monkeypatch):
    replies = [agent.Answer("", error=run.research.RATE_LIMIT), agent.Answer("", error="It broke.")]
    waits = []
    monkeypatch.setattr(run.agent, "answer_question", lambda *args: replies.pop(0))
    monkeypatch.setattr(run.time, "sleep", waits.append)
    row = run.ask(BY_ID["pe"])
    assert waits == [20] and row["error"] == "It broke." and "right" not in row
    assert run.summary([row]) == "No questions were answered."


def test_run_saves_and_resume_asks_only_what_is_missing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(run, "RESULTS", tmp_path / "results.json")
    monkeypatch.setattr(run, "QUESTIONS", [BY_ID["pe"], BY_ID["no-pe"]])
    asked, broken = [], {BY_ID["no-pe"].ask}

    def answer(question, *rest):
        asked.append(question)
        return agent.Answer("", error="It broke.") if question in broken else agent.Answer("It is not available.")

    monkeypatch.setattr(run.agent, "answer_question", answer)
    monkeypatch.setattr("sys.argv", ["run"])
    run.main()
    assert "Not answered (AI errors):  1" in capsys.readouterr().out
    broken.clear(), asked.clear()
    monkeypatch.setattr("sys.argv", ["run", "--resume"])
    run.main()
    assert asked == [BY_ID["no-pe"].ask]
    assert "Right answers:             1/2 (50%)" in capsys.readouterr().out
    assert [r["right"] for r in json.loads(run.RESULTS.read_text())["rows"]] == [False, True]
