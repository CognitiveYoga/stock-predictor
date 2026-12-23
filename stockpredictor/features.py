"""Turns a price history into model inputs and training answers.

Every function here receives a history already cut at the chosen date.
"""
import numpy as np
import pandas as pd

from .dates import HORIZONS, targets

YEAR = 252  # trading days


def dollar_volume(view, days):
    return (view["Close"] * view["Volume"]).rolling(days, min_periods=1).mean()


def features(view, average_days=20):
    """One row per day, using only that day and the days before it."""
    close = view["Close"].ffill()
    high, low = view["High"].ffill(), view["Low"].ffill()
    volume = view["Volume"].fillna(0)
    move = np.log(close).diff()
    f = pd.DataFrame(index=view.index)
    f["log_price"] = np.log(view["Raw"].ffill())
    f["tick"] = 0.0001 / view["Raw"].ffill()
    for days in (1, 5, 21, 63, 126, YEAR):
        f[f"move_{days}"] = np.log(close).diff(days)
    f["volatility_20"] = move.rolling(20, min_periods=10).std()
    f["volatility_60"] = move.rolling(60, min_periods=30).std()
    f["day_range"] = np.log(high / low)
    f["place_in_day"] = (close - low) / (high - low).where(high > low)
    f["volume_spike"] = np.log1p(volume / volume.rolling(average_days, min_periods=5).mean())
    f["log_dollars"] = np.log1p(dollar_volume(view, average_days))
    f["quiet_days"] = (volume == 0).rolling(average_days, min_periods=5).mean()
    f["below_high"] = np.log(close / high.rolling(YEAR, min_periods=20).max())
    f["above_low"] = np.log(close / low.rolling(YEAR, min_periods=20).min())
    jump = high / close.shift(1)
    f["best_jump_63"] = np.log(jump.rolling(63, min_periods=10).max())
    f["doubles_252"] = (jump >= 2).rolling(YEAR, min_periods=20).sum()
    return f.replace([np.inf, -np.inf], np.nan)


def answers(view):
    """What followed each day. Blank if it was not yet known at the end of view."""
    a = pd.DataFrame(index=view.index)
    for horizon in HORIZONS:
        when = targets(view.index, horizon)
        later = view["Close"].reindex(when).to_numpy()
        a[f"{horizon}_end"] = when
        a[f"{horizon}_move"] = np.log(later / view["Close"].to_numpy())
    nxt = view[["High", "Volume"]].reindex(pd.DatetimeIndex(a["day_end"]))
    known = nxt["High"].notna().to_numpy() & view["Close"].notna().to_numpy()
    hit = (nxt["High"].to_numpy() >= 2 * view["Close"].to_numpy()) & (nxt["Volume"].to_numpy() > 0)
    a["doubled"] = np.where(known, hit.astype(float), np.nan)
    return a


def training_table(views, settings):
    """All past days that were in the price range at the time and really traded."""
    parts = []
    for ticker, view in views.items():
        table = features(view, settings.average_days).join(answers(view))
        table["ticker"] = ticker
        raw = view["Raw"].round(8)
        keep = (raw > 0) & raw.between(settings.min_price, settings.max_price)
        keep &= view["Volume"] > 0
        parts.append(table[keep])
    table = pd.concat(parts).rename_axis("date").reset_index()
    return table.sort_values(["date", "ticker"], kind="stable").reset_index(drop=True)
