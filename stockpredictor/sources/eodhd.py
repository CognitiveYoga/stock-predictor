"""EODHD, a paid source. Commented out until it is needed.

To turn it on: uncomment this file and its two lines in __init__.py, set the
EODHD_API_KEY environment variable, and set source="eodhd" in settings.py.
Never write the key in this repository. This loader has not been run yet.
"""
# import os
#
# import pandas as pd
# import requests
#
# from .base import PRICE_COLUMNS, Source, SourceBlocked
#
#
# class EODHDSource(Source):
#     name = "EODHD"
#     url = "https://eodhd.com/api"
#
#     def _get(self, path, **params):
#         key = os.environ.get("EODHD_API_KEY")
#         if not key:
#             raise SourceBlocked("Set the EODHD_API_KEY environment variable first.")
#         reply = requests.get(f"{self.url}/{path}", timeout=30,
#                              params={"api_token": key, "fmt": "json", **params})
#         if reply.status_code == 404:
#             return None
#         if reply.status_code != 200:
#             # Do not print the URL: it holds the key.
#             raise SourceBlocked(f"EODHD answered with error {reply.status_code}.")
#         return reply.json()
#
#     def prices(self, ticker, start, end):
#         rows = self._get(f"eod/{ticker}.US", **{"from": f"{start:%Y-%m-%d}",
#                                                 "to": f"{end:%Y-%m-%d}"})
#         if not rows:
#             return pd.DataFrame(columns=PRICE_COLUMNS,
#                                 index=pd.DatetimeIndex([]), dtype=float)
#         out = pd.DataFrame(rows).rename(columns=str.capitalize)
#         out.index = pd.DatetimeIndex(out["Date"]).as_unit("ns")
#         out["Split"] = 1.0
#         splits = self._get(f"splits/{ticker}.US", **{"from": f"{start:%Y-%m-%d}"}) or []
#         for item in splits:
#             new, old = item["split"].split("/")
#             day, ratio = pd.Timestamp(item["date"]), float(new) / float(old)
#             if day in out.index:
#                 out.loc[day, "Split"] = ratio
#             # EODHD prices are as traded. The app expects split-adjusted ones.
#             # Check whether its volume is already adjusted before relying on it.
#             before = out.index < day
#             out.loc[before, ["Open", "High", "Low", "Close"]] /= ratio
#             out.loc[before, "Volume"] *= ratio
#         return out[PRICE_COLUMNS].astype(float)
#
#     def facts(self, ticker):
#         g = self._get(f"fundamentals/{ticker}.US", filter="General") or {}
#         return {"name": g.get("Name"), "exchange": g.get("Exchange"),
#                 "sector": g.get("Sector"), "industry": g.get("Industry")}
#
#     def shares(self, ticker, date):
#         return None, None
