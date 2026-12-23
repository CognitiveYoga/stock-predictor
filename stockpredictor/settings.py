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

    # The symbol finder (find.py)
    find_list: str = "symbols/list.csv"      # the symbols it collects
    find_folder: str = "symbols"             # where the database is kept
    find_size: int = 100                     # solid symbols kept from the list
    find_max_price: float = 0.10
    find_min_price: float = 0.0005           # below this, one price step is over 20%
    find_min_dollar_volume: float = 1_000    # average a day
    find_report_months: int = 15             # accounts older than this do not count
    find_days_late: int = 3                  # trading days the newest close may be behind
    find_days: int = 21                      # trading days the AI looks ahead, about a month
    find_ai_weight: float = 0.5              # the rest is the expert score
