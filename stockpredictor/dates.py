"""Trading days, finished closes and the dates each prediction points to."""
from functools import lru_cache

import pandas as pd
import pandas_market_calendars as mcal

NEW_YORK = "America/New_York"
# Yahoo's OTC prices are delayed, so wait a little after the bell.
CLOSE_DELAY = pd.Timedelta(minutes=30)

HORIZONS = {
    "day": None,  # the next trading day
    "week": pd.DateOffset(weeks=1),
    "month": pd.DateOffset(months=1),
    "year": pd.DateOffset(years=1),
}


@lru_cache(maxsize=1)
def _schedule():
    end = pd.Timestamp.now() + pd.DateOffset(years=3)
    s = mcal.get_calendar("NYSE").schedule("2010-01-01", end)
    s.index = pd.DatetimeIndex(s.index).as_unit("ns")
    return s


def sessions():
    """Every NYSE trading day, past and near future."""
    return _schedule().index


def on_or_before(date):
    """The date itself if the market was open, else the last trading day before."""
    days = sessions()
    i = days.searchsorted(pd.Timestamp(date), side="right") - 1
    if i < 0:
        raise ValueError(f"{date} is too early for the market calendar")
    return days[i]


def last_finished(now=None):
    """The newest trading day whose close is final."""
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    if now.tzinfo is None:
        raise ValueError("now needs a time zone")
    closes = _schedule()["market_close"]
    return closes.index[closes + CLOSE_DELAY <= now][-1]


def targets(starts, horizon):
    """For each start day, the trading day its prediction is about."""
    days = sessions()
    starts = pd.DatetimeIndex(starts).as_unit("ns")
    if horizon == "day":
        return days[days.searchsorted(starts, side="right")]
    return days[days.searchsorted(starts + HORIZONS[horizon], side="right") - 1]


def target(start, horizon):
    return targets([start], horizon)[0]


def choose_close(asked, now=None):
    """Return (close to use, whether an earlier close stood in for one not finished)."""
    wanted = on_or_before(asked)
    done = last_finished(now)
    return (wanted, False) if wanted <= done else (done, True)


