"""Every number you may want to change lives here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    tickers: tuple = (
        "HYSR", "AABB", "CYBL", "RITE", "MVCO",
        "CRCW", "NXGB", "BCDS", "STEK", "AIBT",
    )
    only: str = ""                     # one typed-in stock, at any price
    source: str = "yahoo"             # a name from sources/__init__.py
    min_price: float = 0.0             # 0 and inf mean any price
    max_price: float = float("inf")
    min_dollar_volume: float = 10_000  # average a day
    average_days: int = 20             # trading days in that average
    years_of_history: int = 5
    picks: int = 10
    cost: float = 0.03                 # per round trip
    stake: float = 100.0               # pretend dollars per stock
    range_width: float = 0.80          # the low-high range should hold this often
    seconds_between_requests: float = 1.0
    cache_dir: str = ".cache"
    results_dir: str = "results"
    repo: str = "CognitiveYoga/stock-predictor"  # where the website sends new symbols
    seed: int = 7
