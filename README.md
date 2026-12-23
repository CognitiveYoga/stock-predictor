# Stock Predictor

A Python app that tests whether stock predictions
beat chance. No real trading, no broker.

## Status
Version 1 is built and on the web:
https://cognitiveyoga.github.io/stock-predictor/

[RESULTS.md](RESULTS.md) has the newest run of the list of 10,
with links to the others.

## Run it
```
pip install -r requirements.txt
python predict.py 2025-12-25
python refresh.py          # new live prediction, and any results
python refresh.py F AAPL   # add stocks to the website
python -m pytest
```
Running a date again keeps its predictions and fills in any
results that have come in. No computer? Open `colab.ipynb` in
Google Colab.

## Website
GitHub hosts `docs/index.html` for free. Anyone with the address
can see it.

- **Slots:** shows 1 to 10 stocks at a time. Type a symbol to add
  one, or to replace one when all 10 slots are full. Tap the logo
  to bring back the original 10.
- **List:** one row a stock, with every past and live prediction,
  what happened and how far off it was. Also how many times the
  stock has doubled in a day over the past 5 years.
- **Chart:** tap a stock for its price, the predicted range and
  what happened.
- **My trades:** write down a buy or sell and see its value at the
  latest close. Trades and slots are kept only in that browser.
- **Log in:** a placeholder. It does nothing yet, and no broker is
  connected.

### Adding a stock
GitHub's free hosting shows pages but cannot run Python. So for a
stock that has not been run before, the site opens a filled-in
GitHub request. Press Create, and GitHub runs the predictions,
updates the site and answers the request. Only the repository's
owner can do this.

### Staying current
`.github/workflows/refresh.yml` runs each weekday after the market
closes. It logs a new live prediction for every stock and fills in
results. Prices are Yahoo's daily closes, not real-time. To stop
it: Actions tab, "Refresh the website", "...", "Disable workflow".

## Symbol finder
Chooses which symbols are worth predicting. It is separate from
the predictor and the website for now. [SYMBOLS.md](SYMBOLS.md)
has the newest list.
```
python find.py --collect                     # download and rate, about 25 minutes
python find.py                               # the best 10
python find.py --theme AI --max-price 0.01   # by market or price
python find.py --us-only --sector Healthcare
python find.py --open                        # the window
```
**The window** is `symbols/finder.html`, one file that opens in any
browser. It has the same filters, and every number for each symbol.

1. **Collect** the symbols in `symbols/list.csv`: 400 OTC symbols.
   They are the 319 that Yahoo listed under a dime with at least
   100,000 shares traded a day, the original 10 (one is in both),
   and the 72 with the most dollars traded among quieter ones
   priced from half a cent.
2. **Keep up to 100 solid ones:** $0.0005 to $0.10, at least $1,000
   traded a day, accounts under 15 months old, and no core value
   missing. Bankrupt companies are left out, and so are those whose
   numbers do not add up. Those that also report sales come first.
3. **Expert score:** points for 9 ratios that analysts use, such as
   cash against bills due, Altman's Z-score and new shares issued.
4. **AI rating:** trained on the solid stocks' past prices to give the
   odds of touching double within a month. It does not read the accounts,
   because past accounts as they were known at the time are not available.
5. **Narrow to 10** by the average of the two.

Everything is in `symbols/symbols.db`, a SQLite database. Each symbol
keeps its ID for good, and each collection adds a dated row.
`symbols/symbols.csv` has the newest rows. The limits are in
`stockpredictor/settings.py`.

The AI market tag is only a word search in names and news titles.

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
- averaged at least $10,000 traded a day over 20 trading days
- traded that day

There is no price limit. Until 2026-12-23 a stock also had to be
priced from $0.001 to $0.10, so runs saved before then left some
out. `settings.py` can bring a limit back.

A run can therefore show fewer than 10. All 10 pass on
2025-12-22 and 2025-12-24. Only AABB, NXGB, BCDS and AIBT
pass on 2026-12-22, going by Yahoo's data on 2026-12-23.

### Model
- Gradient boosted trees (scikit-learn), up to 5 years of history.
- Train on the 10 stocks' own past days, at any price.
- Train only on outcomes known by the chosen date. The one-year
  model therefore learns from starting days at least a year earlier.
- Predict a middle price and a low-high range for the next day,
  week, month and year. The range should hold 8 times in 10.
- Predict the odds of touching +100% the next trading day.
  Check those odds against later data that is still before the
  chosen date. Rank the stocks by them.

### Stocks you type in
- Any US stock works. The trading limit above applies only to the
  list of 10.
- Each gets the same past tests as the list, plus a live prediction
  after each close. They are saved in `results/added/`.
- The next day, week and odds are learned from the list and the
  stock together. The month and year use the stock's own past, if
  it has enough. On 6 stocks, that split did better than either
  way alone, which is a hint and not proof.
- The odds are then pulled toward how often that stock really
  doubled, because the list is all penny stocks.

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
- `refresh.py`: adds stocks and keeps the website current
- `find.py`: the symbol finder
- `symbols/`: its list and database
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
- [x] Website with 10 slots, any US stock, charts and a trade list
- [x] First symbol finder: 400 collected, up to 100 kept, 10 chosen
- [ ] Symbol finder on the website, after a mock-up
- [ ] Login, and trades synced from E*TRADE or other brokers
- [ ] Real-time prices
- [ ] Search the whole market for the best 10
- [ ] More data sources, including paid ones
- [ ] Compare with random picks and an index fund
- [ ] Dead and renamed stocks, using EODHD
- [ ] Long test on many past dates
- [ ] Paper trading log, starting January 2027
