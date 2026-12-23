"""Keeps downloads on disk, so a stopped or repeated run does not ask twice."""
import json
from pathlib import Path

import pandas as pd


class CachedSource:
    """Wraps any source. Whole histories are replaced, never patched, because a
    new split changes every older price. stamp names the newest finished close:
    prices are asked for again once a newer one exists."""

    def __init__(self, source, folder, stamp, refresh=False):
        self.source, self.name, self.refresh = source, source.name, refresh
        self.folder = Path(folder) / type(source).__name__
        self.folder.mkdir(parents=True, exist_ok=True)
        self.stamp, self._fresh = str(stamp), set()

    def prices(self, ticker, start, end):
        data, info = self.folder / f"{ticker}.csv", self.folder / f"{ticker}.json"
        if info.exists() and data.exists() and (not self.refresh or ticker in self._fresh):
            have = json.loads(info.read_text())
            if have["start"] <= str(start.date()) and have["stamp"] == self.stamp:
                out = pd.read_csv(data, index_col=0, parse_dates=True)
                out.index = out.index.as_unit("ns")
                return out
        out = self.source.prices(ticker, start, end)
        out.to_csv(data)
        info.write_text(json.dumps({"start": str(start.date()), "stamp": self.stamp}))
        self._fresh.add(ticker)
        return out

    def _remember(self, path, make):
        if path.exists() and not self.refresh:
            return json.loads(path.read_text())
        value = make()
        path.write_text(json.dumps(value))
        return value

    def facts(self, ticker):
        return self._remember(self.folder / f"{ticker}.facts.json",
                              lambda: self.source.facts(ticker))

    def financials(self, ticker):
        return self._remember(self.folder / f"{ticker}.financials.{self.stamp}.json",
                              lambda: self.source.financials(ticker))

    def about(self, ticker):
        return self._remember(self.folder / f"{ticker}.about.{self.stamp}.json",
                              lambda: self.source.about(ticker))

    def shares(self, ticker, date):
        def make():
            count, day = self.source.shares(ticker, date)
            return [count, None if day is None else str(day.date())]
        count, day = self._remember(self.folder / f"{ticker}.shares.{date:%Y-%m-%d}.json", make)
        return count, None if day is None else pd.Timestamp(day)
