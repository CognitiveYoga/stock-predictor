"""Builds the website: one page, docs/index.html, from everything in results/."""
import json
from pathlib import Path

import pandas as pd

from . import dates
from .report import LABEL, summary

TEMPLATE = Path(__file__).with_name("site.html")


def read_run(file, settings):
    info = json.loads(file.read_text())
    table = pd.read_csv(file.with_suffix(".csv"), keep_default_na=False, na_values=[""])
    actual, close = info["actual"], pd.Timestamp(info["close_date"])
    stocks = json.loads(table.to_json(orient="records", double_precision=15))
    for stock in stocks:
        stock["actual"] = actual[stock["ticker"]]
    made = pd.Timestamp(info["made_at"]).tz_convert(dates.NEW_YORK)
    return {
        **{k: info[k] for k in ("asked", "close_date", "early", "after_the_fact", "source",
                                "left_out", "checks")},
        "name": file.stem, "made_at": f"{made:%Y-%m-%d %H:%M}",
        "targets": {h: f"{dates.target(close, h):%Y-%m-%d}" for h in LABEL},
        "total": summary(table, actual, info, settings), "stocks": stocks,
    }


def build(settings, root="."):
    runs = [read_run(f, settings) for f in sorted(Path(settings.results_dir).glob("*.json"))]
    data = {"runs": runs, "cost": settings.cost, "stake": settings.stake,
            "width": settings.range_width}
    # "<" is escaped so that no company name can end the script early.
    text = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    out = Path(root) / "docs"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(TEMPLATE.read_text().replace("__DATA__", text))
    (out / ".nojekyll").touch()  # tells GitHub to serve the page as it is
    return out / "index.html"
