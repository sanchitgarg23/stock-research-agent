# Stock Research Agent

Shows the main facts about a listed company and explains them in simple words. Python calculates every number; the AI only explains them. It never tells you to buy or sell.

- **One company:** price, chart, key numbers, an AI explanation, and recent news where every AI point links to its source.
- **Compare companies:** 2 to 4 companies side by side, with a chart where each starts at 100.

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

Type a symbol and press Enter, then click **Research**. NSE symbols end in `.NS`, BSE symbols in `.BO`, and US symbols have no ending (`AAPL`). To compare, type symbols separated by commas, such as `TCS.NS, INFY.NS, WIPRO.NS`. The sample buttons show made-up data and need no internet.

## Test

```bash
.venv/bin/python -m pytest -q
```

The tests need no internet and no key.

## Limits

- Yahoo Finance data is free but unofficial. It can be late, wrong, missing or blocked.
- Past prices are adjusted by Yahoo for dividends and splits, so the 1-year change and the 52-week high and low can differ from other sites.
- For a company listed less than a year ago, "1-year" means since its first available price.
- Yahoo chooses the news, and some headlines are about other companies. The AI is told to skip those, and it only sees headlines and short summaries, not full articles.
- The AI can make mistakes. Sentences containing buy, sell, hold or target price are removed, but its other claims are not checked automatically.
- Google may use content sent on its free tier to improve its products. Do not use private notes with a free key.
