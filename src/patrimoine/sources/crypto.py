from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..valuation import Money, PriceUnavailable


class QuantMarketDataPriceSource:
    """Adapter over quant-marketdata live quotes. `quote_fn` is injected so tests never hit the network.
    In production, wire `quote_fn` to quant-marketdata's live-quote call returning a Money."""

    def __init__(self, quote_fn: Callable[[str], Money]) -> None:
        self._quote_fn = quote_fn

    def unit_price(self, instrument: str) -> Money:
        return self._quote_fn(instrument)


@dataclass(frozen=True)
class SpotRoute:
    venue: str
    symbol: str


class QuantMarketDataSpotSource:
    """Spot mid from a PINNED venue+symbol. `spot_quote(venue, symbol) -> Money | None` is injected.
    If the API cannot produce a canonical SPOT mid it returns None -> PriceUnavailable (fail-loud):
    we never substitute a perp / single-venue mid presented as a spot price."""

    def __init__(self, routes: dict[str, SpotRoute],
                 spot_quote: Callable[[str, str], Money | None]) -> None:
        self._routes = routes
        self._spot_quote = spot_quote

    def unit_price(self, instrument: str) -> Money:
        route = self._routes.get(instrument)
        if route is None:
            raise KeyError(instrument)
        m = self._spot_quote(route.venue, route.symbol)
        if m is None:
            raise PriceUnavailable(
                f"crypto spot unavailable for {instrument!r} ({route.venue}:{route.symbol})"
            )
        return m


def build_qmd_spot_quote():
    try:
        import quant_marketdata  # noqa: F401  # imported here so a missing `live` extra fails loud now
    except ImportError as exc:  # pragma: no cover  # network/extra path, not covered by CI
        raise ImportError(
            "crypto-live valuation needs the optional 'live' extra: pip install -e '.[live]'"
        ) from exc

    def spot_quote(venue: str, symbol: str):  # pragma: no cover  # real network path, not covered by CI
        # Return a Money(mid, quote_ccy) ONLY if a canonical SPOT mid is obtainable for this
        # venue+symbol via quant-marketdata's public (keyless) API; otherwise return None so the
        # caller fails loud rather than substitute a non-spot price.
        return None

    return spot_quote
