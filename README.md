# Stock Research Agent

Shows the main facts about a listed company and explains them in simple words. Python calculates every number; the AI only explains them. It never tells you to buy or sell.

- **One company:** price, chart, key numbers, an AI explanation, and recent news where every AI point links to its source.
- **Compare companies:** 2 to 4 companies side by side, with a chart where each starts at 100.
- **Ask the agent:** ask a question in plain words. The AI chooses which tools to use (company search, key numbers, price history, yearly results, news and a calculator), then answers with sources.

## How the number checker works

After the agent answers, Python compares every number with the data the tools fetched, and with the source the AI cited. If one does not match, the AI gets one chance to fix it. Anything still wrong is shown in a warning.

## How accurate is the agent?

It is tested on 30 questions about four made-up companies, so the AI cannot answer from memory. Each question has one right answer, and plain Python does the scoring, not another AI.

| Run (27 December 2026, `gemini-3.5-flash-lite`) | Right answers | Right source given |
|---|---|---|
| First run | 27 of 30 | 25 of 26 |
| After fixing what the first run found | 30 of 30 | 26 of 26 |

The second score is on the same questions that led to the fixes, so expect some mistakes on new ones. The questions cover single facts, yearly results, changes, dates, comparisons, news and trick questions, such as a wrong assumption or a headline that tries to give the AI orders. Every answer is in `accuracy/results.json`.

**For learning only. Not financial advice. Data may be delayed or wrong.**

## Setup (Mac or Linux)

You need Python 3.12.

```bash
cd stock-research-agent
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows, use `py -3.12 -m venv .venv`, `.venv\Scripts\python` and `copy` instead.

Open `.env` and paste a free key from https://aistudio.google.com/apikey after `GOOGLE_API_KEY=`. Without a key the numbers and chart still work, but there is no AI explanation. Restart the app after changing `.env`.

## Run

```bash
.venv/bin/python -m streamlit run app.py
```

Start typing a company name, such as `infosys`, and choose the right listing from the options that appear. You can also type a symbol and click **Research**. NSE symbols end in `.NS`, BSE symbols in `.BO`, and US symbols have no ending (`AAPL`). To compare, choose or type several, separated by commas, such as `TCS.NS, INFY.NS, WIPRO.NS`. The sample buttons show made-up data and need no internet.

## Test

```bash
.venv/bin/python -m pytest -q
```

The tests need no internet and no key.

To score the real AI again (needs a key, makes about 90 AI requests, and takes about 6 minutes on the free limit):

```bash
.venv/bin/python -m accuracy.run
```

Add `--resume` to ask only the questions that failed because of the free limit.

## Limits

- Yahoo Finance data is free but unofficial. It can be late, wrong, missing or blocked.
- Past prices are adjusted by Yahoo for dividends and splits, so the 1-year change and the 52-week high and low can differ from other sites.
- For a company listed less than a year ago, "1-year" means since its first available price.
- Yahoo chooses the news, and some headlines are about other companies. The AI is told to skip those, and it only sees headlines and short summaries, not full articles.
- The number checker covers only the agent's answers. It does not check words, dates, or whether "rose" should be "fell", so the AI can still be wrong.
- The agent uses up to 8 AI requests per question, so the free limit can run out quickly.
- Sentences containing buy, sell, hold or target price are removed from every AI answer.
- Google may use content sent on its free tier to improve its products. Do not use private notes with a free key.
