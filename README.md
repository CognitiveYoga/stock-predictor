# Stock Predictor

A Python app that tests whether stock predictions
beat chance. No real trading, no broker.

## Status
Version 1 is built. See [RESULTS.md](RESULTS.md) for the
newest run and links to the others.

## Run it
```
pip install -r requirements.txt
python predict.py 2025-12-25
python -m pytest
```
Running a date again keeps its predictions and fills in any
results that have come in. No computer? Open `colab.ipynb` in
Google Colab.

## Website
`docs/index.html` shows every saved run in a browser. Each run of
`predict.py` rebuilds it. It is one file and also opens on its own.
It is not hosted yet.

## Goal
Give it one date. It ranks US penny stocks by their odds of
doubling the next trading day. For past dates, it then shows
what really happened, after trading costs.

Version 1 is a first look using 10 fixed stocks. Searching the
whole market for the best 10 comes later.

## Rules
- Log each prediction before the result is known
- Never edit past predictions, only fill in results
- Never use future data in a prediction
- Never invent prices
- Never store API keys in this repository

## How version 1 works

### Date
- If the market was closed, use the last trading day before.
- Past date: predict using data up to that date, then compare.
- Today or a future date: use the latest finished close and
  predict only.
- Week, month and year mean the same calendar day later, or
  the last trading day before it.

### Data
- Each data source is its own small module with the same
  interface, so sources can be added or swapped in settings.
- Version 1 uses yfinance for prices, splits and company facts.
  It goes slowly and caches downloads.
- Paid sources read their key from their own environment
  variable. EODHD is included as a commented-out example, using
  `EODHD_API_KEY`.
- If Yahoo is blocked, stop and say so. A Colab notebook runs
  the same code.

### Stocks
Ten US-based companies, all trading over the counter. Each was
under a dime and traded over $10,000 a day on average in
December 2025.

| Ticker | Company | Close 2025-12-24 |
|---|---|---|
| HYSR | SunHydrogen | $0.0290 |
| AABB | Asia Broadband | $0.0184 |
| CYBL | Cyberlux | $0.0018 |
| RITE | MineralRite | $0.0091 |
| MVCO | Metavesco | $0.00135 |
| CRCW | The Crypto Company | $0.0030 |
| NXGB | NxGen Brands | $0.0015 |
| BCDS | BLAQclouds | $0.0027 |
| STEK | Stemtech | $0.0011 |
| AIBT | Aibotics | $0.0017 |

They were chosen by trading activity up to 2025-12-23, not by
what happened afterwards. The list is a setting.

On each chosen date, a stock is used only if it:
- was priced from $0.001 to $0.10, after undoing later splits
- averaged at least $10,000 traded a day over 20 trading days
- traded that day

A run can therefore show fewer than 10. All 10 pass on
2025-12-22 and 2025-12-24. Only AABB, NXGB, BCDS and AIBT
pass on 2026-12-22, going by Yahoo's data on 2026-12-23.

### Model
- Gradient boosted trees (scikit-learn), up to 5 years of history.
- Train on the 10 stocks' own past days in the price range.
- Train only on outcomes known by the chosen date. The one-year
  model therefore learns from starting days at least a year earlier.
- Predict a middle price and a low-high range for the next day,
  week, month and year. The range should hold 8 times in 10.
- Predict the odds of touching +100% the next trading day.
  Check those odds against later data that is still before the
  chosen date. Rank the stocks by them.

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
- `results/<date>.csv` and `.json`: the saved predictions

Each page has:
- Table of 10: ticker, name, exchange, price, odds of doubling,
  and the four predictions
- Tags: sector, industry, market cap, average volume, volume
  spike, volatility, 52-week range, last reverse split. Values
  that are today's, not the chosen date's, are marked.
- One chart of the 10. Past dates show predicted against actual.
- Past dates: profit or loss, how many of the 10 doubled, and
  how many of all eligible stocks doubled. In version 1
  these are the same stocks.
- "Pending" for any period that has not finished
- Any stock left out, and why

### Settings
Stock list, data source, price limits, minimum dollar volume,
trading cost, years of history, number of picks and request speed.

### Tests
- Replace all prices after the chosen date with nonsense:
  the predictions must not change.
- Every training outcome ends on or before the chosen date.
- Add a later split: the chosen date's price, picks and
  predictions must not change.
- Trade rule: target hit, target missed, bought at the open,
  costs, a split overnight, and no trading the next day.
- Dates: holidays, weekends, future dates, pending periods and
  missing prices.

### Files
- `predict.py`: run it with a date
- `stockpredictor/settings.py`: every number you can change
- `stockpredictor/sources/`: one file per data source
- `stockpredictor/`: dates, splits, features, model,
  trade rule and report
- `docs/index.html`: the website, built by the app
- `tests/`
- `colab.ipynb`

### First runs
Each run predicts the next day, week, month and year.

| Date asked for | Close used | Next day | One year |
|---|---|---|---|
| 2025-12-22 | 2025-12-22 | 2025-12-23 | 2026-12-22 |
| 2025-12-25 | 2025-12-24 | 2025-12-26 | 2026-12-24 |
| 2026-12-22 | 2026-12-22 | 2026-12-23 | pending |
| 2026-12-25 | 2026-12-24 | pending | pending |

- 2025-12-22 is the main check, because all four periods have
  finished.
- Run 2026-12-25 after the 2026-12-24 close. Run earlier, it
  uses the latest close and says so.
- If Yahoo has no price for a result date, show "no data". Never
  borrow a price from another day.

## Known limits
- Ten stocks are too few to train a reliable model. They hold
  about 8,000 past days in the price range and 98 next-day
  doublings, 40 of them from CRCW alone. Treat the odds as a
  demo.
- All 10 still have Yahoo prices today. Leaving out dead stocks
  can make results look better than reality.
- Yahoo's penny stock prices can be wrong or out of date. Odd
  ones are flagged, not hidden.
- Yahoo has gaps. On 2026-12-23 it had no 2026-12-22 price for
  HYSR or CRCW.
- Real orders may not fill at these prices.
- One day of 10 stocks cannot show that the model works.

## Pass mark
To be set before the long test starts.

## Roadmap
- [x] Version 1, as described above
- [ ] Search the whole market for the best 10
- [ ] More data sources, including paid ones
- [ ] Compare with random picks and an index fund
- [ ] Dead and renamed stocks, using EODHD
- [ ] Long test on many past dates
- [ ] Paper trading log, starting January 2027
