"""Ask the agent every question and score its answers.

python -m accuracy.run             ask all questions (about 90 AI requests)
python -m accuracy.run --resume    ask only those without an answer yet
python -m accuracy.run --regrade   score the saved answers again, without the AI
python -m accuracy.run pe advice   ask only these questions and do not save
"""
import argparse
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import agent
import llm
import research
from accuracy import companies
from accuracy.questions import QUESTIONS, Question
from checker import CITATION, SENTENCE_END, Evidence, find_numbers

RESULTS = Path(__file__).with_name("results.json")
AT_ONCE = 3
WAITS = (20, 40, 60)  # seconds to wait after each "too many requests"
COMPANY = re.compile(r"Zenvora|Kirtal|Brightquay|Northfell", re.IGNORECASE)


def has(text: str, expected: tuple[float, bool]) -> bool:
    """Is this number in the text? Allows 1% for rounding, and ignores the sign."""
    value, is_percent = expected
    return any(
        n.percent == is_percent and abs(abs(n.value * n.scale) - value) <= 0.01 * value
        for n in find_numbers(text)
    )


def cited_parts(text: str) -> list[tuple[str, set[int]]]:
    """Each sentence, with the sources it cites (or those of its line)."""
    return [
        (sentence, {int(n) for n in CITATION.findall(sentence) or CITATION.findall(line)})
        for line in text.splitlines()
        for sentence in SENTENCE_END.split(line)
    ]


def grade(question: Question, text: str, labels: list[str]) -> dict:
    """List what is wrong with an answer. This does not use AI, so it always gives the same score."""
    problems = [f"missing {value:,g}{'%' if is_percent else ''}"
                for value, is_percent in question.numbers if not has(text, (value, is_percent))]
    problems += [f"does not say /{p}/" for p in question.says if not re.search(p, text, re.IGNORECASE)]
    problems += [f"should not say /{p}/" for p in question.never if re.search(p, text, re.IGNORECASE)]
    if question.starts_with:
        first = COMPANY.search(text)
        if not first or first[0].lower() != question.starts_with.lower():
            problems.append(f"should name {question.starts_with} first")

    source_ok = None  # not every question needs a source
    if question.sources:
        def good(numbers: set[int]) -> bool:
            return any(wanted in labels[n - 1] for n in numbers for wanted in question.sources)

        parts = cited_parts(text)
        if question.numbers:
            source_ok = all(any(has(part, number) and good(ids) for part, ids in parts) for number in question.numbers)
        else:
            source_ok = any(good(ids) for _, ids in parts)
    return {"right": not problems, "source_ok": source_ok, "problems": problems}


def ask(question: Question) -> dict:
    for wait in (*WAITS, None):
        evidence = Evidence()
        answer = agent.answer_question(question.ask, [], evidence, companies)
        if answer.error != research.RATE_LIMIT or wait is None:
            break
        time.sleep(wait)
    labels = [source.label for source in evidence.sources]
    row = {
        "id": question.id, "group": question.group, "question": question.ask, "answer": answer.text,
        "error": answer.error, "sources": labels, "steps": answer.steps,
        "flagged": [f"{flag.number}: {flag.problem}" for flag in answer.flags],
    }
    return row if answer.error else row | grade(question, answer.text, labels)


def summary(rows: list[dict]) -> str:
    answered = [row for row in rows if not row["error"]]
    if not answered:
        return "No questions were answered."
    lines = [f"{'Group':<18}Right"]
    for group in dict.fromkeys(row["group"] for row in answered):
        marks = [row["right"] for row in answered if row["group"] == group]
        lines.append(f"{group:<18}{sum(marks)}/{len(marks)}")
    right = sum(row["right"] for row in answered)
    sourced = [row["source_ok"] for row in answered if row["source_ok"] is not None]
    missed = sum(not row["right"] and not row["flagged"] for row in answered)
    lines += [
        "",
        f"Right answers:             {right}/{len(answered)} ({right / len(answered):.0%})",
        f"Right source given:        {sum(sourced)}/{len(sourced)}",
        f"Wrong without a warning:   {missed}",
    ]
    if len(answered) < len(rows):
        lines.append(f"Not answered (AI errors):  {len(rows) - len(answered)}. Run again with --resume.")
    return "\n".join(lines)


def save(rows: dict[str, dict], model: str, day: str) -> list[dict]:
    ordered = [rows[q.id] for q in QUESTIONS if q.id in rows]
    RESULTS.write_text(json.dumps({"date": day, "model": model, "rows": ordered}, indent=2, ensure_ascii=False) + "\n")
    return ordered


def main() -> None:
    options = argparse.ArgumentParser(description="Score the agent on questions with known answers.")
    options.add_argument("ids", nargs="*", help="only these questions; the result is not saved")
    options.add_argument("--resume", action="store_true")
    options.add_argument("--regrade", action="store_true")
    args = options.parse_args()
    unknown = set(args.ids) - {q.id for q in QUESTIONS}
    if unknown:
        options.error(f"unknown questions: {', '.join(sorted(unknown))}")

    model, day = os.getenv("LLM_MODEL") or llm.DEFAULT_MODEL, date.today().isoformat()
    rows: dict[str, dict] = {}
    if args.resume or args.regrade:
        if not RESULTS.exists():
            options.error("there are no saved results yet")
        saved = json.loads(RESULTS.read_text())
        rows = {row["id"]: row for row in saved["rows"]}
        if args.resume and saved["model"] != model:
            options.error(f"the saved results are for {saved['model']}, so run all questions again")
        model, day = saved["model"], saved["date"] if args.regrade else day

    if args.regrade:
        for question in QUESTIONS:
            row = rows.get(question.id)
            if row and not row["error"]:
                row |= grade(question, row["answer"], row["sources"])
    else:
        todo = [q for q in QUESTIONS
                if (not args.ids or q.id in args.ids) and (q.id not in rows or rows[q.id]["error"])]
        started = time.monotonic()
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for job in as_completed([pool.submit(ask, q) for q in todo]):
                row = job.result()
                rows[row["id"]] = row
                mark = "ERROR" if row["error"] else "right" if row["right"] else "WRONG"
                print(f"{mark}  {row['id']}  {row['error'] or '; '.join(row['problems'])}", flush=True)
                if not args.ids:
                    save(rows, model, day)
        print(f"Took {time.monotonic() - started:.0f} seconds.\n")
    ordered = list(rows.values()) if args.ids else save(rows, model, day)
    print(summary(ordered))


if __name__ == "__main__":
    main()
