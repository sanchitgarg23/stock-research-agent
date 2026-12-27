"""Check every number the AI writes against the data that Python fetched."""
import re
from dataclasses import dataclass, field

SCALES = {
    "lakh crore": 1e12, "trillion": 1e12, "tn": 1e12, "billion": 1e9, "bn": 1e9,
    "crore": 1e7, "cr": 1e7, "million": 1e6, "mn": 1e6, "lakh": 1e5, "thousand": 1e3,
}
# Whole month names only: "margin 18%" must not be read as "Mar 18".
MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
NUMBER = re.compile(
    r"(?<![\w.,])(?P<sign>[-−]?)(?P<digits>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?P<percent>%|per\s?cent\b)|\s*(?P<scale>" + "|".join(SCALES) + r")\b)?",
    re.IGNORECASE,
)
# Dates, lengths of time and list numbers are not facts about a company.
NOT_FACTS = re.compile(
    r"^\s*\d+[.)](?:\s|$)"                                # 1. a list item
    r"|\b\d{4}-\d{2}-\d{2}\b"                             # 2026-12-01
    rf"|\b\d{{1,2}}\s+{MONTH}\b(?:\s+\d{{4}})?"           # 1 December 2026
    rf"|\b{MONTH}\s+\d{{1,2}}\b(?!,\d{{3}}|\.\d|\s*%)(?:,?\s+\d{{4}})?"  # December 1, 2026
    r"|\b\d+[\s-]*(?:day|week|month|quarter|year)s?\b"    # 52-week
    r"|(?<![\d.,₹$€£])(?<!INR )(?<!USD )(?:19|20)\d{2}(?:[-–/]\d{2})?\b"  # 2026, 2025-26
    r"(?![.,]\d|\s*%|\s*(?:" + "|".join(SCALES) + r")\b)",
    re.IGNORECASE | re.MULTILINE,
)
CITATION = re.compile(r"\[S(\d+)\]")
# Split after a sentence, but keep a citation that follows the full stop.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?!\[S\d)")


@dataclass(frozen=True)
class Number:
    text: str
    value: float
    places: int
    scale: float
    percent: bool


@dataclass(frozen=True)
class Source:
    label: str
    text: str
    url: str | None = None


@dataclass
class Evidence:
    """Everything the tools returned in one chat. S1 is the first source."""
    sources: list[Source] = field(default_factory=list)

    def add(self, source: Source) -> str:
        if source not in self.sources:
            self.sources.append(source)
        return f"S{self.sources.index(source) + 1}"

    def numbers(self, ids: set[int] | None = None) -> list[Number]:
        return [
            number
            for index, source in enumerate(self.sources, start=1)
            if ids is None or index in ids
            for number in find_numbers(source.text)
        ]


@dataclass(frozen=True)
class Flag:
    number: str
    problem: str


NOT_FOUND = "not found in the data"
WRONG_SOURCE = "found in the data, but not in the source given"


def find_numbers(text: str) -> list[Number]:
    text = NOT_FACTS.sub(" ", CITATION.sub(" ", text))
    found = []
    for match in NUMBER.finditer(text):
        digits = match["digits"].rstrip(",").replace(",", "")
        found.append(Number(
            text=match[0].strip().rstrip(","),
            value=float(digits) * (-1 if match["sign"] else 1),
            places=len(digits.partition(".")[2]),
            scale=SCALES[" ".join(match["scale"].lower().split())] if match["scale"] else 1,
            percent=bool(match["percent"]),
        ))
    return found


def matches(claim: Number, fact: Number) -> bool:
    """True if the claim is the fact, allowing for rounding and different units."""
    if claim.percent != fact.percent or (claim.value < 0 < fact.value):
        return False
    # "Fell 22%" is a fair way to write -22%, so compare the sizes.
    actual = abs(fact.value * fact.scale / claim.scale)
    return abs(actual - abs(claim.value)) <= 0.5 * 10**-claim.places + 1e-9 * max(actual, 1)


def check_numbers(answer: str, evidence: Evidence, question: str = "") -> tuple[int, list[Flag]]:
    """Return how many numbers were checked, and the ones with a problem."""
    everything = evidence.numbers()
    asked = {(n.value, n.percent, n.scale) for n in find_numbers(question)}
    checked, flags = 0, []
    for line in answer.splitlines():
        line_sources = {int(n) for n in CITATION.findall(line)}
        for sentence in SENTENCE_END.split(line):
            cited = {int(n) for n in CITATION.findall(sentence)} or line_sources
            for claim in find_numbers(sentence):
                if (claim.value, claim.percent, claim.scale) in asked:
                    continue  # the user wrote this number, not the AI
                checked += 1
                if not any(matches(claim, fact) for fact in everything):
                    flags.append(Flag(claim.text, NOT_FOUND))
                elif cited and not any(matches(claim, fact) for fact in evidence.numbers(cited)):
                    flags.append(Flag(claim.text, WRONG_SOURCE))
    return checked, list(dict.fromkeys(flags))
