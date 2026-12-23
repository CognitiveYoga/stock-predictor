"""What every data source must provide."""
from abc import ABC, abstractmethod

PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Volume", "Split"]


class SourceBlocked(RuntimeError):
    """The source refused to answer. We stop here and never invent prices."""


class Source(ABC):
    name = "unnamed"

    def __init__(self, settings):
        self.settings = settings

    @abstractmethod
    def prices(self, ticker, start, end):
        """Daily rows from start to end, both included, with PRICE_COLUMNS.

        Prices and volume must be adjusted for every split up to today, but not
        for dividends. Split is new shares per old share on its first day (0.01
        for a 1-for-100 reverse split) and 1.0 on other days. A day the source
        has a gap for is left as NaN. No data at all is an empty frame.
        """

    @abstractmethod
    def facts(self, ticker):
        """Today's name, exchange, sector and industry. Unknown values are None."""

    @abstractmethod
    def shares(self, ticker, date):
        """(share count, day it was reported), on or before date, or (None, None)."""

    def financials(self, ticker):
        """Company accounts for the symbol finder: {item: [[date, value, currency], ...]},
        oldest first, with items named like quarterlyTotalAssets. Empty if none."""
        return {}

    def about(self, ticker):
        """Name, exchange, sector, industry and news, a list of [date, title, publisher]."""
        return {}
