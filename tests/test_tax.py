import pytest

from patrimoine.consolidate import consolidate
from patrimoine.model import AssetClass, FiscalRegime, synthetic_group
from patrimoine.tax import TaxRuleSet, compute_latent_tax
from patrimoine.valuation import DictPriceSource, Money, StaticFx


def test_defaults_have_fr_rates():
    r = TaxRuleSet.defaults()
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.30)
    assert r.rate(AssetClass.EQUITY, FiscalRegime.IS) == pytest.approx(0.25)
    assert r.rate(AssetClass.REAL_ESTATE, FiscalRegime.IR) == pytest.approx(0.362)
    assert r.rate(AssetClass.CASH, FiscalRegime.IR) == pytest.approx(0.0)


def test_rate_fallback_is_zero_for_unknown():
    r = TaxRuleSet(rates={})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.0


def test_override_rate():
    r = TaxRuleSet(rates={AssetClass.CRYPTO: {FiscalRegime.IR: 0.10}})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.10)


PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_LYON": Money(300000.0, "EUR"),
})
FX = StaticFx({})
COSTS = {"BTC": 20000.0, "CW8": 1500.0, "EUR": 20000.0, "AAPL": 6000.0, "APPT_LYON": 250000.0}


def _taxed_group():
    g = synthetic_group()
    for p in g.positions:
        p.cost_basis = COSTS[p.instrument]
    return g


def test_latent_tax_known_numbers():
    g = _taxed_group()
    net = consolidate(g, "robin", PRICES, FX).net_worth_eur   # 151000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, net)
    # BTC 10000*.30=3000 ; CW8 500*.30=150 ; cash 0 ; AAPL 3000*.25=750 ; APPT 50000*.25=12500*0.6=7500
    assert t.latent_tax_eur == pytest.approx(11400.0)
    assert t.after_tax_net_worth_eur == pytest.approx(139600.0)
    assert t.by_entity["sci"] == pytest.approx(7500.0)
    assert t.unknown_cost_basis == []


def test_missing_cost_basis_is_flagged_not_taxed():
    g = _taxed_group()
    g.positions[0].cost_basis = None   # BTC
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, 151000.0)
    assert "BTC" in t.unknown_cost_basis
    # BTC's 3000 tax is now excluded -> 11400 - 3000 = 8400
    assert t.latent_tax_eur == pytest.approx(8400.0)


def test_loss_gives_zero_tax():
    g = _taxed_group()
    g.positions[0].cost_basis = 50000.0   # BTC value 30000 -> loss -20000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "robin", PRICES, FX, rules, 151000.0)
    # BTC contributes 0 tax (loss); total = 11400 - 3000 = 8400
    assert t.latent_tax_eur == pytest.approx(8400.0)
    assert t.latent_gain_eur == pytest.approx(43500.0 - 30000.0)  # BTC gain now -20000 vs +10000
