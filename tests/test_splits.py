"""Prices must be the ones people really paid on the chosen date."""
from dataclasses import replace

import pandas as pd
import pytest
from conftest import DATE, NOW, FakeSource, add_split

from stockpredictor.run import predict, why_not
from stockpredictor.splits import in_terms_of, known_on


def test_reverse_split_is_undone(histories):
    """The AITX case: Yahoo shows $0.08, but $0.0008 was paid."""
    true = histories["T0"]
    yahoo = add_split(true, "2026-03-13", 0.01)
    assert yahoo.at[DATE, "Close"] == pytest.approx(true.at[DATE, "Close"] * 100)
    view = known_on(yahoo, DATE)
    assert view.at[DATE, "Close"] == pytest.approx(true.at[DATE, "Close"])
    assert view.at[DATE, "Volume"] == pytest.approx(true.at[DATE, "Volume"])
    assert view.index[-1] == DATE


def test_price_limits_use_the_real_price(settings):
    settings = replace(settings, min_price=0.001, max_price=0.10)
    days = pd.bdate_range("2025-11-03", "2025-12-22")
    flat = pd.DataFrame({"Open": 0.0008, "High": 0.0008, "Low": 0.0008, "Close": 0.0008,
                         "Volume": 1e9, "Split": 1.0}, index=days)
    later = pd.DataFrame(flat.iloc[-1:].to_numpy(), columns=flat.columns,
                         index=[pd.Timestamp("2026-03-13")])
    yahoo = add_split(pd.concat([flat, later]), "2026-03-13", 0.01)
    assert yahoo.at[DATE, "Close"] == pytest.approx(0.08)  # looks fine, but is not
    assert "outside the limits" in why_not(known_on(yahoo, DATE), DATE, settings)


def test_earlier_split_keeps_old_raw_prices(histories):
    true = histories["T0"]
    view = known_on(add_split(true, "2025-06-16", 0.01), DATE)
    old = pd.Timestamp("2025-06-02")
    assert view.at[old, "Raw"] == pytest.approx(true.at[old, "Close"])
    assert view.at[old, "Close"] == pytest.approx(true.at[old, "Close"] * 100)


def test_two_splits_together(histories):
    true = histories["T0"]
    yahoo = add_split(add_split(true, "2026-02-02", 0.01), "2026-06-01", 5.0)
    out = in_terms_of(yahoo, DATE)
    pd.testing.assert_series_equal(out["Close"], true["Close"], check_exact=False)


def test_last_reverse_split_hides_later_ones(histories, settings):
    cheap = histories["T2"] * [0.02, 0.02, 0.02, 0.02, 50, 1]  # about two cents once split
    h = {**histories, "T2": add_split(add_split(cheap, "2025-03-03", 0.02), "2026-03-13", 0.01)}
    table, _ = predict(FakeSource(h), settings, DATE, h)
    assert table.set_index("ticker").at["T2", "last_reverse_split"] == "1-for-50 on 2025-03-03"


def test_split_today_is_kept_while_the_day_is_open(histories, settings):
    """Yahoo adjusts old prices at the open, before today's close is final."""
    from stockpredictor.run import load
    day = pd.DataFrame({"Open": 2.0, "High": 2.0, "Low": 2.0, "Close": 2.0, "Volume": 5.0,
                        "Split": 1.0}, index=[pd.Timestamp("2026-12-23")])
    yahoo = add_split(pd.concat([histories["T0"], day]), "2026-12-23", 0.01)
    done, today = pd.Timestamp("2026-12-22"), NOW.tz_localize(None).normalize()
    got = load(FakeSource({"T0": yahoo}), settings, ["T0"], DATE, done, today)["T0"]
    assert pd.isna(got.at[today, "Close"])
    assert known_on(got, DATE).at[DATE, "Close"] == pytest.approx(histories["T0"].at[DATE, "Close"])
