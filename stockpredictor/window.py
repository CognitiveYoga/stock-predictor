"""Builds the symbol finder's window: symbols/finder.html, one file that opens by itself."""
import json
from pathlib import Path

from . import symbols
from .finder import EXPERT, FULL, verdict

TEMPLATE = Path(__file__).with_name("finder.html")
SHOWN = list(dict.fromkeys(["id", "ticker", "themes", "foreign_share", "level", "price_date",
                            "left_out", "solid", "complete", "expert", "ai_odds", "ai_rating",
                            "score", "days_traded", "revenue", "cash", *FULL]))


def build(settings):
    table = symbols.read(settings)
    folder = Path(settings.find_folder)
    stocks = json.loads(table.reindex(columns=SHOWN).to_json(orient="records", double_precision=6))
    news = symbols.news(settings)
    for stock in stocks:
        stock["news"] = news.get(stock["id"], [])
    check = json.loads((folder / "ai_check.json").read_text())
    data = {"stocks": stocks, "date": str(table["date"].iloc[0]),
            "check": check, "verdict": verdict(check), "expert": EXPERT,
            "ai_weight": settings.find_ai_weight, "days": settings.find_days}
    # "<" is escaped so that no company name or headline can end the script early.
    text = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    out = folder / "finder.html"
    out.write_text(TEMPLATE.read_text().replace("__DATA__", text))
    return out
