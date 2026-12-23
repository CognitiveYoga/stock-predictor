"""Data sources. To add one: write a class like YahooSource, then list it here."""
from .base import Source, SourceBlocked
from .yahoo import YahooSource
# from .eodhd import EODHDSource

SOURCES = {
    "yahoo": YahooSource,
    # "eodhd": EODHDSource,
}


def get_source(settings):
    if settings.source not in SOURCES:
        raise ValueError(f"Unknown source {settings.source!r}. Choose from {sorted(SOURCES)}")
    return SOURCES[settings.source](settings)


__all__ = ["SOURCES", "Source", "SourceBlocked", "get_source"]
