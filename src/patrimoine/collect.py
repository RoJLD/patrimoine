"""Who collects the prices: Patrimoine itself (``own``, the default), or the Grand ETL (``delegated``), Patrimoine's
own sources taking over for whatever it lacks (wi-patrimoine-etl-prices).

The setting is ``collect.yaml`` in the data home. Delegated, the prices come from a file the ETL writes in the common
folder that ``HUB_DATA`` names, ``grand-etl/shared/<open|personal>/marche/cours.json``: no service is called. This reads
that format as the hub kit's ``@hub/web-kit/feeds`` does. What Patrimoine asks for goes to its own side of that folder,
``patrimoine/shared/wants/marche/cours.json``: public references of ``sources.yaml`` alone, never a quantity, an amount
or an account.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .datahome import write_atomic
from .formats import KNOWN, check_version
from .valuation import Money

ENV = "HUB_DATA"
TOPIC = "marche/cours"
OWNER = "grand-etl"
MODES = ("own", "delegated")
FEED_VERSION = 1
FEED_MAX_BYTES = 32 * 1024 * 1024
# The file: written each day, a run missed once is let pass. The price in it: a long weekend, no more.
FILE_MAX_AGE = dt.timedelta(hours=48)
PRICE_MAX_AGE = dt.timedelta(days=7)
CLOCK_SLACK = dt.timedelta(minutes=5)
UTC = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d{1,9})?Z$")


# --- the setting ----------------------------------------------------------------------------------------------------

def _raw(data: Path) -> dict:
    path = data / "collect.yaml"
    if not path.exists():
        return {}
    return check_version(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, "collect", str(path))


def _checked(mode: object) -> str:
    if mode not in MODES:
        raise ValueError(f"collect: the mode is own or delegated, not {mode!r}")
    return str(mode)


def load_mode(data: Path) -> str:
    """``own`` unless ``collect.yaml`` says ``delegated``; another word is refused."""
    return _checked(_raw(data).get("mode", "own"))


def set_mode(data: Path, body: dict) -> str:
    mode = _checked(body.get("mode"))
    kept = {k: v for k, v in _raw(data).items() if k not in ("v", "mode")}
    text = yaml.safe_dump({"v": KNOWN["collect"], **kept, "mode": mode}, sort_keys=False, allow_unicode=True)
    write_atomic(data / "collect.yaml", text)
    return mode


# --- the common folder ----------------------------------------------------------------------------------------------

def common_root(env: Mapping[str, str] | None = None) -> Path | None:
    """The common folder (``HUB_DATA``, a full path), or None when it is not set."""
    raw = (os.environ if env is None else env).get(ENV, "").strip()
    if not raw:
        return None
    root = Path(raw)
    if not root.is_absolute():
        raise ValueError(f"{ENV} must be a full path")
    return root


def _instant(raw: object) -> dt.datetime | None:
    m = UTC.match(raw) if isinstance(raw, str) else None
    try:
        return dt.datetime.fromisoformat(m[1]).replace(tzinfo=dt.UTC) if m else None
    except ValueError:
        return None


@dataclass
class Feed:
    """What the ETL wrote: the latest price of each reference, or why its file is not used."""

    prices: dict[str, dict] = field(default_factory=dict)
    written_at: str | None = None
    why: str | None = None


def _read_one(path: Path, usage: str, now: dt.datetime) -> tuple[list, dt.datetime | None, str | None]:
    """The records of one file, when it was written, and why it is refused (the kit's own words)."""
    try:
        if not path.exists():
            return [], None, "missing"
        if path.stat().st_size > FEED_MAX_BYTES:
            return [], None, "invalid"
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return [], None, "invalid"
    v = raw.get("v") if isinstance(raw, dict) else None
    if type(v) is not int or v < 1:
        return [], None, "invalid"
    if v > FEED_VERSION:
        return [], None, "newer-format"
    written = _instant(raw.get("written_at"))
    says = (raw.get("topic"), raw.get("owner"), raw.get("usage"))
    if says != (TOPIC, OWNER, usage) or written is None or not isinstance(raw.get("records"), list):
        return [], None, "invalid"
    if now - written > FILE_MAX_AGE:
        return [], None, "stale"
    if written - now > CLOCK_SLACK:
        return [], None, "ahead"
    return raw["records"], written, None


def _price(record: object, now: dt.datetime) -> dict | None:
    """A record as a price, or None when it is not one this app may show: incomplete, too old, dated ahead."""
    if not isinstance(record, dict):
        return None
    texts = [record.get(k) for k in ("record_id", "entity_id", "source_family", "ref", "source", "currency")]
    at, known = _instant(record.get("event_time")), _instant(record.get("available_time"))
    amount = record.get("price")
    if not all(isinstance(t, str) and t for t in texts) or at is None or known is None or known < at:
        return None
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
        return None
    if now - at > PRICE_MAX_AGE or known - now > CLOCK_SLACK:
        return None
    return {"ref": record["ref"], "money": Money(float(amount), record["currency"]), "at": at,
            "known": known, "source": record["source"]}


def read_feed(root: Path | None, now: dt.datetime | None = None) -> Feed:
    """The ETL's prices. One readable file of the two is enough: Patrimoine is its owner's, it reads both."""
    if root is None:
        return Feed(why="no-root")
    now = now or dt.datetime.now(dt.UTC)
    folder = root / OWNER / "shared"
    reads = [_read_one(folder / usage / f"{TOPIC}.json", usage, now) for usage in ("open", "personal")]
    if all(why for _, _, why in reads):
        return Feed(why=next((why for _, _, why in reads if why != "missing"), "missing"))
    prices: dict[str, dict] = {}
    for records, _, _ in reads:
        for p in filter(None, (_price(r, now) for r in records)):
            known = prices.get(p["ref"])
            if known is None or (p["at"], p["known"]) > (known["at"], known["known"]):
                prices[p["ref"]] = p
    oldest = min(written for _, written, _ in reads if written)
    return Feed(prices=prices, written_at=oldest.isoformat().replace("+00:00", "Z"))


# --- the prices -----------------------------------------------------------------------------------------------------

def wanted(routes) -> dict[str, tuple[str, str | None]]:
    """Each instrument of ``sources.yaml``: the public reference asked for, and the currency it must be in."""
    refs: dict[str, tuple[str, str | None]] = {k: (f"{r.venue}:{r.symbol}", None) for k, r in routes.crypto.items()}
    for k, r in routes.securities.items():
        refs.setdefault(k, (f"stooq:{r.symbol}", r.currency))
    return refs


class FeedPriceSource:
    """The ETL's price of a mapped instrument. None: KeyError, so that Patrimoine's own sources are asked."""

    def __init__(self, refs: dict[str, tuple[str, str | None]], feed: Feed) -> None:
        self._refs = refs
        self._feed = feed

    def _found(self, instrument: str) -> dict:
        ref, currency = self._refs[instrument]
        p = self._feed.prices[ref]
        if currency and p["money"].currency != currency:  # as written: GBp, the penny, is not GBP
            raise KeyError(instrument)
        return p

    def unit_price(self, instrument: str) -> Money:
        return self._found(instrument)["money"]

    def origin(self, instrument: str) -> tuple[str, dt.date]:
        """Who gave the price, and the day it is of: not today's when the market has closed since."""
        p = self._found(instrument)
        return f"ETL ({p['source']})", p["at"].date()

    def serves(self, instrument: str) -> bool:
        try:
            return bool(self._found(instrument))
        except KeyError:
            return False


def write_wants(root: Path, routes, now: dt.datetime | None = None) -> None:
    """Tells the ETL which public references to collect."""
    now = now or dt.datetime.now(dt.UTC)
    body = {"v": FEED_VERSION, "app": "patrimoine", "topic": TOPIC,
            "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "data_class": "private",
            "refs": sorted({ref for ref, _ in wanted(routes).values()})}
    write_atomic(root / "patrimoine" / "shared" / "wants" / f"{TOPIC}.json", json.dumps(body, ensure_ascii=False) + "\n")


def status(mode: str, routes, feed: Feed | None) -> dict:
    """What the page shows: the setting, whether the ETL answers, and the instruments Patrimoine prices itself."""
    refs = wanted(routes)
    source = FeedPriceSource(refs, feed) if feed else None
    served = sorted(k for k in refs if source and source.serves(k))
    return {"mode": mode, "mapped": len(refs), "by_etl": served, "by_app": sorted(set(refs) - set(served)),
            "etl": {"used": feed is not None and feed.why is None, "why": feed.why if feed else None,
                    "written_at": feed.written_at if feed else None}}
