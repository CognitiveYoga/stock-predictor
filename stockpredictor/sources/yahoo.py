"""Yahoo Finance through yfinance. Free, no key."""
import logging
import time

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFRateLimitError

from .base import PRICE_COLUMNS, Source, SourceBlocked

logging.getLogger("yfinance").setLevel(logging.CRITICAL)


def _plain_dates(index):
    return pd.DatetimeIndex(index.tz_localize(None)).normalize().as_unit("ns")


class YahooSource(Source):
    name = "Yahoo Finance"
    _last_request = 0.0

    def _ask(self, request, tries=3):
        """Run one request slowly, waiting longer after each refusal."""
        for attempt in range(tries):
            wait = self._last_request + self.settings.seconds_between_requests - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                return request()
            except YFRateLimitError as error:
                if attempt == tries - 1:
                    raise SourceBlocked(
                        "Yahoo is refusing requests right now (rate limit)."
                    ) from error
                time.sleep(10 * (attempt + 1))
            finally:
                YahooSource._last_request = time.time()

    def prices(self, ticker, start, end):
        raw = self._ask(lambda: yf.Ticker(ticker).history(
            start=start, end=end + pd.Timedelta(days=1),
            auto_adjust=False, actions=True, keepna=True,
        ))
        if raw is None or raw.empty:
            return pd.DataFrame(columns=PRICE_COLUMNS, index=pd.DatetimeIndex([]), dtype=float)
        raw.index = _plain_dates(raw.index)
        raw["Split"] = raw["Stock Splits"].fillna(0).replace(0, 1.0)
        out = raw[PRICE_COLUMNS].astype(float)
        # Yahoo writes a volume of 0 on days it has no price for.
        out.loc[out["Close"].isna(), "Volume"] = float("nan")
        return out[~out.index.duplicated(keep="last")]

    def facts(self, ticker):
        found = self._ask(lambda: yf.Search(ticker, max_results=5, news_count=0).quotes) or []
        hit = next((q for q in found if q.get("symbol") == ticker), {})
        return {
            "name": hit.get("longname") or hit.get("shortname"),
            "exchange": self._exchange(ticker) or hit.get("exchDisp"),
            "sector": hit.get("sector"),
            "industry": hit.get("industry"),
        }

    def _exchange(self, ticker):
        def request():
            t = yf.Ticker(ticker)
            t.history(period="5d")
            return t.get_history_metadata().get("fullExchangeName")
        return self._ask(request)

    def shares(self, ticker, date):
        counts = self._ask(lambda: yf.Ticker(ticker).get_shares_full(
            start=date - pd.DateOffset(months=18), end=date + pd.Timedelta(days=1)))
        if counts is None or len(counts) == 0:
            return None, None
        counts.index = _plain_dates(counts.index)
        counts = counts[counts.index <= date].dropna()
        if counts.empty:
            return None, None
        return float(counts.iloc[-1]), counts.index[-1]
