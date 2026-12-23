"""Finds symbols worth predicting.

python find.py --collect                       download, rate and save (about 25 minutes)
python find.py                                 the best 10 from the saved database
python find.py --open                          the window, with every symbol
python find.py --theme AI --max-price 0.01     narrow it by market or price
"""
import argparse
import json
import sys
import webbrowser
from pathlib import Path

import pandas as pd

from stockpredictor import dates, finder, symbols, window
from stockpredictor.cache import CachedSource
from stockpredictor.report import amount, grid, price, text
from stockpredictor.run import UNFINISHED
from stockpredictor.settings import Settings
from stockpredictor.sources import SourceBlocked, get_source
from stockpredictor.splits import known_on


def percent(value):
    return "unknown" if pd.isna(value) else f"{value:+.0%}"


def ratio(value):
    return "unknown" if pd.isna(value) else f"{value:.1f}"


def runway(months):
    return ("brings in cash" if months >= 120 else "under a month" if months < 1
            else f"{months:.0f} months")


def collect(source, settings, now):
    """One row of measures for each symbol on the list, their price views and their news."""
    date = dates.last_finished(now)
    today = now.tz_convert(dates.NEW_YORK).tz_localize(None).normalize()
    start = today - pd.DateOffset(years=settings.years_of_history)
    days = dates.sessions()
    oldest = days[days <= date][-1 - settings.find_days_late]
    tickers = pd.read_csv(settings.find_list, keep_default_na=False)["ticker"]
    rates = {"USD": 1.0}

    def rate(currency):
        if currency not in rates:
            seen = source.prices(f"{currency}USD=X", start, today)["Close"].loc[:date].dropna()
            rates[currency] = float(seen.iloc[-1]) if len(seen) else None
        return rates[currency]

    rows, views, news = [], {}, {}
    for n, ticker in enumerate(tickers, 1):
        history = source.prices(ticker, start, today).loc[start:today].copy()
        history.loc[history.index > date, UNFINISHED] = float("nan")
        # Yahoo skips some days. Use the newest real close, if it is recent enough.
        closes = history["Close"].dropna()
        day = closes.index[-1] if len(closes) else None
        about = source.about(ticker)
        row = {"ticker": ticker, **{f: about.get(f) for f in finder.FACTS},
               "themes": finder.themes(about),
               # OTC symbols of foreign companies have five letters and end in F or Y.
               "foreign_share": len(ticker) == 5 and ticker[-1] in "FY"}
        news[ticker] = about.get("news") or []
        row["latest_news"] = " ".join(news[ticker][0][:2]) if news[ticker] else None
        view = known_on(history, day) if day is not None and day >= oldest else ()
        if len(view) > finder.YEAR and view["Close"].iloc[-1] > 0:  # measures need a full year
            views[ticker] = view
            row["price_date"] = f"{day:%Y-%m-%d}"
            row.update(finder.trading(view, settings))
            row["level"] = finder.level(row["price"])
            row.update(finder.ratios(source.financials(ticker), view, day, rate))
        rows.append(row)
        if n % 50 == 0:
            print(f"{n} of {len(tickers)} collected", flush=True)
    if not views:
        raise SourceBlocked(f"{source.name} returned no prices for any symbol.")
    return pd.DataFrame(rows), views, news, date


def rows_for(table):
    return [[n, r["id"], r["ticker"], text(r["name"]), text(r["sector"]), price(r["price"]),
             f"{r['score']:.0f}", f"{r['ai_rating']:.0f}", f"{r['ai_odds']:.0%}",
             f"{r['expert']:.0f}", amount(r["dollars_a_day"], "$"), ratio(r["current_ratio"]),
             runway(r["runway_months"]), percent(r["share_growth"]), percent(r["move_year"])]
            for n, r in enumerate(table.to_dict("records"), 1)]


HEAD = ["#", "ID", "Ticker", "Name", "Sector", "Price", "Score", "AI rating", "AI odds", "Expert",
        "Traded a day", "Current ratio", "Cash lasts", "New shares, 1 year", "Price, 1 year"]


def page(table, check, settings, date):
    """SYMBOLS.md, for reading on a phone."""
    solid = table[table["solid"].astype(bool)]
    left = table["left_out"].dropna().str.replace(r"missing .*", "missing values", regex=True)
    w = settings.find_ai_weight
    return "\n".join([
        "# Symbol finder", "",
        f"{len(table)} symbols collected, {len(solid)} solid ones kept, narrowed to 10. "
        f"Prices are closes from Yahoo Finance, up to {date:%Y-%m-%d}. Not advice.", "",
        "## The 10", "", *grid(HEAD, rows_for(finder.pick(solid))), "",
        f"- **Score:** {w:.0%} AI rating, {1 - w:.0%} expert score.",
        f"- **AI rating:** 1 to 100, a rank within the {len(solid)}. **AI odds:** the chance of "
        f"touching double within {settings.find_days} trading days, learned from past prices.",
        "- **Expert:** the share of points earned on 9 ratios from the company's accounts.",
        f"- Yahoo had no {date:%Y-%m-%d} close for {(solid['price_date'] < f'{date:%Y-%m-%d}').sum()} "
        f"of the {len(solid)}. Those use their newest real close, dated in symbols.csv.",
        "- High odds of doubling usually also mean a high chance of a big fall.", "",
        "## Did the AI work on days it had not seen?", "",
        f"Tested on {check['newer_rows']:,} newer stock-days, from {check['newer_from']}:", "",
        *grid(["Which stocks", "Touched double within a month"], [
            ["All of them", f"{check['all']:.1%}"],
            ["The AI's 10 highest each day", f"{check['ai_top']:.1%}"],
            ["The 10 wildest each day, no AI", f"{check['wild_top']:.1%}"]]), "",
        f"**{finder.verdict(check)}.**",
        "This list holds only stocks that still trade today, so real results would be worse.", "",
        f"## The solid {len(solid)}", "",
        *grid(HEAD, rows_for(finder.pick(solid, count=len(solid)))), "",
        "## Left out", "",
        *grid(["Reason", "Symbols"], [[k, v] for k, v in left.value_counts().items()]), "",
        f"Every column is in [symbols.csv]({settings.find_folder}/symbols.csv).", ""])


def main(argv=None, source=None, settings=None, now=None, root="."):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--collect", action="store_true", help="download and rate everything again")
    p.add_argument("--open", action="store_true", help="open the window in your browser")
    p.add_argument("--max-price", type=float, help="such as 0.10, 0.05 or 0.01")
    p.add_argument("--sector", help='such as Healthcare, Energy or "Basic Materials"')
    p.add_argument("--theme", help="Medical, AI, Energy or Mining")
    p.add_argument("--us-only", action="store_true", help="leave out foreign companies' shares")
    p.add_argument("--count", type=int, default=10)
    a = p.parse_args(argv)
    settings = settings or Settings()
    if a.collect:
        now = now or pd.Timestamp.now(tz="UTC")
        source = source or CachedSource(get_source(settings), settings.cache_dir,
                                        dates.last_finished(now).date())
        try:
            table, views, news, date = collect(source, settings, now)
        except SourceBlocked as error:
            print(f"STOPPED: {error} Nothing was saved. Run it again later: finished "
                  "downloads are kept.", file=sys.stderr)
            return 2
        table, check = finder.rate(table, views, settings, date)
        saved = symbols.save(table, news, settings, date)
        (Path(settings.find_folder) / "ai_check.json").write_text(json.dumps(check, indent=1) + "\n")
        (Path(root) / "SYMBOLS.md").write_text(page(saved, check, settings, date))
    if not symbols.database(settings).exists():
        print("Nothing is saved yet. Run: python find.py --collect", file=sys.stderr)
        return 1
    if a.collect or a.open:
        page_file = window.build(settings).resolve()
        print(f"Window: {page_file}")
        if a.open:
            webbrowser.open(page_file.as_uri())
    best = finder.pick(symbols.read(settings), a.count, a.max_price, a.sector, a.theme, a.us_only)
    print("\n".join(grid(HEAD, rows_for(best))) if len(best) else "No solid symbol fits that.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
