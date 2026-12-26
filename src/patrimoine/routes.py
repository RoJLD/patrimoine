"""An instrument's price source, chosen from the page (wi-patrimoine-source-choice): one entry of ``sources.yaml`` set or
removed. The other entries stay as they were written, by hand or not; the file's comments are not kept."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from .datahome import write_atomic
from .sources.securities import VENUES, SecurityRoute

PAIR = re.compile(r"^[A-Z0-9]{1,15}/[A-Z0-9]{2,10}$")
TITLE = re.compile(r"^(PAR|AMS|BRU|LIS)\.([A-Z]{2}[A-Z0-9]{9}[0-9])$")
SHARE = re.compile(r"^[A-Z0-9_-]{1,15}\.[A-Z]{2}$")
CURRENCY = re.compile(r"^[A-Z]{3}$")


def is_isin(code: str) -> bool:
    """The check digit of an ISIN: a letter or a digit mistyped is seen before any request."""
    digits = "".join(str(int(c, 36)) for c in code)
    doubled = (int(d) * (2 if i % 2 else 1) for i, d in enumerate(reversed(digits)))
    return sum(n // 10 + n % 10 for n in doubled) % 10 == 0


def _entry(instrument: str, body: dict) -> tuple[str, dict]:
    """The section of ``sources.yaml`` and the entry, or ValueError naming what is wrong."""
    venue = body.get("venue")
    symbol = re.sub(r"\s", "", str(body.get("symbol") or "")).upper()
    if venue == "binance":
        symbol = symbol or instrument.upper()
        pair = symbol if "/" in symbol else f"{symbol}/EUR"  # in euros: a price in USDT has no exchange rate
        if not PAIR.match(pair):
            raise ValueError(f"{pair!r} is not a crypto's code, such as BTC, or a pair, such as BTC/EUR")
        return "crypto", {"venue": venue, "symbol": pair}
    if not isinstance(venue, str) or venue not in VENUES:
        raise ValueError(f"the price source is binance, {', '.join(VENUES)}, or none, not {venue!r}")
    if venue == "euronext":
        title = TITLE.match(symbol)
        if not title or not is_isin(title[2]):
            raise ValueError(f"{symbol!r} is not a city (PAR, AMS, BRU, LIS) and an ISIN: check its twelve characters")
    elif not SHARE.match(symbol):
        raise ValueError(f"{symbol!r} is not a code and its market, such as AAPL.US")
    currency = str(body.get("currency") or "").strip().upper()
    if currency and not CURRENCY.match(currency):
        raise ValueError(f"{currency!r} is not a currency's three letters")
    SecurityRoute(symbol, currency, venue)
    return "securities", {"venue": venue, "symbol": symbol, **({"currency": currency} if currency else {})}


def set_route(data: Path, known: set[str], body: dict) -> str | None:
    """Write the source of ``instrument`` (``venue`` null: none, its price is typed); its public reference."""
    instrument = body.get("instrument")
    if not isinstance(instrument, str) or instrument not in known:
        raise ValueError(f"unknown instrument {instrument!r}: enter its line first")
    if "venue" not in body:
        raise ValueError("a source gives its venue (null for none)")
    chosen = _entry(instrument, body) if body.get("venue") is not None else None
    path = data / "sources.yaml"
    raw = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    for section in ("securities", "crypto"):
        raw[section] = {k: v for k, v in (raw.get(section) or {}).items() if str(k) != instrument}
    if chosen:
        raw[chosen[0]][instrument] = chosen[1]
    write_atomic(path, yaml.safe_dump(raw, sort_keys=False, allow_unicode=True))
    return f"{chosen[1]['venue']}:{chosen[1]['symbol']}" if chosen else None
