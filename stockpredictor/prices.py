"""Saves each stock's daily closes for the website's chart. These are not
predictions: every refresh replaces them, because a split changes old prices."""
import json
from pathlib import Path

import pandas as pd

from . import dates


def folder(settings):
    return Path(settings.results_dir) / "prices"


def first_day(settings, now):
    """A few months before the oldest run, so its chart shows what came before."""
    closes = [json.loads(f.read_text())["close_date"]
              for f in Path(settings.results_dir).glob("*.json")]
    oldest = pd.Timestamp(min(closes)) if closes else dates.last_finished(now)
    return oldest - pd.Timedelta(days=125)


def save(source, settings, ticker, now, missed=None):
    """Returns False, saving nothing, if the source has no price for the stock."""
    today = now.tz_convert(dates.NEW_YORK).tz_localize(None).normalize()
    done, start = dates.last_finished(now), first_day(settings, now)
    # Ask for as much as a run does, so that the cached download is used again.
    history = source.prices(ticker, today - pd.DateOffset(years=settings.years_of_history), today)
    split = history["Split"].loc[start:]
    days = dates.sessions()
    close = history["Close"].reindex(days[(days >= start) & (days <= done)])
    if close.notna().sum() == 0:
        return False
    facts = source.facts(ticker)
    data = {
        "name": facts.get("name"), "exchange": facts.get("exchange"),
        "industry": facts.get("industry"), "missed": missed or {},
        "splits": [[f"{d:%Y-%m-%d}", float(r)] for d, r in split[split != 1].items()],
        "days": [f"{d:%Y-%m-%d}" for d in close.index],
        "close": [None if pd.isna(v) else float(f"{v:.5g}") for v in close],
    }
    folder(settings).mkdir(parents=True, exist_ok=True)
    (folder(settings) / f"{ticker}.json").write_text(
        json.dumps(data, separators=(",", ":")) + "\n")
    return True


def read(settings):
    return {f.stem: json.loads(f.read_text()) for f in sorted(folder(settings).glob("*.json"))}
