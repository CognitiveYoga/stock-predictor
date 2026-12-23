"""Undo splits that happened after the chosen date."""
import pandas as pd

from .dates import sessions

PRICES = ["Open", "High", "Low", "Close"]


def later_splits(split):
    """For each day, the product of all splits after it."""
    return split[::-1].cumprod()[::-1].shift(-1).fillna(1.0)


def in_terms_of(history, date):
    """Rewrite a split-adjusted history in the chosen date's own shares.

    The close on the chosen date becomes the price people really paid. Later
    days stay comparable with it, so a split overnight does not look like a gain.
    The Raw column is what each day's close really was on that day.

    Splits after the chosen date are used only to cancel Yahoo's adjustment.
    """
    out = history.copy()
    days = sessions()
    if len(out):
        out = out.reindex(days[(days >= out.index[0]) & (days <= out.index[-1])])
    out["Split"] = out["Split"].fillna(1.0)
    factor = out.loc[out.index > pd.Timestamp(date), "Split"].prod()
    out["Raw"] = out["Close"] * later_splits(out["Split"])
    out[PRICES] = out[PRICES] * factor
    out["Volume"] = out["Volume"] / factor
    return out


def known_on(history, date):
    """The chosen date's view: its own share terms, and nothing after it."""
    return in_terms_of(history, date).loc[:pd.Timestamp(date)]
