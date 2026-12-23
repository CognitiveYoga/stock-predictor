"""Yahoo Finance through yfinance. Free, no key."""
import logging
import time

import pandas as pd
import yfinance as yf
from yfinance.data import YfData
from yfinance.exceptions import YFRateLimitError

from .base import PRICE_COLUMNS, Source, SourceBlocked

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

ACCOUNTS = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
# Yahoo leaves its TotalRevenue empty here. OperatingRevenue holds the same figure.
ITEMS = ("TotalAssets", "TotalLiabilitiesNetMinorityInterest", "CurrentAssets",
         "CurrentLiabilities", "RetainedEarnings", "CashCashEquivalentsAndShortTermInvestments",
         "TotalDebt", "StockholdersEquity", "OrdinarySharesNumber", "OperatingRevenue",
         "GrossProfit", "EBIT", "NetIncome", "OperatingCashFlow")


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

    def financials(self, ticker):
        kinds = [period + item for item in ITEMS for period in ("annual", "quarterly", "trailing")]
        now = int(time.time())
        reply = self._ask(lambda: YfData().get(ACCOUNTS + ticker, params={
            "symbol": ticker, "type": ",".join(kinds),
            "period1": now - 4 * 365 * 86400, "period2": now}))
        if reply.status_code != 200:
            raise SourceBlocked(f"Yahoo answered with error {reply.status_code}.")
        found = {}
        for part in reply.json()["timeseries"]["result"] or []:
            kind = part["meta"]["type"][0]
            rows = [[r["asOfDate"], float(r["reportedValue"]["raw"]), r.get("currencyCode")]
                    for r in part.get(kind) or [] if r]
            if rows:
                found[kind] = sorted(rows, key=lambda r: r[0])
        return found

    def about(self, ticker):
        found = self._ask(lambda: yf.Search(ticker, max_results=5, news_count=8))
        hit = next((q for q in found.quotes or [] if q.get("symbol") == ticker), {})
        news = [[f"{pd.Timestamp(n['providerPublishTime'], unit='s'):%Y-%m-%d}",
                 n["title"], n.get("publisher")]
                for n in found.news or []
                # A story listing many stocks is a market round-up, not this company's news.
                if ticker in (n.get("relatedTickers") or []) and len(n["relatedTickers"]) <= 3]
        return {"name": hit.get("longname") or hit.get("shortname"),
                "exchange": hit.get("exchDisp"), "sector": hit.get("sector"),
                "industry": hit.get("industry"), "news": sorted(news, reverse=True)}
