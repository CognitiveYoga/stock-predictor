import pytest
from conftest import DATE, NOW, FakeSource, add_split

from stockpredictor.run import run
from stockpredictor.trade import trade


def day(open_, high, close, volume=1000.0):
    return {"Open": open_, "High": high, "Low": min(open_, close), "Close": close, "Volume": volume}


def test_target_hit_sells_at_double_even_if_it_falls_back():
    r = trade(0.01, day(0.011, 0.025, 0.005), 0.03)["at_close"]
    assert r == {"hit": True, "net": pytest.approx(0.97)}


def test_exactly_double_counts():
    assert trade(0.01, day(0.01, 0.02, 0.01), 0.03)["at_close"]["hit"]


def test_target_missed_sells_at_the_close():
    r = trade(0.01, day(0.011, 0.0199, 0.012), 0.03)["at_close"]
    assert r == {"hit": False, "net": pytest.approx(0.17)}


def test_loss_includes_cost():
    assert trade(0.01, day(0.01, 0.01, 0.008), 0.03)["at_close"]["net"] == pytest.approx(-0.23)


def test_cost_is_adjustable():
    assert trade(0.01, day(0.01, 0.01, 0.01), 0.10)["at_close"]["net"] == pytest.approx(-0.10)


def test_buying_at_the_open_uses_its_own_target():
    r = trade(0.01, day(0.015, 0.024, 0.018), 0.03)
    assert r["at_close"]["hit"] and not r["at_open"]["hit"]
    assert r["at_open"]["net"] == pytest.approx(0.2 - 0.03)
    assert trade(0.01, day(0.012, 0.024, 0.018), 0.03)["at_open"]["hit"]


def test_no_trading_is_flat_minus_cost():
    r = trade(0.01, day(0.01, 0.05, 0.05, volume=0.0), 0.03)
    assert not r["traded"] and r["at_close"] == {"hit": False, "net": -0.03} == r["at_open"]


def test_missing_prices_give_no_result():
    assert trade(0.01, None, 0.03) is None
    assert trade(0.01, day(float("nan"), 0.02, 0.01), 0.03) is None


@pytest.mark.parametrize("ratio", [0.01, 2.0])
def test_overnight_split_is_not_a_profit(histories, settings, ratio):
    h = histories["T3"].copy()
    h.loc["2025-12-23", ["Open", "High", "Low", "Close"]] = h.at[DATE, "Close"]
    split = {**histories, "T3": add_split(h, "2025-12-23", ratio)}
    actual = run(DATE, FakeSource(split), settings, NOW)[3]
    assert actual["T3"]["trade"]["at_close"] == {"hit": False, "net": pytest.approx(-0.03)}
