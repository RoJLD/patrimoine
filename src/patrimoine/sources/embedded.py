"""Aqueduc's readers, carried by Patrimoine: cryptos (Binance), closes (Euronext) and exchange rates (the ECB), with no
other app, common folder, key or account. They ask the sources from this computer, for the personal use of the person who
runs it (Aqueduc's docs/sources.md). Only public references are asked for, never a quantity or an amount.

What was read is kept in the data home's ``cache/``: a page does not ask the sources again each time it opens.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from collections.abc import Iterable
from pathlib import Path

import aqueduc

from ..valuation import Money, PriceUnavailable

VENUES = ("binance", "euronext")
WEB: aqueduc.Direct | None = None  # a test's invented answers; None: the sources themselves
WAIT = 200.0  # seconds: a first reading of a city of Euronext can take more than a minute


def ask(refs: Iterable[str], data: Path) -> aqueduc.Prices:
    """The last price of each reference. One process at a time: a page asks the engine for several figures at once, and
    the second finds what the first has read instead of downloading it again."""
    cache = data / "cache"
    try:
        cache.mkdir(parents=True, exist_ok=True)
        # An empty SQLite file as the lock: the system frees it when its process stops, on every system.
        lock = sqlite3.connect(cache / "aqueduc.lock", timeout=WAIT, isolation_level=None)
    except (OSError, sqlite3.Error):
        return aqueduc.prices(refs, personal=True, web=WEB)  # a folder that takes no file: nothing is kept
    try:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.Error:
            pass  # waited long enough: asking twice is better than no price
        return aqueduc.prices(refs, personal=True, cache=cache, web=WEB)
    finally:
        lock.close()


class EmbeddedPriceSource:
    """The price of each instrument of ``refs`` (its reference, and the currency it must be in), all asked for at the
    first one: a city of Euronext is one file, whatever the number of titles."""

    def __init__(self, refs: dict[str, tuple[str, str | None]], data: Path) -> None:
        self._refs, self._data = refs, data
        self._got: aqueduc.Prices | None = None

    def _record(self, instrument: str) -> dict:
        ref, currency = self._refs[instrument]  # unmapped: KeyError, the next source is asked
        if self._got is None:
            self._got = ask([r for r, _ in self._refs.values()], self._data)
        record = self._got.records.get(ref)
        if record is None:
            raise PriceUnavailable(f"{ref}: {self._got.faults.get(ref, 'no price')}")
        if currency and record["currency"] != currency:
            raise PriceUnavailable(f"{ref} is in {record['currency']}, not {currency}")
        return record

    def unit_price(self, instrument: str) -> Money:
        record = self._record(instrument)
        return Money(record["price"], record["currency"])

    def origin(self, instrument: str) -> tuple[str, dt.date]:
        """Who gave the price, and the day it is of: the last known one stays a few days when its source is silent."""
        record = self._record(instrument)
        return record["source"], dt.date.fromisoformat(record["event_time"][:10])
