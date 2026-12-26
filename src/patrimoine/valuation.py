from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .model import Position


@dataclass(frozen=True)
class Money:
    amount: float
    currency: str


@runtime_checkable
class PriceSource(Protocol):
    def unit_price(self, instrument: str) -> Money: ...


@runtime_checkable
class FxConverter(Protocol):
    def to_eur(self, amount: float, currency: str) -> float: ...


@dataclass
class DictPriceSource:
    prices: dict[str, Money]

    def unit_price(self, instrument: str) -> Money:
        if instrument not in self.prices:
            raise KeyError(f"no price for instrument {instrument!r}")
        return self.prices[instrument]


@dataclass
class CompositePriceSource:
    sources: list[PriceSource]

    def unit_price(self, instrument: str) -> Money:
        for s in self.sources:
            try:
                return s.unit_price(instrument)
            except KeyError:
                continue
        raise KeyError(f"no source priced instrument {instrument!r}")


class PriceUnavailable(Exception):
    """A mapped instrument was routed to a live source but that source could not price it.
    Distinct from KeyError (unmapped -> the composite falls through to manual): this PROPAGATES
    (fail-loud), so a mapped-but-stale value is never served as if it were fresh."""


@dataclass
class ProvenanceSource:
    children: list[tuple[str, PriceSource]]
    provenance: dict[str, str] = field(default_factory=dict)
    # the day a price is of, where its source says it (its ``origin``); the others are of the day they are asked
    dates: dict[str, dt.date] = field(default_factory=dict)

    def unit_price(self, instrument: str) -> Money:
        for name, src in self.children:
            try:
                m = src.unit_price(instrument)
            except KeyError:
                continue          # unmapped by this child -> try the next
            origin = getattr(src, "origin", None)
            if origin is not None:
                self.provenance[instrument], self.dates[instrument] = origin(instrument)
            else:
                self.provenance[instrument] = name
            return m
        raise KeyError(f"no source priced instrument {instrument!r}")


@dataclass
class StaticFx:
    rates: dict[str, float]

    def to_eur(self, amount: float, currency: str) -> float:
        if currency == "EUR":
            return amount
        if currency not in self.rates:
            raise KeyError(f"no FX rate for {currency!r}")
        return amount * self.rates[currency]


def value_position(position: Position, source: PriceSource, fx: FxConverter) -> float:
    m = source.unit_price(position.instrument)
    return fx.to_eur(m.amount, m.currency) * position.quantity
