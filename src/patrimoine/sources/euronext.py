"""Euronext's closes, read by Patrimoine itself in the trades Euronext publishes free of charge, fifteen minutes late.

A title is ``PAR.<ISIN>``: the city, then the ISIN. The close is the last ordinary trade of a day that is over: the
closing auction's, or the last one before it for a title the auction did not trade. One file holds a whole city, several
megabytes: its closes are kept in the data home until the next trading day is over, so a page does not ask it again.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import zipfile
from collections.abc import Callable
from pathlib import Path

from ..datahome import write_atomic
from ..valuation import Money, PriceUnavailable
from .securities import SecurityRoute

SYMBOL = re.compile(r"^([A-Z]{3})\.([A-Z]{2}[A-Z0-9]{9}[0-9])$")
# The cities read, and their venues: the regulated market and Euronext Growth or Access.
CITIES = {"PAR": {"XPAR", "ALXP", "XMLI"}, "AMS": {"XAMS"}, "BRU": {"XBRU", "ALXB", "MLXB"},
          "LIS": {"XLIS", "ALXL", "ENXL"}}
KINDS = ("EQUITIES", "ETFS_FUNDS")  # an ISIN does not say which: the second is asked for what the first lacks
URL = "https://marketdata.euronext.com/data-reporting-service/trades-file/download/{kind}/SINCE_PREVIOUS_TRADING_DAY/{city}"
# The last trades are at 17:40 in Paris, 16:40 UTC in winter, and are published within fifteen minutes.
DAY_OVER = dt.time(17, 15)
MAX_ZIP, MAX_CSV = 64 * 1024 * 1024, 1024 * 1024 * 1024
CACHE_VERSION = 1
# An ordinary trade of the order book: not negotiated, nor at a reference price, nor cancelled or amended.
ORDINARY = {"MifidPriceNotation": "MONE", "MmtMarketMechanism": "1", "MmtNegotiationIndicator": "-",
            "MmtModificationIndicator": "-", "MmtBenchMarkIndicator": "-", "MmtContributionToPrice": "-",
            "MissingPrice": ""}

Close = tuple[str, float, str]  # when (UTC, as Euronext writes it), the price, the currency


def euronext_fetch(kind: str, city: str) -> bytes:
    import urllib.request

    req = urllib.request.Request(URL.format(kind=kind, city=city), headers={"User-Agent": "patrimoine"})
    with urllib.request.urlopen(req, timeout=120) as resp:  # the file is made when asked
        body = resp.read(MAX_ZIP + 1)
    if len(body) > MAX_ZIP:
        raise ValueError("too large")
    return body


def _rows(body: bytes):
    """The file's trades, one at a time: it holds hundreds of thousands."""
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        name, = z.namelist()
        if z.getinfo(name).file_size > MAX_CSV:
            raise ValueError("too large")
        with io.TextIOWrapper(z.open(name), "utf-8") as text:
            lines = (line for line in text if line.strip())
            next(lines, None)  # Euronext's notice
            yield from csv.DictReader(lines)


def read_closes(body: bytes, venues: set[str], known: dt.datetime) -> dict[str, Close]:
    """Every title's last ordinary trade of a day that is over."""
    over = (known if known.time() >= DAY_OVER else known - dt.timedelta(days=1)).date().isoformat()
    out: dict[str, Close] = {}
    for r in _rows(body):
        at, isin = r["TradingDateTime"], r["MifidInstrumentID"]
        if r["Venue"] not in venues or at[:10] > over or any(r[k] != v for k, v in ORDINARY.items()):
            continue
        price = float(r["MifidPrice"])
        if math.isfinite(price) and price > 0 and (isin not in out or at >= out[isin][0]):
            out[isin] = (at, price, r["MifidCurrency"])
    return out


def _same_closes(read: dt.datetime, now: dt.datetime) -> bool:
    """No trading day ended between the two: Euronext would say nothing new."""
    day = now if now.time() >= DAY_OVER else now - dt.timedelta(days=1)
    while day.weekday() > 4:
        day -= dt.timedelta(days=1)
    return dt.datetime.combine(day.date(), DAY_OVER, dt.UTC) <= read <= now


class EuronextSecuritiesSource:
    """The last close, with its own day. ``fetch`` and ``clock`` are injected so tests never hit the network."""

    def __init__(self, routes: dict[str, SecurityRoute], cache: Path,
                 fetch: Callable[[str, str], bytes] = euronext_fetch,
                 clock: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)) -> None:
        self._routes, self._cache, self._fetch, self._clock = routes, cache, fetch, clock
        self._read: dict[tuple[str, str], dict[str, Close]] = {}

    def _kept(self, path: Path) -> dict[str, Close] | None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw["v"] == CACHE_VERSION and _same_closes(dt.datetime.fromisoformat(raw["read_at"]), self._clock()):
                return {isin: (str(at), float(price), str(cur)) for isin, (at, price, cur) in raw["closes"].items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        return None

    def _closes(self, kind: str, city: str) -> dict[str, Close]:
        if (kind, city) in self._read:
            return self._read[kind, city]
        path = self._cache / f"euronext-{city}-{kind}.json".lower()
        closes = self._kept(path)
        if closes is None:
            try:
                body, now = self._fetch(kind, city), self._clock()
                closes = read_closes(body, CITIES[city], now)
            except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
                raise PriceUnavailable(f"Euronext: no usable file for {city} ({type(exc).__name__})") from exc
            write_atomic(path, json.dumps({"v": CACHE_VERSION, "read_at": now.isoformat(), "closes": closes}))
        self._read[kind, city] = closes
        return closes

    def _close(self, instrument: str) -> Close:
        route = self._routes[instrument]  # unmapped: KeyError, the next source is asked
        title = SYMBOL.match(route.symbol)
        if not title or title[1] not in CITIES:
            raise PriceUnavailable(f"Euronext: {route.symbol!r} is not a city and an ISIN (PAR.<ISIN>)")
        for kind in KINDS:
            close = self._closes(kind, title[1]).get(title[2])
            if close:
                if close[2] != route.currency:
                    raise PriceUnavailable(f"Euronext: {route.symbol!r} is in {close[2]}, not {route.currency}")
                return close
        raise PriceUnavailable(f"Euronext: no trade of {route.symbol!r} in the last two trading days")

    def unit_price(self, instrument: str) -> Money:
        _, price, currency = self._close(instrument)
        return Money(price, currency)

    def origin(self, instrument: str) -> tuple[str, dt.date]:
        return "Euronext", dt.date.fromisoformat(self._close(instrument)[0][:10])
