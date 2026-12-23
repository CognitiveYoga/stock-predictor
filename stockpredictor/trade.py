"""The trade rule: one day only, out at +100% or at the close."""
import math


def _one(entry, high, close, cost):
    target = 2 * entry
    hit = high >= target
    gross = 1.0 if hit else close / entry - 1
    return {"hit": bool(hit), "net": gross - cost}


def trade(entry_close, next_day, cost):
    """Result of buying at the close, and of buying at the next day's open.

    next_day holds Open, High, Low, Close and Volume in the same share terms as
    entry_close. Returns None if there is no price for that day.
    """
    if next_day is None or any(math.isnan(next_day[k]) for k in ("Open", "High", "Close")):
        return None
    if not next_day["Volume"] > 0:  # nobody traded, so nothing could be sold
        flat = {"hit": False, "net": -cost}
        return {"traded": False, "at_close": flat, "at_open": dict(flat)}
    return {
        "traded": True,
        "at_close": _one(entry_close, next_day["High"], next_day["Close"], cost),
        "at_open": _one(next_day["Open"], next_day["High"], next_day["Close"], cost),
    }
