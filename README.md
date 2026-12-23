# Stock Predictor

A Python app that tests whether stock predictions
beat chance. No real trading, no broker.

## Status
Version 1 is planned and waiting for approval. No code yet.

## Goal
Give it one date. It picks the 10 US penny stocks most
likely to double the next trading day. For past dates, it
then shows what really happened, after trading costs.

## Rules
- Log each prediction before the result is known
- Never edit past predictions, only fill in results
- Never use future data in a prediction
- Never invent prices
- Never store API keys in this repository

## Version 1 plan

### Date
- If the market was closed, use the last trading day before.
- Past date: predict using data up to that date, then compare.
- Today or a future date: use the latest finished close and
  predict only.
- Week, month and year mean the same calendar day later, or
  the last trading day before it.

### Data
- Prices and splits: yfinance, about one request a second,
  cached so a stopped run can resume.
- Ticker lists: FINRA's free daily volume files. They show
  which stocks traded on a past date. yfinance has no such list.
- EODHD: a commented-out loader for later. Its key will come
  from the `EODHD_API_KEY` environment variable.
- If Yahoo is blocked, stop and say so. A Colab notebook runs
  the same code.

### Stocks
- Price from $0.001 to $0.10 on the chosen date.
- Undo later splits first, to get the price people really paid.
- Average at least $10,000 traded a day over 20 trading days.
- Must have traded on the chosen date.
- Common shares only, including foreign companies that trade
  in the US. No funds, warrants, units or preferred shares.

### Model
- Gradient boosted trees (scikit-learn), up to 5 years of history.
- Train on stocks that were in the price range at that time.
- Train only on outcomes known by the chosen date. The one-year
  model therefore learns from starting days at least a year earlier.
- Predict a middle price and a low-high range for the next day,
  week, month and year. The range should hold 8 times in 10.
- Predict the odds of touching +100% the next trading day.
  Check those odds against later data that is still before the
  chosen date. Rank by them and pick the top 10.

### Trade rule
- Buy at the chosen date's close.
- Sell at +100% if the next day's high reaches it. Otherwise
  sell at that day's close. Never hold longer.
- Also show buying at the next day's open, with +100% measured
  from that open.
- Subtract 3% per round trip.
- Put the same amount in each stock.
- If a stock does not trade the next day, flag it and count it
  as no price change, minus costs.

### Output
Printed, and saved for a phone:
- `RESULTS.md`: the newest run, with links to earlier ones
- `results/<date>.md`: one page per date, kept
- `results/<date>.csv`: the saved predictions

Each page has:
- Table of 10: ticker, name, exchange, price, odds of doubling,
  and the four predictions
- Tags: sector, industry, market cap, average volume, volume
  spike, volatility, 52-week range, last reverse split. Values
  that are today's, not the chosen date's, are marked.
- One chart of the 10. Past dates show predicted against actual.
- Past dates: profit or loss, how many of the 10 doubled, and
  how many of all eligible stocks doubled
- "Pending" for any period that has not finished
- How many tickers Yahoo had no prices for

### Settings
Price limits, minimum dollar volume, trading cost, years of
history, number of picks and request speed.

### Tests
- Replace all prices after the chosen date with nonsense:
  the predictions must not change.
- Every training outcome ends on or before the chosen date.
- Add a later split: the chosen date's price, picks and
  predictions must not change.
- Trade rule: target hit, target missed, bought at the open,
  costs, a split overnight, and no trading the next day.
- Dates: holidays, weekends, future dates and pending periods.

### Files
- `predict.py`: run it with a date
- `stockpredictor/`: settings, data, splits, features, model,
  trade rule and report
- `tests/`
- `colab.ipynb`

### First runs
1. 2025-12-25: uses the 2025-12-24 close, compared with
   2025-12-26. The one-year result is pending until the
   2026-12-24 close.
2. 2026-12-25: uses the 2026-12-24 close, so run it after that
   close. Run earlier, it uses the latest close and says so.

## Known limits
- Yahoo drops many dead and renamed tickers. In a small check it
  had no prices for 4 of 25 from December 2025 and 6 of 20 from
  December 2020. This can make results look better than reality.
- Yahoo's penny stock prices can be wrong or out of date. Odd
  ones are flagged, not hidden.
- Real orders may not fill at these prices.
- One day of 10 picks cannot show that the model works.

## Pass mark
To be set before the long test starts.

## Roadmap
- [ ] Version 1, as planned above
- [ ] Compare with random picks and an index fund
- [ ] Dead and renamed stocks, using EODHD
- [ ] Long test on many past dates
- [ ] Paper trading log, starting January 2027
