"""Where the prices and the exchange rates come from, in order: Aqueduc's file when the owner chose it, the readers
Patrimoine carries, then what the owner typed. A mapped instrument whose sources are silent has no price: the one typed by
hand is never served in its place."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path

from .collect import Feed, FeedPriceSource, common_root, load_mode, read_feed, wanted
from .loader import load_fx, load_prices, load_sources
from .sources.embedded import VENUES, EmbeddedPriceSource, ask
from .sources.securities import StooqSecuritiesSource, stooq_fetch
from .valuation import PriceSource, PriceUnavailable, ProvenanceSource

Rate = tuple[float, str, str | None]  # euros for one unit, who says it, the day it is of (None: not known)
Layer = Callable[[str], Rate | None]


def _feed(data: Path) -> Feed | None:
    return read_feed(common_root()) if load_mode(data) == "delegated" else None


def price_source(data: Path, offline: bool, *, stooq: Callable[[str], str] | None = None,
                 only: str | None = None) -> PriceSource:
    """The prices, the first source that has one. ``only``: a single instrument, for which nothing else is asked."""
    typed = load_prices(data / "prices.yaml")
    if offline or not (data / "sources.yaml").exists():
        return typed
    routes = load_sources(data / "sources.yaml")
    refs = {k: v for k, v in wanted(routes).items() if only in (None, k)}
    children: list[tuple[str, PriceSource]] = []
    feed = _feed(data)
    if feed is not None:
        by_etl = FeedPriceSource(refs, feed)
        children.append(("etl", by_etl))
        refs = {k: v for k, v in refs.items() if not by_etl.serves(k)}
    # a crypto's venue Aqueduc does not read is asked too: its refusal says so, where nothing else would
    own = {k: v for k, v in refs.items() if k in routes.crypto or v[0].split(":")[0] in VENUES}
    children.append(("embedded", EmbeddedPriceSource(own, data)))
    by_stooq = {k: r for k, r in routes.securities.items() if r.venue == "stooq"}
    children.append(("securities", StooqSecuritiesSource(by_stooq, stooq or stooq_fetch)))
    children.append(("manuel", typed))
    return ProvenanceSource(children)


def prices_now(instruments: list[str], source: PriceSource, fx: Rates, today: dt.date) -> tuple[dict[str, dict], list[dict]]:
    """Each instrument's price as a snapshot's line holds it, and the ones without a price or a rate, with the reason."""
    now: dict[str, dict] = {}
    lacking = []
    for name in instruments:
        try:
            m = source.unit_price(name)
            fx.to_eur(m.amount, m.currency)
        except (KeyError, PriceUnavailable) as e:
            lacking.append({"name": name, "reason": str(e.args[0] if e.args else e)})
            continue
        said = source if isinstance(source, ProvenanceSource) else ProvenanceSource([])
        now[name] = {"price": m.amount, "currency": m.currency, "price_source": said.provenance.get(name, "manuel"),
                     "price_date": said.dates.get(name, today).isoformat()}
    return now, lacking


class Rates:
    """Euros for one unit of a currency: the first layer that knows it. ``used`` says who gave each rate asked for."""

    def __init__(self, *layers: Layer) -> None:
        self._layers = layers
        self.used: dict[str, dict] = {}
        self._missing: set[str] = set()

    def __getitem__(self, currency: str) -> float:
        if currency not in self.used:
            found = None if currency in self._missing else next(
                filter(None, (layer(currency) for layer in self._layers)), None)
            if found is None:
                self._missing.add(currency)
                raise KeyError(f"no FX rate for {currency!r}: neither the ECB's rates nor fx.yaml have one")
            rate, source, date = found
            self.used[currency] = {"rate": rate, "source": source, "date": date}
        return self.used[currency]["rate"]

    def __contains__(self, currency: str) -> bool:
        try:
            return bool(self[currency])
        except KeyError:
            return False

    def to_eur(self, amount: float, currency: str) -> float:
        return amount if currency == "EUR" else amount * self[currency]

    def after(self, layer: Layer) -> Rates:
        """The same, ``layer`` asked first."""
        return Rates(layer, *self._layers)

    def before(self, layer: Layer) -> Rates:
        """The same, ``layer`` asked last."""
        return Rates(*self._layers, layer)


def rates(data: Path, offline: bool) -> Rates:
    """The ECB's reference rates (Aqueduc's file, else read here), then the owner's own for a currency they lack or when
    the ECB is silent. Nothing is asked for a group all in euros."""
    typed = load_fx(data / "fx.yaml").rates
    feed = None if offline else _feed(data)

    def by_etl(currency: str) -> Rate | None:
        p = feed.prices.get(f"ecb:EUR/{currency}") if feed else None
        return (1.0 / p["money"].amount, f"Aqueduc ({p['source']})", p["at"].date().isoformat()) if p else None

    def by_ecb(currency: str) -> Rate | None:
        if offline:
            return None
        ref = f"ecb:EUR/{currency}"
        record = ask([ref], data).records.get(ref)
        return (1.0 / record["price"], record["source"], record["event_time"][:10]) if record else None

    def by_owner(currency: str) -> Rate | None:
        return (typed[currency], "fx.yaml", None) if currency in typed else None

    return Rates(by_etl, by_ecb, by_owner)


def frozen(fx: dict[str, float], said: dict[str, dict], day: dt.date) -> Layer:
    """A snapshot's own rates, with what it says of them."""
    def layer(currency: str) -> Rate | None:
        if currency not in fx:
            return None
        of = said.get(currency) or {}
        return fx[currency], of.get("source", f"instantané du {day.isoformat()}"), of.get("date")
    return layer
