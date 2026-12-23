import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from stockpredictor import dates  # noqa: E402
from stockpredictor.settings import Settings  # noqa: E402
from stockpredictor.sources.base import Source  # noqa: E402

DATE = pd.Timestamp("2025-12-22")
NOW = pd.Timestamp("2026-12-23 17:00", tz="UTC")


def made_up(seed, start="2022-12-22", end="2026-12-22"):
    """Pretend prices, for tests only."""
    rng = np.random.default_rng(seed)
    days = dates.sessions()
    days = days[(days >= start) & (days <= end)]
    n = len(days)
    pull = np.zeros(n)
    noise = rng.normal(0, 0.08, n)
    for i in range(1, n):  # wanders, but stays near two cents
        pull[i] = 0.98 * pull[i - 1] + noise[i]
    close = 0.02 * np.exp(pull)
    open_ = close * np.exp(rng.normal(0, 0.03, n))
    high = np.maximum(open_, close) * np.exp(np.abs(rng.normal(0, 0.05, n)))
    high[rng.random(n) < 0.03] *= 2.5
    low = np.minimum(open_, close) * np.exp(-np.abs(rng.normal(0, 0.05, n)))
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close,
                         "Volume": rng.integers(2e6, 9e6, n).astype(float), "Split": 1.0},
                        index=days)


def add_split(history, day, ratio):
    """Rewrite a history the way Yahoo does after a split on that day.

    history is what one old share was worth. The split does not change that, but
    Yahoo then shows every day, before and after, in new shares.
    """
    out = history.copy()
    out[["Open", "High", "Low", "Close"]] /= ratio
    out["Volume"] *= ratio
    out.loc[pd.Timestamp(day), "Split"] = ratio
    return out


class FakeSource(Source):
    name = "Made-up prices"

    def __init__(self, histories):
        self.histories = histories

    def prices(self, ticker, start, end):
        return self.histories[ticker].loc[start:end]

    def facts(self, ticker):
        return {"name": ticker + " Inc", "exchange": "TEST", "sector": None, "industry": "Tests"}

    def shares(self, ticker, date):
        return 1e9, date


@pytest.fixture(scope="session")
def histories():
    return {f"T{i}": made_up(i) for i in range(4)}


@pytest.fixture
def settings(tmp_path):
    return Settings(tickers=("T0", "T1", "T2", "T3"), years_of_history=3,
                    results_dir=str(tmp_path / "results"), cache_dir=str(tmp_path / "cache"))
