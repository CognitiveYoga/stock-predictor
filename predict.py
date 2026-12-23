"""Run it with a date, such as: python predict.py 2025-12-25"""
import argparse
import re
import sys
from dataclasses import replace

import pandas as pd

from stockpredictor import dates, prices, report, site
from stockpredictor.cache import CachedSource
from stockpredictor.run import run
from stockpredictor.settings import Settings
from stockpredictor.sources import SourceBlocked, get_source


def a_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise argparse.ArgumentTypeError("write the date like 2025-12-25")
    try:
        return pd.Timestamp(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{value} is not a real date") from error


def main(argv=None):
    base = Settings()
    p = argparse.ArgumentParser(description="Rank penny stocks by their odds of doubling.")
    p.add_argument("date", type=a_date)
    p.add_argument("--tickers", help="comma-separated list to use instead of settings.py")
    for name in ("source", "min_price", "max_price", "min_dollar_volume", "cost", "picks",
                 "years_of_history", "seconds_between_requests"):
        value = getattr(base, name)
        p.add_argument("--" + name.replace("_", "-"), type=type(value), default=value)
    p.add_argument("--refresh", action="store_true", help="download again, ignoring the cache")
    a = vars(p.parse_args(argv))
    asked, refresh, tickers = a.pop("date"), a.pop("refresh"), a.pop("tickers")
    if tickers:
        a["tickers"] = tuple(t.strip().upper() for t in tickers.split(",") if t.strip())
    settings = replace(base, **a)
    now = pd.Timestamp.now(tz="UTC")
    source = CachedSource(get_source(settings), settings.cache_dir,
                          dates.last_finished(now).date(), refresh)
    try:
        name, table, info, actual = run(asked, source, settings, now)
    except SourceBlocked as error:
        print(f"\nSTOPPED: {error}\nNo prices were invented and nothing was saved.\n"
              "Try again later, or open colab.ipynb in Google Colab to run the same code there.",
              file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"\nSTOPPED: {error}", file=sys.stderr)
        return 1
    print(report.write(name, table, info, actual, settings))
    for ticker in settings.tickers:
        prices.save(source, settings, ticker, now)
    site.build(settings)
    print(f"Saved to RESULTS.md and {settings.results_dir}/{name}.md, and updated docs/index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
