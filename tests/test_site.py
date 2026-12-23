import json
import re

import pytest
from conftest import DATE, NOW, FakeSource

from stockpredictor import prices, report, site
from stockpredictor.run import run


def test_site_holds_every_run_and_escapes_names(histories, settings, tmp_path):
    class Odd(FakeSource):
        def facts(self, ticker):
            return {**super().facts(ticker), "name": "</script><script>alert(1)</script>"}
    source = Odd(histories)
    result = run(DATE, source, settings, NOW)
    report.write(*result, settings, tmp_path)
    assert prices.save(source, settings, "T0", NOW)
    page = site.build(settings, tmp_path).read_text()
    assert page.count("</script>") == 2 and "__DATA__" not in page
    data = json.loads(re.search(r'application/json">(.*?)</script>', page, re.S).group(1))
    saved = data["runs"][0]
    assert saved["asked"] == "2025-12-22" and len(saved["stocks"]) == 4
    _, table, info, actual = result
    assert [s["ticker"] for s in saved["stocks"]] == list(table["ticker"])
    assert saved["stocks"][0]["odds"] == pytest.approx(table["odds"][0])
    assert saved["stocks"][0]["actual"]["year"] == actual[table["ticker"][0]]["year"]
    assert saved["targets"]["day"] == "2025-12-23" and saved["after_the_fact"]
    chart = data["stocks"]["T0"]
    assert chart["close"][-1] == pytest.approx(histories["T0"]["Close"].iloc[-1], rel=1e-4)
    assert json.loads((tmp_path / "docs" / "symbols.json").read_text()) == ["T0"]
