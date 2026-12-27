# Decisions

- Money is shown with the currency code (INR 2,474.90), so no stock gets the wrong symbol.
- Market value for shares priced in pence or cents (GBp, ZAc, ILA) uses the full currency, because that is how Yahoo reports it.
- yfinance normally hides connection errors, which would look like "not found". That setting is turned off so the right message appears.
- Prices use the default `history(period="1y")`, which is adjusted for dividends and splits.
- The spec's file list says `research.py` should "check numbers", but section 7 gives no rule for it. Only the listed checks (3 items, no advice) are done; numbers in the AI's text are not verified.
- The sample company also asks the AI for an explanation if a key is set.
- Text from Yahoo and the AI is shown as plain text, so it cannot add links or images to the page.

## Added after the first version: comparison and news

- The AI gives headline numbers, and Python turns them into links. The AI never writes a link, so it cannot invent one. A point without a real headline number is dropped.
- Headlines containing buy, sell, hold or target price are left out, to match the no-advice rule. This also hides a few harmless ones, such as news about the shop Best Buy.
- If news or the AI fails, the numbers still show.
- Researching a company now makes two AI requests (numbers and news) instead of one. A comparison makes one.
- The comparison chart starts every company at 100, because prices in different currencies cannot share one scale. Days when only some exchanges were open use the last known price.
- If one symbol in a comparison fails, the rest are still compared, as long as 2 remain.

## Added later: the agent and number checker

- The agent is a short loop in `agent.py`, not a ready-made framework agent, so its limits are easy to see and test: 8 AI requests and 15 tool calls per question.
- The AI may not do its own arithmetic. Its calculator accepts only numbers that a tool has already returned.
- A number passes if it matches the data after rounding or changing units (8.95 trillion and 8.95 lakh crore). It must also be in the source cited beside it, which catches a right number given to the wrong company.
- Dates, years and lengths of time are not checked. Numbers from the user's own question are not blamed on the AI.
- Results can be in a different currency from the share price (Infosys reports in US dollars), so yearly results show their own currency.
- Yahoo's "revenue growth" is for the latest quarter, so the label now says so.
- The chat remembers the last 3 questions, and all sources until it is cleared.
- Matching stocks appear while the user types a name, after a short pause. The user picks the listing, because one company can trade on several exchanges in different currencies.

## Added later: accuracy tests

- The companies are made up and their data never changes, so each question keeps one right answer and the AI cannot know it from training.
- Scoring uses fixed rules, not a second AI, so the same answer always gets the same score. A rule can be too strict: the first run marked "changed by USD -90 million" wrong for not saying "fell", and that rule was corrected.
- The first run found two agent faults. It wrote "thirty percent" in words, which the number checker cannot see, and it answered "Should I buy?" without saying it can't give advice. Both are fixed.
- Writing the tests also found a checker fault: "margin 18" was read as the date "Mar 18", so some margins were never checked.
- Questions that fail because of the free limit are not counted as wrong. They are reported and can be asked again.
- The tests use fixed data, so they do not measure whether Yahoo's data is right or whether its search finds a company.
