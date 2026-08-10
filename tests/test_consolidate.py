import pytest

from patrimoine.consolidate import (
    consolidate,
    effective_ownership,
    standalone_net_worth,
)
from patrimoine.model import (
    AssetClass,
    Entity,
    EntityKind,
    FiscalRegime,
    Group,
    LiquidityTier,
    Ownership,
)
from patrimoine.valuation import DictPriceSource, Money, StaticFx

PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"),
    "CW8": Money(20.0, "EUR"),
    "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"),
    "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})


def test_effective_ownership_multiplies_along_the_path(synthetic_group):
    assert effective_ownership(synthetic_group, "robin", "robin") == 1.0
    assert effective_ownership(synthetic_group, "robin", "holding") == 1.0
    assert effective_ownership(synthetic_group, "robin", "sci") == pytest.approx(0.60)


def test_standalone_net_worth_sums_assets_minus_liabilities(synthetic_group):
    # SCI: 1 * 300000 real estate  -  150000 loan  = 150000
    assert standalone_net_worth(synthetic_group, "sci", PRICES, FX) == pytest.approx(150000.0)


def test_consolidation_eliminates_inter_co_by_proportional_weighting(synthetic_group):
    # robin standalone = 0.5*60000 + 100*20 + 20000 = 52000
    # holding standalone = 50*180 = 9000
    # sci standalone = 150000, held at 0.60 -> 90000
    # consolidated = 52000 + 1.0*9000 + 0.60*150000 = 151000
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    assert r.net_worth_eur == pytest.approx(151000.0)
    assert r.by_entity["sci"] == pytest.approx(90000.0)
    # naive (wrong) summation at 100% would give 52000+9000+150000 = 211000
    assert r.net_worth_eur != pytest.approx(211000.0)


def test_breakdowns_by_asset_class_and_liquidity(synthetic_group):
    r = consolidate(synthetic_group, "robin", PRICES, FX)
    # real estate gross = 0.60 * 300000 = 180000 ; it is illiquid
    assert r.by_asset_class[AssetClass.REAL_ESTATE] == pytest.approx(180000.0)
    assert r.by_liquidity[LiquidityTier.ILLIQUID] == pytest.approx(180000.0)
    # gross assets = 30000(btc)+2000(cw8)+20000(cash)+9000(aapl)+180000(immo) = 241000
    assert r.gross_assets_eur == pytest.approx(241000.0)
    assert r.liabilities_eur == pytest.approx(0.60 * 150000.0)


def test_effective_ownership_terminates_on_cyclic_graph_defense_in_depth():
    # Group itself rejects cycles (see test_model.py), so build one via model_construct
    # to bypass that validation and prove effective_ownership has its own guard —
    # defense in depth against ever being handed a bad graph.
    g = Group.model_construct(
        entities=[
            Entity(id="a", name="A", kind=EntityKind.HOLDING, fiscal_regime=FiscalRegime.IS),
            Entity(id="b", name="B", kind=EntityKind.HOLDING, fiscal_regime=FiscalRegime.IS),
        ],
        ownerships=[
            Ownership(parent_id="a", child_id="b", pct=1.0),
            Ownership(parent_id="b", child_id="a", pct=1.0),
        ],
        accounts=[],
        positions=[],
        liabilities=[],
    )
    # must terminate rather than loop forever; the target is unreachable so 0.0
    assert effective_ownership(g, "a", "nonexistent") == 0.0
