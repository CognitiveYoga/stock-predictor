"""The symbol finder: ratios, both ratings, the database and the filters."""
import json
import sqlite3
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import NOW, FakeSource, add_split, made_up

import find
from stockpredictor import finder, symbols
from stockpredictor.splits import known_on

DATE = pd.Timestamp("2026-12-22")
BOOKS = {
    "quarterlyTotalAssets": 1000, "quarterlyTotalLiabilitiesNetMinorityInterest": 400,
    "quarterlyCurrentAssets": 600, "quarterlyCurrentLiabilities": 300,
    "quarterlyRetainedEarnings": -500, "trailingEBIT": -100, "trailingNetIncome": -120,
    "quarterlyCashCashEquivalentsAndShortTermInvestments": 60, "trailingOperatingCashFlow": -120,
    "trailingOperatingRevenue": 500,
}


def books(shares=1e9, before=8e8, currency="USD", **changes):
    out = {k: [["2026-09-30", float(v), currency]] for k, v in {**BOOKS, **changes}.items()}
    out["quarterlyOrdinarySharesNumber"] = [["2025-09-30", before, currency],
                                            ["2026-09-30", shares, currency]]
    out["annualOperatingRevenue"] = [["2024-12-31", 400.0, currency], ["2025-12-31", 500.0, currency]]
    return out


def ratios(history, accounts, rate=lambda c: 1.0):
    return finder.ratios(accounts, known_on(history, DATE), DATE, rate)


def test_ratios(histories):
    r = ratios(histories["T0"], books())
    assert r["current_ratio"] == 2 and r["liabilities_to_assets"] == 0.4
    assert r["return_on_assets"] == -0.12 and r["runway_months"] == 6
    assert r["share_growth"] == pytest.approx(0.25)
    assert r["revenue_growth"] == pytest.approx(0.25)
    assert r["altman_z"] == pytest.approx(
        (6.56 * 300 + 3.26 * -500 + 6.72 * -100) / 1000 + 1.05 * 600 / 400)
    cap = 1e9 * histories["T0"].loc[DATE, "Close"]
    assert r["market_cap"] == pytest.approx(cap)
    assert r["price_to_book"] == pytest.approx(cap / 600)
    assert r["price_to_sales"] == pytest.approx(cap / 500)


def test_foreign_accounts_are_turned_into_dollars(histories):
    home, away = (ratios(histories["T0"], books(currency=c), {"USD": 1.0, "AUD": 0.5}.get)
                  for c in ("USD", "AUD"))
    assert away["price_to_sales"] == pytest.approx(2 * home["price_to_sales"])
    assert away["current_ratio"] == home["current_ratio"]
    assert ratios(histories["T0"], books(currency="XXX"), lambda c: None)["price_to_sales"] is None


def test_unknown_values_stay_unknown(histories):
    r = ratios(histories["T0"], {})
    assert all(r[k] is None for k in finder.EXPERT)
    assert finder.expert(r) == 0


def test_a_reverse_split_is_not_mistaken_for_fewer_shares(histories):
    plain = ratios(histories["T0"], books())
    split = add_split(histories["T0"], "2026-11-02", 0.01)  # after the last report
    r = ratios(split, books())
    assert r["market_cap"] == pytest.approx(plain["market_cap"])
    assert r["share_growth"] == pytest.approx(0.25)
    # A split between the two reports: 800 million old shares are 8 million new ones.
    r = ratios(add_split(histories["T0"], "2026-03-02", 0.01), books(shares=1e7))
    assert r["share_growth"] == pytest.approx(0.25)


def test_later_reports_are_not_used(histories):
    accounts = books()
    accounts["quarterlyTotalAssets"].append(["2026-12-31", 1.0, "USD"])
    assert ratios(histories["T0"], accounts)["last_report"] == "2026-09-30"


def test_expert_points():
    good = dict(current_ratio=2, liabilities_to_assets=0.2, altman_z=3, return_on_assets=0.1,
                runway_months=120, share_growth=0, price_to_book=1, price_to_sales=0.5,
                revenue_growth=0.5)
    assert finder.expert(good) == 100
    assert finder.expert({**good, "price_to_book": -1}) == pytest.approx(100 * 8 / 9)
    assert finder.expert({**good, "current_ratio": 1.2}) == pytest.approx(100 * 8.5 / 9)


def test_ai_answers_look_ahead_only_as_far_as_they_should():
    view = known_on(made_up(3), DATE)
    a = finder.answers(view, 21)
    assert a["hit"].iloc[-21:].isna().all() and a["hit"].iloc[:-21].notna().all()
    i = 100
    later = view["High"].iloc[i + 1:i + 22].max()
    assert a["hit"].iloc[i] == float(later >= 2 * view["Close"].iloc[i])
    assert a["end"].iloc[i] == view.index[i + 21]


@pytest.fixture(scope="module")
def early(histories):
    return pd.Timestamp("2025-12-22")


def test_ai_never_sees_the_future(histories, settings, early):
    spoiled = {}
    for ticker, history in histories.items():
        spoiled[ticker] = history.copy()
        spoiled[ticker].loc[spoiled[ticker].index > early, ["Open", "High", "Low", "Close"]] = 9e9
    odds = [finder.ai_odds({t: known_on(h, early) for t, h in group.items()}, settings)
            for group in (histories, spoiled)]
    pd.testing.assert_series_equal(odds[0][0], odds[1][0])
    assert odds[0][1] == odds[1][1]


class Source(FakeSource):
    def financials(self, ticker):
        return {} if ticker == "T3" else books()

    def about(self, ticker):
        return {"name": "Robot AI" if ticker == "T1" else ticker + " Inc", "exchange": "OTC",
                "sector": "Energy" if ticker == "T2" else "Technology", "industry": "Tests",
                "news": [["2026-12-01", "Old </script> | story", "Wire"]]}


@pytest.fixture
def found(histories, settings, tmp_path):
    dear = made_up(9)
    dear[["Open", "High", "Low", "Close"]] *= 1000
    names = tmp_path / "list.csv"
    names.write_text("ticker\n" + "\n".join([*histories, "DEAR"]) + "\n")
    s = replace(settings, find_list=str(names), find_folder=str(tmp_path / "symbols"))
    source = Source({**histories, "DEAR": dear})
    go = lambda *words: find.main(list(words), source, s, NOW, tmp_path)
    assert go("--collect") == 0
    return s, go, tmp_path


def test_collect_saves_everything_once(found):
    s, go, root = found
    first = symbols.read(s)
    assert list(first["id"]) == [1, 2, 3, 4, 5]
    why = dict(zip(first["ticker"], first["left_out"]))
    assert why["DEAR"] == "over a dime" and why["T3"].startswith("missing market_cap")
    assert set(first[first["solid"] == 1]["ticker"]) == {"T0", "T1", "T2"}
    names = root / "list.csv"  # a new symbol goes first, but the old IDs must not move
    names.write_text(names.read_text().replace("ticker\n", "ticker\nNEW\n"))
    s_source = Source({**{t: made_up(i) for i, t in enumerate(["T0", "T1", "T2", "T3", "NEW"])},
                       "DEAR": made_up(9)})
    assert find.main(["--collect"], s_source, s, NOW, root) == 0
    again = symbols.read(s)
    assert dict(zip(first["ticker"], first["id"])).items() <= \
        dict(zip(again["ticker"], again["id"])).items()
    assert list(again["id"]) == [1, 2, 3, 4, 5, 6]
    with sqlite3.connect(symbols.database(s)) as db:
        assert db.execute("SELECT COUNT(*) FROM daily").fetchone() == (6,)
        assert db.execute("SELECT COUNT(*) FROM news").fetchone() == (6,)
    assert "The 10" in (root / "SYMBOLS.md").read_text()


def test_the_window_holds_every_symbol_safely(found):
    s, _, root = found
    page = (root / "symbols" / "finder.html").read_text()
    data = page.split('type="application/json">')[1].split("</script>")[0]
    data = json.loads(data)
    assert [x["ticker"] for x in data["stocks"]] == list(symbols.read(s)["ticker"])
    assert data["stocks"][0]["news"] == [["2026-12-01", "Old </script> | story", "Wire"]]
    assert "__DATA__" not in page


def test_filters(found, capsys):
    s, go, _ = found
    table = symbols.read(s)
    assert list(finder.pick(table, theme="ai")["ticker"]) == ["T1"]
    assert list(finder.pick(table, theme="energy")["ticker"]) == ["T2"]
    assert len(finder.pick(table, count=2)) == 2
    capsys.readouterr()
    assert go("--max-price", "0.000001") == 0
    assert "No solid symbol" in capsys.readouterr().out


def test_nothing_is_saved_when_the_source_has_no_prices(settings, tmp_path, histories, capsys):
    names = tmp_path / "list.csv"
    names.write_text("ticker\nT0\n")
    s = replace(settings, find_list=str(names), find_folder=str(tmp_path / "symbols"))
    empty = histories["T0"].iloc[:0]
    assert find.main(["--collect"], Source({"T0": empty}), s, NOW, tmp_path) == 2
    assert not symbols.database(s).exists() and "STOPPED" in capsys.readouterr().err


def test_a_word_containing_ai_is_not_the_ai_market():
    assert finder.themes({"name": "Air Maintenance"}) == ""
    assert finder.themes({"name": "Ledjr AI, Inc."}) == "AI"
    assert np.all([finder.level(p) == n for p, n in
                   ((0.01, "penny"), (0.05, "nickel"), (0.1, "dime"), (0.2, "over a dime"))])


@pytest.mark.parametrize("gap, kept", [(1, True), (4, False)])
def test_a_gap_in_prices_uses_the_newest_real_close(settings, tmp_path, histories, gap, kept):
    gappy = histories["T0"].copy()
    gappy.loc[gappy.index[-gap:], ["Open", "High", "Low", "Close", "Volume"]] = np.nan
    names = tmp_path / "list.csv"
    names.write_text("ticker\nT0\n")
    s = replace(settings, find_list=str(names))
    now = pd.Timestamp("2026-12-22 22:00", tz="UTC")
    if not kept:
        with pytest.raises(find.SourceBlocked):
            find.collect(Source({"T0": gappy}), s, now)
        return
    row = find.collect(Source({"T0": gappy}), s, now)[0].iloc[0]
    assert row["price_date"] == "2026-12-21"
    assert row["price"] == pytest.approx(histories["T0"].loc["2026-12-21", "Close"])


def test_bankrupt_or_impossible_companies_are_left_out(settings):
    row = {**dict.fromkeys(finder.CORE, 1.0), "ticker": "GOOD", "price": 0.01,
           "last_report": "2026-09-30", "dollars_a_day": 5e4, "market_cap": 1e6}
    assert finder.why_not(row, settings, DATE) is None
    assert finder.why_not({**row, "ticker": "GOODQ"}, settings, DATE) == "in bankruptcy"
    assert "looks wrong" in finder.why_not({**row, "market_cap": 1e3}, settings, DATE)
