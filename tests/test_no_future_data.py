"""Nothing after the chosen date may change a prediction."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import DATE, NOW, FakeSource, add_split

from stockpredictor.dates import HORIZONS
from stockpredictor.features import training_table
from stockpredictor.model import Model, split_by_time
from stockpredictor.run import run
from stockpredictor.splits import known_on

PRICES = ["Open", "High", "Low", "Close", "Volume"]


@pytest.fixture(scope="module")
def saved(histories, tmp_path_factory):
    from stockpredictor.settings import Settings
    s = Settings(tickers=tuple(histories), years_of_history=3,
                 results_dir=str(tmp_path_factory.mktemp("honest")))
    return run(DATE, FakeSource(histories), s, NOW)


def same(a, b):
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-9)


def test_nonsense_after_the_date_changes_nothing(histories, saved, settings):
    rng = np.random.default_rng(99)
    ruined = {}
    for t, h in histories.items():
        h = h.copy()
        after = h.index > DATE
        h.loc[after, PRICES] = rng.uniform(1e-6, 1e6, (after.sum(), len(PRICES)))
        ruined[t] = h
    _, table, info, actual = run(DATE, FakeSource(ruined), settings, NOW)
    pd.testing.assert_frame_equal(table, saved[1], check_exact=True)
    assert info["checks"] == saved[2]["checks"]
    assert actual != saved[3], "the nonsense should have reached the comparison"


def test_removing_the_future_changes_nothing(histories, saved, settings):
    cut = {t: h.loc[:DATE] for t, h in histories.items()}
    _, table, _, _ = run(DATE, FakeSource(cut), settings, NOW)
    pd.testing.assert_frame_equal(table, saved[1], check_exact=True)


def test_the_past_does_matter(histories, saved, settings):
    """Guards the two tests above: a change they should notice is noticed."""
    changed = {t: h.copy() for t, h in histories.items()}
    changed["T0"].loc[DATE, "Close"] *= 1.3
    _, table, _, _ = run(DATE, FakeSource(changed), settings, NOW)
    assert not table.equals(saved[1])


def test_every_training_answer_was_known(histories, settings):
    views = {t: known_on(h, DATE) for t, h in histories.items()}
    table = training_table(views, settings)
    assert table["date"].max() <= DATE
    for h in HORIZONS:
        known = table[table[f"{h}_move"].notna()]
        assert len(known) > 300
        assert known[f"{h}_end"].max() <= DATE
    year = table[table["year_move"].notna()]
    assert year["date"].max() <= DATE - pd.DateOffset(years=1) + pd.Timedelta(days=4)
    assert table[table["doubled"].notna()]["day_end"].max() <= DATE


def test_model_refuses_a_late_answer(histories, settings):
    table = training_table({t: known_on(h, DATE) for t, h in histories.items()}, settings)
    with pytest.raises(AssertionError, match="later than the chosen date"):
        Model(settings, DATE - pd.Timedelta(days=30)).fit(table)


def test_held_back_check_does_not_overlap(histories, settings):
    table = training_table({t: known_on(h, DATE) for t, h in histories.items()}, settings)
    for h in HORIZONS:
        old, new = split_by_time(table[table[f"{h}_move"].notna()], f"{h}_end")
        assert old[f"{h}_end"].max() < new["date"].min()


@pytest.mark.parametrize("day,ratio", [("2026-03-13", 0.01), ("2026-03-13", 4.0),
                                       ("2025-12-23", 0.01), ("2026-12-22", 0.1)])
def test_a_later_split_changes_nothing(histories, saved, settings, day, ratio):
    split = {**histories, "T1": add_split(histories["T1"], day, ratio)}
    _, table, info, actual = run(DATE, FakeSource(split), settings, NOW)
    same(table, saved[1])
    assert info["eligible"] == saved[2]["eligible"]
    assert actual["T1"]["trade"]["at_close"]["net"] == pytest.approx(
        saved[3]["T1"]["trade"]["at_close"]["net"])
    for h in HORIZONS:
        assert actual["T1"][h] == pytest.approx(saved[3]["T1"][h])


def test_saved_predictions_are_never_changed(histories, settings):
    before_close = pd.Timestamp("2025-12-22 22:00", tz="UTC")
    name, first, _, actual = run(DATE, FakeSource(histories), settings, before_close)
    assert actual["T0"]["day"] == "pending"
    file = f"{settings.results_dir}/{name}.csv"
    text = open(file).read()
    altered = {t: h * [1.1, 1.1, 1.1, 1.1, 1, 1] for t, h in histories.items()}
    _, second, _, actual = run(DATE, FakeSource(altered), replace(settings, seed=1), NOW)
    assert open(file).read() == text
    pd.testing.assert_frame_equal(first, second)
    assert isinstance(actual["T0"]["year"], float)
