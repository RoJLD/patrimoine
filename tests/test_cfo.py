import dataclasses
from patrimoine.valuation import DictPriceSource, Money, StaticFx
from patrimoine.consolidate import consolidate
from patrimoine.cfo import CfoObservation, observe, observe_concentration


PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})


def test_concentration_is_the_largest_asset_class_fraction(synthetic_group):
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    obs = observe_concentration(r)
    # real estate 180000 / gross 241000 ≈ 0.747 is the largest
    assert obs.kind == "concentration"
    assert 0.70 < obs.metric < 0.80


def test_observation_is_advisory_only_and_carries_no_action():
    obs = observe(_dummy_report())
    assert obs.advisory is True
    field_names = {f.name for f in dataclasses.fields(CfoObservation)}
    # the type must not model an executable action of any kind
    assert field_names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


def _dummy_report():
    from patrimoine.consolidate import ConsolidatedReport
    from patrimoine.model import AssetClass, LiquidityTier
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=100.0, gross_assets_eur=100.0, liabilities_eur=0.0,
        by_entity={"robin": 100.0}, by_asset_class={AssetClass.CASH: 100.0},
        by_liquidity={LiquidityTier.LIQUID: 100.0},
    )
