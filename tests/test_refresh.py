"""Typed-in stocks and the daily refresh."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import DATE, NOW, FakeSource, add_split, made_up

import refresh
from stockpredictor import prices
from stockpredictor.run import run
from stockpredictor.sources.base import PRICE_COLUMNS

PRICE = ["Open", "High", "Low", "Close"]


class Source(FakeSource):
    def prices(self, ticker, start, end):
        if ticker not in self.histories:
            return pd.DataFrame(columns=PRICE_COLUMNS, index=pd.DatetimeIndex([]), dtype=float)
        return super().prices(ticker, start, end)


@pytest.fixture(scope="module")
def many(histories):
    dear = made_up(9)
    dear[PRICE] *= 1000  # about $20, far over the list's limit
    return {**histories, "BIG": dear}


def typed(settings, tmp_path, name="own"):
    return replace(settings, only="BIG", results_dir=str(tmp_path / name))


def files(settings):
    return {str(f): f.read_bytes() for f in Path(settings.results_dir).rglob("*.csv")}


def test_a_typed_stock_is_predicted_at_any_price(many, settings, tmp_path):
    _, table, info, actual = run(DATE, Source(many), typed(settings, tmp_path), NOW)
    assert list(table["ticker"]) == ["BIG"] and info["left_out"] == {}
    assert table["close"][0] == pytest.approx(many["BIG"].at[DATE, "Close"])
    assert table["day_low"][0] < table["close"][0] < table["day_high"][0] * 1.5
    assert isinstance(actual["BIG"]["year"], float)


def test_a_typed_stock_never_sees_the_future(many, settings, tmp_path):
    changed = {}
    for ticker, history in many.items():
        changed[ticker] = history.copy()
        late = changed[ticker].index > DATE
        changed[ticker].loc[late, PRICE] = np.random.default_rng(1).uniform(1, 99, (late.sum(), 4))
    a = run(DATE, Source(many), typed(settings, tmp_path, "a"), NOW)[1]
    b = run(DATE, Source(changed), typed(settings, tmp_path, "b"), NOW)[1]
    pd.testing.assert_frame_equal(a, b)


def test_add_then_daily_refresh(many, settings, tmp_path):
    source = Source(many)
    go = lambda args, now: refresh.main(args, source, settings, now, tmp_path)
    run(DATE, source, settings, NOW)
    first = pd.Timestamp("2026-12-22 17:00", tz="UTC")  # newest finished close: Dec 21
    assert go([], first) == 0
    assert go(["BIG"], first) == 0
    own = Path(settings.results_dir) / "added" / "BIG"
    assert sorted(f.stem for f in own.glob("*.csv")) == ["2025-12-22", "2026-12-21"]
    read = lambda f: json.loads(f.read_text())["actual"]["BIG"]["trade"]
    assert read(own / "2026-12-21.json") == "pending"
    before = files(settings)
    assert go([], NOW) == 0  # a day later: results come in, and a new prediction
    after = files(settings)
    assert {k: after[k] for k in before} == before
    assert isinstance(read(own / "2026-12-21.json"), dict)
    assert (own / "2026-12-22.csv").exists()
    assert (Path(settings.results_dir) / "2026-12-22.csv").exists()
    assert go([], NOW) == 0 and files(settings) == after  # nothing new to do


def test_requests_get_an_answer(many, settings, tmp_path):
    source = Source(many)
    run(DATE, source, settings, NOW)
    asked = tmp_path / "requests.txt"
    asked.write_text("7 BIG\n8 GONE\n9 $(rm -rf x) ../../etc\n10 T0\n")
    replies = tmp_path / "replies"
    assert refresh.main(["--requests", str(asked), "--replies", str(replies)],
                        source, settings, NOW, tmp_path) == 0
    text = {f.stem: f.read_text() for f in replies.glob("*.txt")}
    assert text["7"].startswith("BIG is ready, with 2 predictions")
    assert "no US prices for GONE" in text["8"]
    assert not (Path(settings.results_dir) / "added" / "GONE").exists()
    assert "Yahoo" not in text["9"] and "rm" not in text["9"]


@pytest.mark.parametrize("text, found", [
    ("f, aapl", ["F", "AAPL"]), ("BRK.B", ["BRK-B"]), ("F F", ["F"]),
    ("TOOLONG 123 BTC-USD ../x <b> ;ls", []), ("", [])])
def test_symbols(text, found):
    assert refresh.symbols(text) == found


def test_chart_prices_keep_the_split(many, settings):
    source = Source({"T0": add_split(many["T0"], "2026-11-02", 0.01)})
    assert prices.save(source, settings, "T0", NOW)
    assert prices.read(settings)["T0"]["splits"] == [["2026-11-02", 0.01]]


def test_list_stocks_are_predicted_at_any_price(histories, settings):
    tiny = histories["T0"].copy()
    tiny[PRICE] /= 100  # about $0.0002
    tiny["Volume"] *= 100  # still over the trading limit
    table = run(DATE, Source({**histories, "T0": tiny}), settings, NOW)[1]
    assert set(table["ticker"]) == {"T0", "T1", "T2", "T3"}
    assert table.set_index("ticker").at["T0", "close"] < 0.001


def test_doublings_are_counted_from_the_close_before(settings):
    class HoldsMore(Source):  # as the cache can
        def prices(self, ticker, start, end):
            return self.histories[ticker].loc[:end]
    flat = made_up(3)
    flat[PRICE] = 0.02
    days = flat.index
    flat.loc[days[10], "High"] = 0.09  # before the years that count
    flat.loc[days[410], "High"] = 0.04  # exactly double
    flat.loc[days[420], "High"] = 0.0399
    flat.loc[days[430], ["High", "Volume"]] = [0.09, 0]  # nobody traded
    flat = add_split(flat, days[440], 0.01)  # a split is not a doubling
    assert prices.save(HoldsMore({"T0": flat}), settings, "T0", NOW)
    saved = prices.read(settings)["T0"]
    assert saved["doublings"] == 1
    assert saved["market_cap"] == pytest.approx(1e9 * flat["Close"].iloc[-1])
