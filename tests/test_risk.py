import pytest

from patrimoine.consolidate import ConsolidatedReport
from patrimoine.model import AssetClass, LiquidityTier
from patrimoine.risk import LimitKind, LimitSet, compute_risk


def _report():
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=151000.0, gross_assets_eur=241000.0, liabilities_eur=90000.0,
        by_entity={}, by_asset_class={AssetClass.CRYPTO: 30000.0, AssetClass.EQUITY: 11000.0,
                                      AssetClass.CASH: 20000.0, AssetClass.REAL_ESTATE: 180000.0},
        by_liquidity={LiquidityTier.LIQUID: 61000.0, LiquidityTier.ILLIQUID: 180000.0},
    )


def test_limitset_rejects_out_of_range():
    with pytest.raises(ValueError):
        LimitSet(class_max={AssetClass.CRYPTO: 1.5})
    with pytest.raises(ValueError):
        LimitSet(min_liquidity=1.2)


def test_compute_risk_flags_real_estate_breach():
    limits = LimitSet(class_max={AssetClass.CRYPTO: 0.30, AssetClass.REAL_ESTATE: 0.50}, min_liquidity=0.15)
    r = compute_risk(_report(), limits)
    by_label = {c.label: c for c in r.checks}
    assert by_label["real_estate"].breached is True
    assert by_label["real_estate"].overage_pp == pytest.approx(24.6888, abs=1e-3)
    assert by_label["real_estate"].headroom_eur == pytest.approx(-59500.0)
    assert by_label["crypto"].breached is False
    assert by_label["liquidité"].breached is False           # 25.3% > 15%
    assert [c.label for c in r.breaches] == ["real_estate"]
    assert r.checks[0].label == "real_estate"                 # sorted by overage desc


def test_min_liquidity_breach():
    limits = LimitSet(min_liquidity=0.40)                     # 25.3% < 40% -> breach
    r = compute_risk(_report(), limits)
    assert r.breaches[0].kind == LimitKind.MIN_LIQUIDITY


def test_zero_base_is_empty():
    empty = ConsolidatedReport(root_id="robin", net_worth_eur=0.0, gross_assets_eur=0.0,
                               liabilities_eur=0.0, by_entity={}, by_asset_class={}, by_liquidity={})
    r = compute_risk(empty, LimitSet(class_max={AssetClass.CRYPTO: 0.3}))
    assert r.base_eur == 0.0 and r.checks == []
