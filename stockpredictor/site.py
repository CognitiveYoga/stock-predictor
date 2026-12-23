"""Builds the website: docs/index.html, from everything saved in results/."""
import json
from pathlib import Path

import pandas as pd

from . import dates, prices

TEMPLATE = Path(__file__).with_name("site.html")
LIVE_SHOWN = 20  # newest live runs on the page. Older ones stay in results/.
KEEP = ["ticker", "name", "industry", "close", "odds", "market_cap", "average_volume",
        "volatility", "low_52_weeks", "high_52_weeks", "last_reverse_split", "flags"] + [
        f"{h}_{part}" for h in dates.HORIZONS for part in ("low", "mid", "high")]


def read_run(file):
    info = json.loads(file.read_text())
    if "actual" not in info:  # stopped halfway: the next refresh finishes it
        return None
    table = pd.read_csv(file.with_suffix(".csv"), keep_default_na=False, na_values=[""])
    stocks = json.loads(table[KEEP].to_json(orient="records", double_precision=15))
    for stock in stocks:
        stock["actual"] = info["actual"][stock["ticker"]]
    close = pd.Timestamp(info["close_date"])
    return {**{k: info[k] for k in ("asked", "close_date", "early", "after_the_fact", "left_out")},
            "learned": info["checks"]["odds"], "stocks": stocks,
            "targets": {h: f"{dates.target(close, h):%Y-%m-%d}" for h in dates.HORIZONS}}


def all_runs(settings):
    """One run per closing day, with the typed-in stocks beside the list."""
    folder, runs = Path(settings.results_dir), {}
    # The same close can have been asked for twice, such as on a holiday.
    for run in sorted(filter(None, map(read_run, folder.glob("*.json"))),
                      key=lambda r: (not r["early"], r["asked"])):
        runs[run["close_date"]] = run
    for file in sorted(folder.glob("added/*/*.json")):
        run = read_run(file)
        if run is None:
            continue
        home = runs.setdefault(run["close_date"], {**run, "stocks": []})
        home["stocks"] += run["stocks"]
    for run in runs.values():
        run["stocks"].sort(key=lambda s: (-s["odds"], s["ticker"]))
    runs = [runs[day] for day in sorted(runs)]
    tests = [r for r in runs if r["after_the_fact"]]
    return tests + [r for r in runs if not r["after_the_fact"]][-LIVE_SHOWN:]


def build(settings, root="."):
    stocks = prices.read(settings)
    now = pd.Timestamp.now(tz=dates.NEW_YORK)
    data = {"runs": all_runs(settings), "stocks": stocks, "list": list(settings.tickers),
            "cost": settings.cost, "stake": settings.stake, "slots": settings.picks,
            "repo": settings.repo, "updated": f"{now:%Y-%m-%d %H:%M}"}
    # "<" is escaped so that no company name can end the script early.
    text = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    out = Path(root) / "docs"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(TEMPLATE.read_text().replace("__DATA__", text))
    (out / "symbols.json").write_text(json.dumps(sorted(stocks)) + "\n")
    (out / ".nojekyll").touch()  # tells GitHub to serve the page as it is
    return out / "index.html"
