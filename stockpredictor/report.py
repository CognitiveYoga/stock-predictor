"""Writes the pages: results/<date>.md for each run and RESULTS.md for the newest."""
import json
from pathlib import Path

import pandas as pd

from . import dates
from .chart import draw

LABEL = {"day": "Next day", "week": "Week", "month": "Month", "year": "Year"}
TODAY = "†"  # marks a value that is today's, not the chosen date's


def price(value):
    return f"${value:.4f}" if value >= 0.01 else f"${value:.5f}"


def missing(value):
    return value is None or (not isinstance(value, str) and pd.isna(value))


def amount(value, sign=""):
    if missing(value):
        return "unknown"
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= size:
            return f"{sign}{value / size:.1f}{unit}"
    return f"{sign}{value:.0f}"


def text(value, mark=""):
    return "unknown" if missing(value) else str(value).replace("|", "/") + mark


def grid(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def money(value):
    return f"-${abs(value):.2f}" if value < 0 else f"${value:.2f}"


def summary(table, actual, info, settings):
    """Totals for the picks, and the doubling count for every eligible stock."""
    picks = [actual[t]["trade"] for t in table["ticker"]]
    done = [r for r in picks if isinstance(r, dict)]
    everyone = [actual[t]["trade"] for t in info["eligible"]]
    known = [r for r in everyone if isinstance(r, dict)]
    out = {"pending": "pending" in picks, "count": len(done),
           "doubled": sum(r["at_close"]["hit"] for r in done),
           "all_count": len(known), "all_doubled": sum(r["at_close"]["hit"] for r in known)}
    for way in ("at_close", "at_open"):
        nets = [r[way]["net"] for r in done]
        out[way] = sum(nets) / len(nets) if nets else None
        out[way + "_money"] = sum(nets) * settings.stake
    return out


def results_part(table, actual, info, settings):
    close = pd.Timestamp(info["close_date"])
    total = summary(table, actual, info, settings)
    lines = ["## What really happened", ""]
    if total["pending"]:
        lines += [f"**Pending.** The next trading day, {dates.target(close, 'day'):%Y-%m-%d}, "
                  "has not finished.", ""]
    elif not total["count"]:
        lines += ["**No data.** The source has no next-day prices for these stocks.", ""]
    else:
        n = total["count"]
        paid = n * settings.stake
        lines += [
            f"- **{total['doubled']} of the {n} picks doubled** the next day",
            f"- {total['all_doubled']} of all {total['all_count']} eligible stocks doubled",
            f"- **Bought at the close: {total['at_close']:+.1%}** on average, or "
            f"{money(total['at_close_money'])} on {money(paid)}",
            f"- Bought at the next open: {total['at_open']:+.1%} on average, or "
            f"{money(total['at_open_money'])} on {money(paid)}",
            f"- Both are after {settings.cost:.0%} in costs per trade", ""]
        rows = []
        for t in table.itertuples():
            r = actual[t.ticker]["trade"]
            if not isinstance(r, dict):
                rows.append([t.ticker, r, "", "", ""])
                continue
            high = f"{actual[t.ticker]['next_high'] / t.close - 1:+.0%}"
            rows.append([t.ticker, "yes" if r["at_close"]["hit"] else "no",
                         high if r["traded"] else "did not trade",
                         f"{r['at_close']['net']:+.1%}", f"{r['at_open']['net']:+.1%}"])
        lines += grid(["Ticker", "Doubled", "Day's high", "Bought at close", "Bought at open"], rows)
        lines.append("")
    lines += ["### Predicted against actual", "",
              "Each cell is the actual price, then the predicted middle. "
              "✓ means the actual was inside the predicted range.", ""]
    rows, inside, known = [], dict.fromkeys(LABEL, 0), dict.fromkeys(LABEL, 0)
    for t in table.itertuples():
        row = [t.ticker]
        for h in LABEL:
            real = actual[t.ticker][h]
            if isinstance(real, str):
                row.append(real)
                continue
            ok = getattr(t, f"{h}_low") <= real <= getattr(t, f"{h}_high")
            known[h] += 1
            inside[h] += ok
            row.append(f"{price(real)} / {price(getattr(t, f'{h}_mid'))} {'✓' if ok else '✗'}")
        rows.append(row)
    if any(known.values()):
        rows.append(["**In range**"] + [f"{inside[h]} of {known[h]}" if known[h] else "" for h in LABEL])
    head = ["Ticker"] + [f"{LABEL[h]} ({dates.target(close, h):%Y-%m-%d})" for h in LABEL]
    return lines + grid(head, rows) + [""]


def check_part(info, settings):
    odds = info["checks"]["odds"]
    lines = ["## How far to trust this", "",
             f"- Learned from {odds['rows']:,} past days, of which {odds['doubled']} "
             "doubled the next day."]
    if "ranking" in odds:
        lines.append(
            f"- Tested on newer days it had not learned from: it guessed {odds['guessed_rate']:.1%} "
            f"would double and {odds['real_rate']:.1%} did ({odds['newer_doubled']} of "
            f"{odds['newer_rows']:,}). The odds above are corrected for that.")
        lines.append(f"- Ranking score on those days: {odds['ranking']:.2f}. "
                     "0.50 is a coin flip and 1.00 is perfect.")
    held = [f"{LABEL[h].lower()} {info['checks'][h]['held_before_widening']:.0%}" for h in LABEL
            if info["checks"][h]["held_before_widening"] is not None]
    if held:
        lines.append(f"- Ranges held on newer days: {', '.join(held)}. The aim is "
                     f"{settings.range_width:.0%}, so ranges that fell short were widened.")
    return lines + ["- One day and a handful of stocks cannot show whether the model works.", ""]


def page(name, table, info, actual, settings, picture):
    made = pd.Timestamp(info["made_at"]).tz_convert(dates.NEW_YORK)
    lines = [f"# {info['asked']}: {len(table)} penny stocks", ""]
    if info["early"]:
        lines += [f"**Early run.** The market has not closed for {info['asked']} yet, so this "
                  f"uses the latest finished close, {info['close_date']}.", ""]
    elif info["asked"] != info["close_date"]:
        lines += [f"The market was closed on {info['asked']}, so this uses the "
                  f"{info['close_date']} close.", ""]
    when = "after the next day had finished, using only earlier data" if info["after_the_fact"] \
        else "**before the next day's result was known**"
    lines += [f"Predicted {made:%Y-%m-%d %H:%M} New York time, {when}. "
              f"Prices from {info['source']}. Not advice, and no real trades.", ""]
    lines += [f"![Next-day predictions]({picture})", "", "## Predictions", "",
              "Ranked by the odds of touching +100% the next trading day. "
              f"Each price is the middle, with the {settings.range_width:.0%} range below it.", ""]
    span = lambda t, h: (f"{price(getattr(t, f'{h}_mid'))}<br>{price(getattr(t, f'{h}_low'))} to "
                         f"{price(getattr(t, f'{h}_high'))}")
    lines += grid(["#", "Ticker", "Name", "Exchange", "Price", "Odds of doubling", *LABEL.values()],
                  [[i, t.ticker, text(t.name, TODAY), text(t.exchange, TODAY), price(t.close),
                    f"{t.odds:.1%}", *(span(t, h) for h in LABEL)]
                   for i, t in enumerate(table.itertuples(index=False), 1)])
    lines.append("")
    if len(table) < settings.picks:
        lines += [f"Only {len(table)} stocks on the list qualified that day.", ""]
    lines += results_part(table, actual, info, settings)
    lines += ["## Tags", ""]
    lines += grid(
        ["Ticker", "Sector", "Industry", "Market cap", "Avg volume", "Volume spike", "Volatility",
         "52-week range", "Last reverse split", "Watch out"],
        [[t.ticker, text(t.sector, TODAY), text(t.industry, TODAY), amount(t.market_cap, "$"),
          amount(t.average_volume), "unknown" if missing(t.volume_spike) else f"{t.volume_spike:.1f}x",
          f"{t.volatility:.0%} a day", f"{price(t.low_52_weeks)} to {price(t.high_52_weeks)}",
          "none found" if missing(t.last_reverse_split) else t.last_reverse_split,
          "" if missing(t.flags) else t.flags] for t in table.itertuples(index=False)])
    n = settings.average_days
    lines += ["", f"{TODAY} Value from the day of the prediction run, not the chosen date. "
              "Everything else is from the chosen date. Market cap uses the last share count "
              f"{info['source']} had by then. Average volume and volatility cover {n} trading days. Reverse "
              f"splits are searched for {settings.years_of_history} years back.", ""]
    if info["left_out"]:
        lines += ["## Left out", ""] + [f"- {t}: {why}" for t, why in info["left_out"].items()] + [""]
    return lines + check_part(info, settings)


def index_row(folder, name):
    note = json.loads((folder / f"{name}.json").read_text()).get("latest", {})
    return [f"[{name}](results/{name}.md)", note.get("picks", ""), note.get("doubled", ""),
            note.get("at_close", "")]


def write(name, table, info, actual, settings, root="."):
    folder = Path(settings.results_dir)
    draw(table, actual, info, folder / f"{name}.png")
    lines = page(name, table, info, actual, settings, f"{name}.png")
    (folder / f"{name}.md").write_text("\n".join(lines) + "\n")
    total = summary(table, actual, info, settings)
    info["actual"] = actual
    info["latest"] = {
        "picks": len(table),
        "doubled": "pending" if total["pending"] else f"{total['doubled']} of {total['count']}",
        "at_close": "pending" if total["pending"] else
                    "no data" if total["at_close"] is None else f"{total['at_close']:+.1%}"}
    (folder / f"{name}.json").write_text(json.dumps(info, indent=1) + "\n")
    names = sorted(p.stem for p in folder.glob("*.json"))
    top = ["# Results", ""] + grid(["Date", "Picks", "Doubled", "Profit or loss"],
                                   [index_row(folder, n) for n in names])
    top += ["", f"Newest run: {name}. Profit or loss is for buying at the close, after costs.", ""]
    newest = page(name, table, info, actual, settings, f"results/{name}.png")
    (Path(root) / "RESULTS.md").write_text("\n".join(top + ["---", ""] + newest) + "\n")
    return "\n".join(lines).replace("<br>", ", ")
