"""One run: choose the close, predict, save, then compare if results exist."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import dates
from .features import dollar_volume, features, training_table
from .model import Model
from .sources import SourceBlocked
from .splits import in_terms_of, known_on
from .trade import trade


class NoneQualify(ValueError):
    def __init__(self, date, left_out):
        super().__init__(f"No stock on the list qualifies on {date:%Y-%m-%d}: {left_out}")
        self.left_out = left_out


UNFINISHED = ["Open", "High", "Low", "Close", "Volume"]


def load(source, settings, tickers, close_date, done, today):
    """Histories from the start of training to today.

    They must reach today even for an old date: Yahoo adjusts old prices for
    every split since, so missing a recent one would give a wrong old price.
    """
    start = close_date - pd.DateOffset(years=settings.years_of_history)
    histories = {}
    for ticker in tickers:
        history = source.prices(ticker, start, today).loc[start:today].copy()
        # A day still in progress keeps its split but not its unfinished prices.
        history.loc[history.index > done, UNFINISHED] = np.nan
        histories[ticker] = history
    if all(h["Close"].isna().all() for h in histories.values()):
        raise SourceBlocked(f"{source.name} returned no prices for any stock.")
    return histories


def any_price(settings):
    """A stock you typed in is used whatever it costs and however little it trades."""
    return replace(settings, min_price=0.0, max_price=float("inf"), min_dollar_volume=0.0)


def why_not(view, date, settings):
    """The reason a stock is left out on the chosen date, or None if it is in."""
    if view.empty:
        return "no prices from the data source"
    if view.index[-1] != date or np.isnan(view["Close"].iloc[-1]):
        return "no price from the data source for that day"
    price = round(float(view["Close"].iloc[-1]), 8)
    if price <= 0:
        return "no price from the data source for that day"
    if not settings.min_price <= price <= settings.max_price:
        return f"price {price:.4g} is outside the limits"
    if not view["Volume"].iloc[-1] > 0:
        return "did not trade that day"
    average = dollar_volume(view, settings.average_days).iloc[-1]
    if average < settings.min_dollar_volume:
        return f"trades only ${average:,.0f} a day on average"
    return None


def tags(source, ticker, view, date, settings):
    """Facts for the reader. The model does not use these."""
    n = settings.average_days
    last, recent = view.iloc[-1], view.iloc[-n:]
    year = view.loc[date - pd.DateOffset(years=1):]
    before = view["Volume"].iloc[-n - 1:-1].mean()
    reverse = view.index[view["Split"] < 1]
    count, reported = source.shares(ticker, date)
    facts = source.facts(ticker)
    flags = []
    quiet, gaps = int((recent["Volume"] == 0).sum()), int(recent["Close"].isna().sum())
    if quiet:
        flags.append(f"no trades on {quiet} of last {n} days")
    if dollar_volume(view, n).iloc[-1] < settings.min_dollar_volume:
        flags.append(f"trades under ${settings.min_dollar_volume:,.0f} a day")
    if gaps:
        flags.append(f"{gaps} of last {n} days missing")
    if last["Raw"] < 0.002:
        flags.append("one price step is 5% or more")
    return {
        **{k: facts.get(k) for k in ("name", "exchange", "sector", "industry")},
        "market_cap": None if count is None else count * last["Close"],
        "shares_reported": None if reported is None else str(reported.date()),
        "average_volume": recent["Volume"].mean(),
        "volume_spike": last["Volume"] / before if before > 0 else None,
        "volatility": np.log(view["Close"].ffill()).diff().iloc[-n:].std(),
        "low_52_weeks": year["Low"].min(),
        "high_52_weeks": year["High"].max(),
        "last_reverse_split": None if reverse.empty else
            f"1-for-{1 / view.loc[reverse[-1], 'Split']:g} on {reverse[-1]:%Y-%m-%d}",
        "flags": "; ".join(flags),
    }


def predict(source, settings, close_date, histories):
    """Pick and predict from the chosen date's view alone.

    With settings.only, that one stock is predicted and the list is only learned from.
    """
    views = {t: known_on(h, close_date) for t, h in histories.items()}
    one = settings.only
    if one:
        left_out = {one: why_not(views[one], close_date, any_price(settings))}
    else:
        left_out = {t: why_not(v, close_date, settings) for t, v in views.items()}
    eligible = [t for t, why in left_out.items() if why is None]
    if not eligible:
        raise NoneQualify(close_date, left_out)
    parts = [training_table({t: v}, any_price(settings) if t == one else settings)
             for t, v in views.items() if len(v)]
    past = pd.concat(parts).sort_values(["date", "ticker"], kind="stable").reset_index(drop=True)
    model = Model(settings, close_date).fit(past)
    today = pd.concat([features(views[t], settings.average_days).iloc[[-1]] for t in eligible])
    today.index = eligible
    table = model.predict(today)
    close = pd.Series({t: float(views[t]["Close"].iloc[-1]) for t in eligible})
    for column in table.columns.drop("odds"):
        table[column] *= close
    table.insert(0, "close", close)
    table = table.rename_axis("ticker").reset_index().sort_values(
        ["odds", "ticker"], ascending=[False, True], kind="stable").head(settings.picks)
    extra = pd.DataFrame([tags(source, t, views[t], close_date, settings) for t in table["ticker"]])
    info = {"eligible": eligible, "left_out": {t: w for t, w in left_out.items() if w},
            "checks": model.checks}
    return pd.concat([table.reset_index(drop=True), extra], axis=1), info


def compare(histories, close_date, tickers, settings, done):
    """What really happened. Each value is a number, 'pending' or 'no data'."""
    rows = {}
    for ticker in tickers:
        prices = in_terms_of(histories[ticker], close_date)
        row = {}
        for horizon in dates.HORIZONS:
            when = dates.target(close_date, horizon)
            if when > done:
                row[horizon] = "pending"
            else:
                value = prices["Close"].get(when, np.nan)
                row[horizon] = "no data" if np.isnan(value) else float(value)
        when = dates.target(close_date, "day")
        if when > done:
            row["trade"] = "pending"
        else:
            day = prices.loc[when].to_dict() if when in prices.index else None
            result = trade(float(prices.at[close_date, "Close"]), day, settings.cost)
            row["trade"] = "no data" if result is None else result
            row["next_high"] = None if result is None else float(day["High"])
        rows[ticker] = row
    return rows


def run(asked, source, settings, now=None):
    """Predictions are saved once. A later run only reads them and adds results."""
    asked = pd.Timestamp(asked).normalize()
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    done = dates.last_finished(now)
    close_date, early = dates.choose_close(asked, now)
    name = f"{asked:%Y-%m-%d}" + (f"-early-from-{close_date:%Y-%m-%d}" if early else "")
    folder = Path(settings.results_dir)
    folder.mkdir(parents=True, exist_ok=True)
    table_file, info_file = folder / f"{name}.csv", folder / f"{name}.json"
    today = now.tz_convert(dates.NEW_YORK).tz_localize(None).normalize()
    if table_file.exists() and info_file.exists():
        info = json.loads(info_file.read_text())
        histories = load(source, settings, info["eligible"], close_date, done, today)
    else:
        wanted = dict.fromkeys(settings.tickers + ((settings.only,) if settings.only else ()))
        histories = load(source, settings, wanted, close_date, done, today)
        table, info = predict(source, settings, close_date, histories)
        info.update(asked=f"{asked:%Y-%m-%d}", close_date=f"{close_date:%Y-%m-%d}", early=early,
                    made_at=now.isoformat(timespec="seconds"), source=source.name,
                    after_the_fact=bool(dates.target(close_date, "day") <= done))
        table.to_csv(table_file, index=False)
        info_file.write_text(json.dumps(info, indent=1))
    table = pd.read_csv(table_file, keep_default_na=False, na_values=[""])
    actual = compare(histories, close_date, info["eligible"], settings, done)
    return name, table, info, actual
