# Decisions

- Money is shown with the currency code (INR 2,474.90), so no stock gets the wrong symbol.
- Market value for shares priced in pence or cents (GBp, ZAc, ILA) uses the full currency, because that is how Yahoo reports it.
- yfinance normally hides connection errors, which would look like "not found". That setting is turned off so the right message appears.
- Prices use the default `history(period="1y")`, which is adjusted for dividends and splits.
- The spec's file list says `research.py` should "check numbers", but section 7 gives no rule for it. Only the listed checks (3 items, no advice) are done; numbers in the AI's text are not verified.
- The sample company also asks the AI for an explanation if a key is set.
- Streamlit reads the symbol box only after Enter or a click elsewhere, so the label says to press Enter.
- Text from Yahoo and the AI is shown as plain text, so it cannot add links or images to the page.
