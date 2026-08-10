from __future__ import annotations

from collections.abc import Callable

from ..valuation import Money


class QuantMarketDataPriceSource:
    """Adapter over quant-marketdata live quotes. `quote_fn` is injected so tests never hit the network.
    In production, wire `quote_fn` to quant-marketdata's live-quote call returning a Money."""

    def __init__(self, quote_fn: Callable[[str], Money]) -> None:
        self._quote_fn = quote_fn

    def unit_price(self, instrument: str) -> Money:
        return self._quote_fn(instrument)
