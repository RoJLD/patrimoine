from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SpotRoute:
    """A crypto's pinned spot pair: the venue, then the pair, whose quote is the price's currency (``BTC/EUR``)."""

    venue: str
    symbol: str
