from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..valuation import Money, PriceUnavailable


@dataclass(frozen=True)
class StooqRoute:
    symbol: str
    currency: str = "USD"


def _parse_close(text: str, symbol: str) -> float:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    if len(lines) < 2:
        raise PriceUnavailable(f"Stooq: unexpected body for {symbol!r}: {text[:80]!r}")
    header = [h.strip().lower() for h in lines[0].split(",")]
    if "close" not in header:
        raise PriceUnavailable(f"Stooq: no Close column for {symbol!r} (header {header})")
    idx = header.index("close")
    row = [c.strip() for c in lines[1].split(",")]
    if len(row) <= idx or row[idx] in ("", "N/D", "n/d"):
        raise PriceUnavailable(f"Stooq: N/D or short close for {symbol!r}")
    try:
        return float(row[idx])
    except ValueError as exc:
        raise PriceUnavailable(f"Stooq: unparseable close {row[idx]!r} for {symbol!r}") from exc


def stooq_fetch(symbol: str) -> str:
    import urllib.request

    url = f"https://stooq.com/q/l/?s={symbol}&f=sd2t2ohlcv&h&e=csv"
    with urllib.request.urlopen(url, timeout=10) as resp:  # keyless public EOD CSV
        return resp.read().decode("utf-8", errors="replace")


class StooqSecuritiesSource:
    """Last-available EOD / delayed close from Stooq's keyless CSV (NOT real-time).
    `fetch_csv` is injected so tests never hit the network."""

    def __init__(self, routes: dict[str, StooqRoute], fetch_csv: Callable[[str], str] = stooq_fetch) -> None:
        self._routes = routes
        self._fetch_csv = fetch_csv

    def unit_price(self, instrument: str) -> Money:
        route = self._routes.get(instrument)
        if route is None:
            raise KeyError(instrument)  # unmapped -> composite falls through to manual
        return Money(_parse_close(self._fetch_csv(route.symbol), route.symbol), route.currency)
