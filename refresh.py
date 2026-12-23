"""Keeps the website current.

python refresh.py          after each close: a new live prediction and any results
python refresh.py F AAPL   add stocks, with their past tests and a live prediction
"""
import argparse
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stockpredictor import dates, prices, report, site
from stockpredictor.cache import CachedSource
from stockpredictor.run import NoneQualify, run
from stockpredictor.settings import Settings
from stockpredictor.sources import SourceBlocked, get_source

SYMBOL = re.compile(r"[A-Z]{1,5}(-[A-Z]{1,2})?")  # US symbols only


def symbols(text):
    """The valid symbols in a piece of text. Yahoo writes BRK.B as BRK-B."""
    words = text.upper().replace(".", "-").replace(",", " ").split()
    return list(dict.fromkeys(w for w in words if SYMBOL.fullmatch(w)))[:10]


def infos(folder):
    return [json.loads(f.read_text()) for f in sorted(Path(folder).glob("*.json"))]


def unfinished(info):
    return '"pending"' in json.dumps(info.get("actual", "pending"))


def due(have, latest):
    """Dates to run: saved ones still waiting for results, then the newest close."""
    waiting = [i["asked"] for i in have if unfinished(i) and not i["early"]]
    if all(i["close_date"] != f"{latest:%Y-%m-%d}" for i in have):
        waiting.append(f"{latest:%Y-%m-%d}")
    return sorted(set(waiting))


def refresh_list(source, settings, now, root):
    for asked in due(infos(settings.results_dir), dates.last_finished(now)):
        try:
            report.write(*run(asked, source, settings, now), settings, root)
            print(f"{asked}: list of {len(settings.tickers)} done")
        except NoneQualify as error:
            print(error)
    for ticker in settings.tickers:
        prices.save(source, settings, ticker, now)


def refresh_stock(source, settings, ticker, now):
    """One typed-in stock. Returns what to tell the person who asked for it."""
    folder = Path(settings.results_dir) / "added" / ticker
    own = replace(settings, only=ticker, results_dir=str(folder))
    old = prices.folder(settings) / f"{ticker}.json"
    missed = json.loads(old.read_text())["missed"] if old.exists() else {}
    have = infos(folder)
    todo = due(have, dates.last_finished(now))
    if not have:  # new: the past tests that the list has had
        todo = sorted({i["asked"] for i in infos(settings.results_dir)
                       if i["after_the_fact"] and i["close_date"] not in missed} | set(todo))
    if not prices.save(source, settings, ticker, now, missed):
        return f"{source.name} has no US prices for {ticker}, so it was not added."
    for asked in todo:
        try:
            name, _, info, actual = run(asked, source, own, now)
        except NoneQualify as error:
            day, _ = dates.choose_close(pd.Timestamp(asked), now)
            missed[f"{day:%Y-%m-%d}"] = error.left_out[ticker]
            continue
        info["actual"] = actual
        (folder / f"{name}.json").write_text(json.dumps(info, indent=1) + "\n")
    prices.save(source, settings, ticker, now, missed)
    notes = "".join(f" No prediction for {d}: {why}." for d, why in sorted(missed.items()))
    return f"{ticker} is ready, with {len(infos(folder))} predictions.{notes}"


def main(argv=None, source=None, settings=None, now=None, root="."):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("symbols", nargs="*")
    p.add_argument("--requests", help="file with one request a line: a number, then symbols")
    p.add_argument("--replies", default="replies", help="folder for the answers to them")
    a = p.parse_args(argv)
    settings = settings or Settings()
    now = now or pd.Timestamp.now(tz="UTC")
    source = source or CachedSource(get_source(settings), settings.cache_dir,
                                    dates.last_finished(now).date())
    asked = {}
    if a.requests:
        for line in Path(a.requests).read_text().splitlines():
            number, _, text = line.partition(" ")
            asked[int(number)] = symbols(text)
    wanted = list(dict.fromkeys(symbols(" ".join(a.symbols)) + sum(asked.values(), [])))
    everyone = not (a.symbols or asked)
    answers, code = {}, 0
    try:
        if everyone:
            refresh_list(source, settings, now, root)
            added = Path(settings.results_dir) / "added"
            wanted = sorted(f.name for f in added.glob("*")) if added.exists() else []
        for ticker in wanted:
            if ticker in settings.tickers:
                answers[ticker] = f"{ticker} is already on the website."
                continue
            try:
                answers[ticker] = refresh_stock(source, settings, ticker, now)
            except ValueError as error:
                answers[ticker] = f"{ticker} could not be predicted: {error}."
            print(answers[ticker])
    except SourceBlocked as error:
        print(f"STOPPED: {error} No prices were invented.", file=sys.stderr)
        code = 2
        for ticker in wanted:
            answers.setdefault(ticker, f"{ticker} was not run: {error} Try again later.")
    site.build(settings, root)
    if asked:
        Path(a.replies).mkdir(exist_ok=True)
        for number, names in asked.items():
            text = "\n".join(answers[t] for t in names) or \
                "That is not a US stock symbol. Use a title like: Run F"
            (Path(a.replies) / f"{number}.txt").write_text(text + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
