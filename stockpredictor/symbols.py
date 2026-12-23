"""The symbol database: symbols/symbols.db (SQLite), and the same rows as symbols.csv.

A symbol gets its ID the first time it is seen and keeps it for good.
"""
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

ABOUT = ["name", "exchange", "sector", "industry", "themes", "foreign_share"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL UNIQUE, first_seen TEXT NOT NULL,
    name TEXT, exchange TEXT, sector TEXT, industry TEXT, themes TEXT, foreign_share INTEGER);
CREATE TABLE IF NOT EXISTS news (
    symbol_id INTEGER NOT NULL REFERENCES symbols(id), date TEXT, title TEXT, publisher TEXT,
    UNIQUE (symbol_id, date, title));
"""


def database(settings):
    return Path(settings.find_folder) / "symbols.db"


def save(table, news, settings, date):
    """One row a symbol for this date. Saving a date again replaces that date only."""
    file, day = database(settings), f"{date:%Y-%m-%d}"
    file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(file)) as db, db:
        db.executescript(SCHEMA)
        known = {ticker for ticker, in db.execute("SELECT ticker FROM symbols")}
        for row in table.to_dict("records"):
            if row["ticker"] not in known:
                db.execute("INSERT INTO symbols (ticker, first_seen) VALUES (?, ?)",
                           (row["ticker"], day))
            values = [None if pd.isna(row.get(c)) else row[c] for c in ABOUT]
            db.execute(f"UPDATE symbols SET {', '.join(c + ' = ?' for c in ABOUT)} "
                       "WHERE ticker = ?", (*values, row["ticker"]))
        ids = dict(db.execute("SELECT ticker, id FROM symbols"))
        for ticker, stories in news.items():
            db.executemany("INSERT OR IGNORE INTO news VALUES (?, ?, ?, ?)",
                           [(ids[ticker], *story) for story in stories])
        values = table.drop(columns=["ticker", *ABOUT]).copy()
        values.insert(0, "symbol_id", table["ticker"].map(ids))
        values.insert(1, "date", day)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'daily'").fetchone():
            db.execute("DELETE FROM daily WHERE date = ?", (day,))
        values.to_sql("daily", db, if_exists="append", index=False)
    everything = read(settings)
    everything.to_csv(file.with_suffix(".csv"), index=False, float_format="%.6g")
    return everything


def read(settings):
    """The newest saved date: one row a symbol, with its ID first."""
    with closing(sqlite3.connect(database(settings))) as db:
        table = pd.read_sql("SELECT * FROM symbols JOIN daily ON symbols.id = daily.symbol_id "
                            "WHERE date = (SELECT MAX(date) FROM daily) ORDER BY id", db)
    return table.drop(columns="symbol_id")


def news(settings, each=3):
    """The newest stories: {symbol ID: [[date, title, publisher], ...]}."""
    found = {}
    with closing(sqlite3.connect(database(settings))) as db:
        for owner, *story in db.execute(
                "SELECT symbol_id, date, title, publisher FROM news ORDER BY date DESC, title"):
            if len(found.setdefault(owner, [])) < each:
                found[owner].append(story)
    return found
