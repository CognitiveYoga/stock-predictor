"""Finds symbols worth predicting: collect, check, rate, then narrow down.

Two separate ratings, so you can see when they disagree:
- expert: points for ratios that analysts use, from the company's accounts
- AI: learned from past prices, the odds of touching double within a month
"""
import re

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .features import YEAR, dollar_volume, features
from .model import TREES, _logit, split_by_time

# Ratio: (full point, half a point, whether higher is better).
EXPERT = {
    "current_ratio": (1.5, 1.0, True),
    "liabilities_to_assets": (0.5, 1.0, False),
    "altman_z": (2.6, 1.1, True),            # Altman's own safe and distress lines
    "return_on_assets": (0.0, -0.25, True),
    "runway_months": (18, 6, True),
    "share_growth": (0.05, 0.25, False),
    "price_to_book": (1.5, 4.0, False),
    "price_to_sales": (1.0, 4.0, False),
    "revenue_growth": (0.10, 0.0, True),
}
FACTS = ["name", "exchange", "sector", "industry"]
TRADING = ["price", "dollars_a_day", "volatility", "move_month", "move_year",
           "low_52_weeks", "high_52_weeks"]
CORE = FACTS + TRADING + ["market_cap", "last_report", "current_ratio", "liabilities_to_assets",
                          "altman_z", "return_on_assets", "runway_months", "share_growth",
                          "price_to_book"]
FULL = CORE + ["price_to_sales", "revenue_growth"]  # also has sales to measure
THEMES = {"AI": re.compile(r"\bA\.?I\b|artificial intelligence|machine learning|robot", re.I)}


def level(price):
    return next((n for n, top in (("penny", 0.01), ("nickel", 0.05), ("dime", 0.10))
                 if price <= top), "over a dime")


def themes(facts):
    """Markets to filter by. AI is only a word search in the name and news titles."""
    found = {"Healthcare": ["Medical"], "Energy": ["Energy"], "Utilities": ["Energy"],
             "Basic Materials": ["Mining and materials"]}.get(facts.get("sector"), [])
    if facts.get("industry") == "Solar":
        found = ["Energy"]
    words = " ".join([facts.get("name") or ""] + [n[1] for n in facts.get("news") or []])
    return ", ".join(found + [t for t, pattern in THEMES.items() if pattern.search(words)])


def trading(view, settings):
    """Price and trading measures on the last day of a view."""
    close = view["Close"].ffill()
    year = view.iloc[-YEAR:]
    move = np.log(close).diff()
    return {
        "price": round(float(view["Raw"].iloc[-1]), 8),
        "dollars_a_day": float(dollar_volume(view, settings.average_days).iloc[-1]),
        "volatility": float(move.iloc[-60:].std()),
        "move_month": float(close.iloc[-1] / close.iloc[-22] - 1),
        "move_year": float(close.iloc[-1] / close.iloc[-YEAR - 1] - 1),
        "low_52_weeks": float(year["Low"].min()), "high_52_weeks": float(year["High"].max()),
        "days_traded": int((view["Volume"].iloc[-settings.average_days:] > 0).sum()),
    }


def _series(accounts, item, date, periods):
    """The first of these periods that has data on or before date."""
    for period in periods:
        rows = [r for r in accounts.get(period + item, []) if r[0] <= f"{date:%Y-%m-%d}"]
        if rows:
            return rows
    return []


def ratios(accounts, view, date, rate):
    """The ratios experts use. rate(currency) is US dollars for one unit.
    Anything the accounts do not say is None, never a guess."""
    def last(item, periods):
        rows = _series(accounts, item, date, periods)
        return rows[-1] if rows else (None, None, None)

    held = lambda item: last(item, ("quarterly", "annual"))[1]  # on one day
    flow = lambda item: last(item, ("trailing", "annual"))[1]   # over 12 months
    divide = lambda a, b: None if a is None or b is None or b <= 0 else a / b
    day, assets, currency = last("TotalAssets", ("quarterly", "annual"))
    owed, now, due = map(held, ("TotalLiabilitiesNetMinorityInterest", "CurrentAssets",
                                "CurrentLiabilities"))
    kept, cash = map(held, ("RetainedEarnings", "CashCashEquivalentsAndShortTermInvestments"))
    ebit, profit, flowed, sales = map(flow, ("EBIT", "NetIncome", "OperatingCashFlow",
                                             "OperatingRevenue"))
    out = dict.fromkeys(["market_cap", "last_report", "altman_z", "runway_months", "share_growth",
                         "price_to_book", "price_to_sales", "revenue_growth"])
    out.update(last_report=day, currency=currency, cash=cash, revenue=sales, net_income=profit,
               operating_cash_flow=flowed, current_ratio=divide(now, due),
               liabilities_to_assets=divide(owed, assets),
               return_on_assets=divide(profit, assets))
    if None not in (assets, owed, now, due, kept, ebit) and assets > 0 and owed > 0:
        out["altman_z"] = (6.56 * (now - due) + 3.26 * kept + 6.72 * ebit) / assets \
            + 1.05 * (assets - owed) / owed
    if flowed is not None and cash is not None:
        # A company that brings in cash cannot run out this way. 120 stands for that.
        out["runway_months"] = 120.0 if flowed >= 0 else min(120.0, 12 * cash / -flowed)
    count_day, count, _ = last("OrdinarySharesNumber", ("quarterly", "annual"))
    if count:
        split = view["Split"]
        since = lambda d: float(split[split.index > pd.Timestamp(d)].prod())
        count *= since(count_day)  # today's shares, if a split came after the report
        out["shares"] = count
        out["market_cap"] = count * float(view["Raw"].iloc[-1])
        rows = [r for p in ("quarterly", "annual") for r in _series(
            accounts, "OrdinarySharesNumber", date, (p,))]
        ago = pd.Timestamp(count_day) - pd.DateOffset(years=1)
        gap = lambda r: abs((pd.Timestamp(r[0]) - ago).days)
        before = min(rows, key=gap)
        if gap(before) <= 100 and before[1] > 0:
            out["share_growth"] = count / (before[1] * since(before[0])) - 1
        dollars = rate(currency) if currency else None
        if dollars:
            if assets is not None and owed is not None and assets != owed:
                out["price_to_book"] = out["market_cap"] / ((assets - owed) * dollars)
            if sales and sales > 0:
                out["price_to_sales"] = out["market_cap"] / (sales * dollars)
    years = _series(accounts, "OperatingRevenue", date, ("annual",))
    if len(years) > 1 and years[-2][1] > 0:
        out["revenue_growth"] = years[-1][1] / years[-2][1] - 1
    return out


def expert(row):
    """0 to 100: the share of points earned. An unknown ratio earns nothing."""
    points = 0.0
    for name, (full, half, higher) in EXPERT.items():
        value = row.get(name)
        if value is None or pd.isna(value) or (name == "price_to_book" and value <= 0):
            continue  # a negative book value means it owes more than it owns
        reached = (lambda line: value >= line) if higher else (lambda line: value <= line)
        points += 1.0 if reached(full) else 0.5 if reached(half) else 0.0
    return 100 * points / len(EXPERT)


def why_not(row, settings, date):
    """The reason a symbol is not solid enough, or None if it is."""
    if len(row["ticker"]) == 5 and row["ticker"].endswith("Q"):
        return "in bankruptcy"  # OTC marks these with a fifth letter, Q
    price = row.get("price")
    if price is None or pd.isna(price):
        return "no recent price, or under a year of prices"
    if price > settings.find_max_price:
        return "over a dime"
    if price < settings.find_min_price:
        return f"under ${settings.find_min_price}"
    if row["dollars_a_day"] < settings.find_min_dollar_volume:
        return "trades too little"
    gone = [c for c in CORE if row.get(c) is None or pd.isna(row.get(c))]
    if gone:
        return "missing " + ", ".join(gone)
    if row["dollars_a_day"] > row["market_cap"]:
        return "share count or split looks wrong"  # trades more a day than it is worth
    if pd.Timestamp(row["last_report"]) < date - pd.DateOffset(months=settings.find_report_months):
        return "accounts too old"
    return None


def answers(view, days):
    """Whether the high touched double the close within the next days. Blank if not yet known."""
    high = view["High"].to_numpy()
    later = pd.concat([view["High"].shift(-n) for n in range(1, days + 1)], axis=1).max(axis=1)
    hit = (later >= 2 * view["Close"]).astype(float)
    known = (np.arange(len(high)) + days < len(high)) & view["Close"].notna() & later.notna()
    end = pd.Series(view.index, index=view.index).shift(-days)
    return pd.DataFrame({"end": end, "hit": hit.where(known)})


def _fit(rows, columns, seed):
    return HistGradientBoostingClassifier(random_state=seed, **TREES).fit(
        rows[columns], rows["hit"].astype(int))


def ai_odds(views, settings):
    """Each stock's odds of touching double within a month, and how the AI did on
    newer days that it had not seen. Views must already end on the chosen date."""
    parts, latest = [], {}
    for ticker, view in views.items():
        table = features(view, settings.average_days)
        latest[ticker] = table.iloc[-1]
        table = table.join(answers(view, settings.find_days)).assign(ticker=ticker)
        traded = dollar_volume(view, settings.average_days) >= settings.find_min_dollar_volume
        parts.append(table[traded & (view["Raw"] >= settings.find_min_price)
                           & (view["Volume"] > 0) & table["hit"].notna()])
    rows = pd.concat(parts).rename_axis("date").reset_index()
    rows = rows.sort_values(["date", "ticker"], kind="stable").reset_index(drop=True)
    latest = pd.DataFrame(latest).T.astype(float)
    columns = list(latest.columns)
    old, new = split_by_time(rows, "end")
    guess = _fit(old, columns, settings.seed).predict_proba(new[columns])[:, 1]
    calibrate = LogisticRegression().fit(_logit(guess), new["hit"].astype(int))
    new = new.assign(guess=guess)
    best = lambda by: float(new.sort_values(by, ascending=False).groupby("date").head(10)
                            ["hit"].mean())
    check = {"rows": len(rows), "newer_rows": len(new), "stocks": len(views),
             "newer_from": f"{new['date'].min():%Y-%m-%d}", "all": float(new["hit"].mean()),
             "ai_top": best("guess"), "wild_top": best("volatility_60"),
             "ranking": float(roc_auc_score(new["hit"], guess)),
             "wild_ranking": float(roc_auc_score(
                 new["hit"], new["volatility_60"].fillna(new["volatility_60"].median())))}
    raw = _fit(rows, columns, settings.seed).predict_proba(latest)[:, 1]
    if calibrate.coef_[0, 0] > 0:  # a negative slope would turn the ranking upside down
        raw = calibrate.predict_proba(_logit(raw))[:, 1]
    return pd.Series(raw, index=latest.index), check


def rate(table, views, settings, date):
    """Adds the reasons, the solid list, both ratings and the final score."""
    table = table.copy()
    table["left_out"] = [why_not(r, settings, date) for r in table.to_dict("records")]
    table["complete"] = table[FULL].notna().all(axis=1)
    # Every value available comes first, then the most traded.
    solid = table[table["left_out"].isna()].sort_values(
        ["complete", "dollars_a_day"], ascending=False)
    solid = solid["ticker"].head(settings.find_size)
    table["solid"] = table["ticker"].isin(solid)
    table["expert"] = [expert(r) if s else None
                       for r, s in zip(table.to_dict("records"), table["solid"])]
    odds, check = ai_odds({t: views[t] for t in solid}, settings)
    table["ai_odds"] = table["ticker"].map(odds)
    table["ai_rating"] = table["ticker"].map((100 * odds.rank(pct=True)).round())
    w = settings.find_ai_weight
    table["score"] = w * table["ai_rating"] + (1 - w) * table["expert"]
    return table, check


def pick(table, count=10, max_price=None, sector=None, theme=None, us_only=False):
    """The best of the solid list, after any filters."""
    t = table[table["solid"].astype(bool)]
    if max_price is not None:
        t = t[t["price"] <= max_price]
    if sector:
        t = t[t["sector"].str.lower() == sector.lower()]
    if theme:
        t = t[t["themes"].fillna("").str.lower().str.contains(theme.lower(), regex=False)]
    if us_only:
        t = t[~t["foreign_share"].astype(bool)]
    return t.sort_values(["score", "dollars_a_day"], ascending=False).head(count)


def verdict(check):
    """What the test on newer days says, in one sentence."""
    ai, wild = check["ai_top"], check["wild_top"]
    if ai <= wild:
        return "On days it had not seen, the AI did not beat picking the wildest stocks"
    small = "only just " if ai < 1.25 * wild else ""
    return f"On days it had not seen, the AI {small}beat picking the wildest stocks"
