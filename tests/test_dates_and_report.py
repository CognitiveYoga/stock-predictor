import json

import numpy as np
import pandas as pd
import pytest
from conftest import DATE, NOW, FakeSource, made_up

import predict as cli
from stockpredictor import dates, report
from stockpredictor.cache import CachedSource
from stockpredictor.run import run
from stockpredictor.sources import SourceBlocked

T = pd.Timestamp


@pytest.mark.parametrize("asked,used", [
    ("2025-12-25", "2025-12-24"), ("2025-12-22", "2025-12-22"),
    ("2025-12-28", "2025-12-26"), ("2026-07-04", "2026-07-02")])
def test_closed_days_step_back(asked, used):
    assert dates.choose_close(asked, NOW) == (T(used), False)


def test_future_date_uses_latest_finished_close():
    assert dates.choose_close("2026-12-25", NOW) == (T("2026-12-22"), True)
    after = T("2026-12-24 18:31", tz="UTC")  # 1:31pm in New York, after the early close
    assert dates.choose_close("2026-12-25", after) == (T("2026-12-24"), False)


def test_today_is_unfinished_until_after_the_bell():
    assert dates.last_finished(T("2026-12-23 21:00", tz="UTC")) == T("2026-12-22")
    assert dates.last_finished(T("2026-12-23 21:30", tz="UTC")) == T("2026-12-23")


@pytest.mark.parametrize("start,day,week,month,year", [
    ("2025-12-22", "2025-12-23", "2025-12-29", "2026-01-22", "2026-12-22"),
    ("2025-12-24", "2025-12-26", "2025-12-31", "2026-01-23", "2026-12-24")])
def test_horizons(start, day, week, month, year):
    assert [dates.target(T(start), h) for h in dates.HORIZONS] == [T(x) for x in (day, week, month, year)]


def test_pending_and_missing_are_told_apart(histories, settings):
    h = {t: x.copy() for t, x in histories.items()}
    h["T0"].loc["2025-12-29", ["Open", "High", "Low", "Close", "Volume"]] = np.nan
    name, table, info, actual = run(DATE, FakeSource(h), settings, T("2026-01-05 12:00", tz="UTC"))
    assert actual["T0"]["week"] == "no data" and isinstance(actual["T1"]["week"], float)
    assert actual["T0"]["month"] == actual["T0"]["year"] == "pending"
    text = report.write(name, table, info, actual, settings, settings.results_dir)
    assert "no data" in text and "pending" in text


def test_page_and_totals(histories, settings, tmp_path):
    name, table, info, actual = run(DATE, FakeSource(histories), settings, NOW)
    text = report.write(name, table, info, actual, settings, tmp_path)
    total = report.summary(table, actual, info, settings)
    nets = [actual[t]["trade"]["at_close"]["net"] for t in table["ticker"]]
    assert total["at_close"] == pytest.approx(np.mean(nets))
    assert total["at_close_money"] == pytest.approx(sum(nets) * 100)
    assert table["odds"].is_monotonic_decreasing and table["odds"].between(0, 1).all()
    for h in dates.HORIZONS:
        assert (table[f"{h}_low"] <= table[f"{h}_mid"]).all()
        assert (table[f"{h}_mid"] <= table[f"{h}_high"]).all()
    assert "T0 Inc†" in text and "Tests†" in text
    assert (tmp_path / "results" / f"{name}.png").stat().st_size > 10_000
    assert "What really happened" in (tmp_path / "RESULTS.md").read_text()


def test_picks_are_limited_but_all_eligible_are_counted(histories, settings):
    from dataclasses import replace
    s = replace(settings, picks=2)
    _, table, info, actual = run(DATE, FakeSource(histories), s, NOW)
    assert len(table) == 2 and len(info["eligible"]) == len(actual) == 4
    assert report.summary(table, actual, info, s)["all_count"] == 4


def test_thin_quiet_and_missing_stocks_are_left_out(histories, settings):
    h = {t: x.copy() for t, x in histories.items()}
    h["T1"]["Volume"] /= 10_000
    h["T2"].loc[DATE, "Volume"] = 0
    h["T3"].loc[DATE, ["Open", "High", "Low", "Close", "Volume"]] = np.nan
    info = run(DATE, FakeSource(h), settings, NOW)[2]
    assert info["eligible"] == ["T0"]
    assert "a day on average" in info["left_out"]["T1"]
    assert "did not trade" in info["left_out"]["T2"]
    assert "no price" in info["left_out"]["T3"]


def test_blocked_source_saves_nothing(settings, monkeypatch, tmp_path, capsys):
    class Blocked(FakeSource):
        def prices(self, *a):
            raise SourceBlocked("Yahoo is refusing requests right now (rate limit).")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "get_source", lambda s: Blocked({}))
    assert cli.main(["2025-12-22"]) == 2
    said = capsys.readouterr().err
    assert "No prices were invented" in said and "colab.ipynb" in said
    assert not (tmp_path / "RESULTS.md").exists()


def test_all_empty_counts_as_blocked(settings, histories):
    empty = {t: h.iloc[:0] for t, h in histories.items()}
    with pytest.raises(SourceBlocked):
        run(DATE, FakeSource(empty), settings, NOW)


def test_cache_asks_once_per_finished_close(tmp_path, histories):
    calls = []

    class Counting(FakeSource):
        def prices(self, ticker, start, end):
            calls.append(ticker)
            return super().prices(ticker, start, end)
    args = ("T0", T("2023-01-03"), T("2026-12-22"))
    first = CachedSource(Counting(histories), tmp_path, "2026-12-21").prices(*args)
    again = CachedSource(Counting(histories), tmp_path, "2026-12-21").prices(*args)
    assert len(calls) == 1
    pd.testing.assert_frame_equal(first, again, check_freq=False)
    CachedSource(Counting(histories), tmp_path, "2026-12-22").prices(*args)
    assert len(calls) == 2


def test_bad_date_is_refused():
    for bad in ("12/25/2025", "2025-02-30", "x"):
        with pytest.raises(SystemExit):
            cli.main([bad])


def test_notebook_is_valid():
    from pathlib import Path
    book = json.loads((Path(cli.__file__).parent / "colab.ipynb").read_text())
    assert "predict.py" in "".join("".join(c["source"]) for c in book["cells"])


def test_tags_do_not_overwrite_predictions(histories, settings):
    _, table, _, _ = run(DATE, FakeSource(histories), settings, NOW)
    assert not [c for c in table.columns if c.endswith(".1")], "two columns share a name"
    year = histories["T0"].loc["2024-12-22":DATE]
    row = table.set_index("ticker").loc["T0"]
    assert row["low_52_weeks"] == pytest.approx(year["Low"].min())
    assert row["high_52_weeks"] == pytest.approx(year["High"].max())
