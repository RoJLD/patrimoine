import pytest

from patrimoine.model import AssetClass, Position
from patrimoine.sources.crypto import QuantMarketDataPriceSource
from patrimoine.valuation import (
    CompositePriceSource,
    DictPriceSource,
    Money,
    StaticFx,
    value_position,
)


def test_value_position_converts_to_eur():
    src = DictPriceSource({"AAPL": Money(200.0, "USD")})
    fx = StaticFx({"USD": 0.90})
    pos = Position(account_id="a", instrument="AAPL", quantity=50.0, asset_class=AssetClass.EQUITY)
    assert value_position(pos, src, fx) == pytest.approx(200.0 * 0.90 * 50.0)


def test_eur_needs_no_fx_rate():
    src = DictPriceSource({"EUR": Money(1.0, "EUR")})
    fx = StaticFx({})
    pos = Position(account_id="a", instrument="EUR", quantity=20000.0, asset_class=AssetClass.CASH)
    assert value_position(pos, src, fx) == pytest.approx(20000.0)


def test_composite_source_falls_through_then_raises():
    a = DictPriceSource({"BTC": Money(60000.0, "USD")})
    b = DictPriceSource({"AAPL": Money(200.0, "USD")})
    comp = CompositePriceSource([a, b])
    assert comp.unit_price("AAPL") == Money(200.0, "USD")
    with pytest.raises(KeyError):
        comp.unit_price("UNKNOWN")


def test_static_fx_raises_on_unknown_currency():
    fx = StaticFx({})
    with pytest.raises(KeyError):
        fx.to_eur(100.0, "USD")


def test_crypto_adapter_uses_injected_quote_fn_no_network():
    calls = []
    def fake_quote(instrument):
        calls.append(instrument)
        return Money(60000.0, "USD")
    src = QuantMarketDataPriceSource(fake_quote)
    assert src.unit_price("BTC") == Money(60000.0, "USD")
    assert calls == ["BTC"]
