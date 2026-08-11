import pytest

from patrimoine.sources.crypto import QuantMarketDataSpotSource, SpotRoute
from patrimoine.valuation import Money, PriceUnavailable


def test_spot_ok():
    src = QuantMarketDataSpotSource({"BTC": SpotRoute("binance", "BTC/USDT")},
                                    spot_quote=lambda v, s: Money(60000.0, "USD"))
    assert src.unit_price("BTC") == Money(60000.0, "USD")


def test_unmapped_keyerror():
    src = QuantMarketDataSpotSource({}, spot_quote=lambda v, s: Money(1.0, "USD"))
    with pytest.raises(KeyError):
        src.unit_price("BTC")


def test_no_spot_fails_loud():
    # the pinned API cannot produce a canonical spot mid -> None -> fail loud (never a perp/venue mid)
    src = QuantMarketDataSpotSource({"BTC": SpotRoute("binance", "BTC/USDT")}, spot_quote=lambda v, s: None)
    with pytest.raises(PriceUnavailable):
        src.unit_price("BTC")
