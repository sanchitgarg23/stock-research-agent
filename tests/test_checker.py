import pytest

from checker import NOT_FOUND, WRONG_SOURCE, Evidence, Flag, Source, check_numbers, find_numbers

TCS = "Price: INR 2,474.90\n1-year change: -22.21%\nMarket value: INR 8.95 trillion\nP/E: 17.35"
APPLE = "Price: USD 345.67\n1-year change: 26.87%"


@pytest.fixture
def evidence():
    return Evidence([Source("TCS", TCS), Source("Apple", APPLE)])


@pytest.mark.parametrize("answer", [
    "TCS fell 22.21% [S1].",
    "TCS fell about 22% [S1].",
    "The change was -22.2 percent. [S1]",
    "The P/E is 17.35 [S1] and the price is ₹2,474.90 [S1].",
    "It is worth 8.95 trillion [S1], or 8.95 lakh crore [S1].",
    "It is worth 8,950 billion [S1].",
    "Apple rose 26.87% while TCS fell 22.21% [S1] [S2].",
    "TCS fell 22.21%, as the numbers show.",
])
def test_correct_numbers_pass(evidence, answer):
    checked, flags = check_numbers(answer, evidence)
    assert checked > 0
    assert flags == []


@pytest.mark.parametrize("answer,number", [
    ("TCS fell 25% [S1].", "25%"),
    ("The P/E is 17.53 [S1].", "17.53"),
    ("The P/E is 17.35% [S1].", "17.35%"),
    ("It is worth 8.95 billion [S1].", "8.95 billion"),
    ("Apple changed by -26.87% [S2].", "-26.87%"),
    ("The price is INR 2050 [S1].", "2050"),
])
def test_wrong_numbers_are_flagged(evidence, answer, number):
    assert check_numbers(answer, evidence)[1] == [Flag(number, NOT_FOUND)]


def test_right_number_for_the_wrong_company_is_flagged(evidence):
    assert check_numbers("Apple fell 22.21% [S2].", evidence)[1] == [Flag("22.21%", WRONG_SOURCE)]


def test_dates_and_lengths_of_time_are_not_checked(evidence):
    text = ("1. In 2026 the 52-week low came on 1 December 2026, or 2026-12-01.\n"
            "It has 5 years of growth since FY2025-26, after December 5, 2025, and Q3.")
    assert check_numbers(text, evidence) == (0, [])


def test_numbers_from_the_question_are_not_blamed_on_the_ai(evidence):
    assert check_numbers("It did not fall 50%.", evidence, "Did it fall 50%?") == (0, [])


def test_find_numbers_reads_units():
    found = find_numbers("Rs 1,00,000 and 2.5 lakh crore")
    assert [(n.value, n.scale) for n in found] == [(100000, 1), (2.5, 1e12)]


def test_same_source_is_added_once():
    evidence = Evidence()
    assert [evidence.add(Source("a", "1")), evidence.add(Source("b", "2")), evidence.add(Source("a", "1"))] == ["S1", "S2", "S1"]


def test_words_that_start_like_a_month_do_not_hide_numbers():
    text = "Profit margin 18.00%. Decline 12%. In May 15% was lost. On Mar 18 and December 1, 2026 it moved."
    assert [n.text for n in find_numbers(text)] == ["18.00%", "12%", "15%"]
