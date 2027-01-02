import datetime as dt
import re

import pytest

from patrimoine.consolidate import consolidate
from patrimoine.legal import article_numbers
from patrimoine.model import AssetClass, FiscalRegime, Group, Position, synthetic_group
from patrimoine.tax import DEFAULT_RATES, PEA_BASIS, RATE_BASIS, TaxRuleSet, compute_latent_tax
from patrimoine.valuation import DictPriceSource, Money, StaticFx


def test_defaults_have_fr_rates():
    r = TaxRuleSet.defaults()
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.314)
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
    "AAPL": Money(180.0, "EUR"), "APPT_A": Money(300000.0, "EUR"),
})
FX = StaticFx({})
COSTS = {"BTC": 20000.0, "CW8": 1500.0, "EUR": 20000.0, "AAPL": 6000.0, "APPT_A": 250000.0}


def _taxed_group():
    g = synthetic_group()
    for p in g.positions:
        p.cost_basis = COSTS[p.instrument]
    return g


def test_latent_tax_known_numbers():
    g = _taxed_group()
    net = consolidate(g, "alex", PRICES, FX).net_worth_eur   # 151000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "alex", PRICES, FX, rules, net)
    # BTC 10000*.314=3140 ; CW8 500*.314=157 ; cash 0 ; AAPL 3000*.25=750 ; APPT 50000*.25=12500*0.6=7500
    assert t.latent_tax_eur == pytest.approx(11547.0)
    assert t.after_tax_net_worth_eur == pytest.approx(139453.0)
    assert t.by_entity["sci"] == pytest.approx(7500.0)
    assert t.unknown_cost_basis == []


def test_missing_cost_basis_is_flagged_not_taxed():
    g = _taxed_group()
    g.positions[0].cost_basis = None   # BTC
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "alex", PRICES, FX, rules, 151000.0)
    assert "BTC" in t.unknown_cost_basis
    # BTC's 3140 tax is now excluded -> 11547 - 3140 = 8407
    assert t.latent_tax_eur == pytest.approx(8407.0)


def test_loss_gives_zero_tax():
    g = _taxed_group()
    g.positions[0].cost_basis = 50000.0   # BTC value 30000 -> loss -20000
    rules = TaxRuleSet.defaults()
    t = compute_latent_tax(g, "alex", PRICES, FX, rules, 151000.0)
    # BTC contributes 0 tax (loss); total = 11547 - 3140 = 8407
    assert t.latent_tax_eur == pytest.approx(8407.0)
    assert t.latent_gain_eur == pytest.approx(43500.0 - 30000.0)  # BTC gain now -20000 vs +10000


def test_every_default_rate_says_where_it_comes_from():
    for asset_class, regimes in DEFAULT_RATES.items():
        for regime, rate in regimes.items():
            assert ((asset_class, regime) in RATE_BASIS) == (rate > 0)


def test_the_percentages_of_a_basis_add_up_to_its_rate():
    for (asset_class, regime), basis in RATE_BASIS.items():
        parts = [float(n.replace(",", ".")) for n in re.findall(r"([\d,]+) %", basis.text)]
        if parts:
            assert sum(parts) / 100 == pytest.approx(DEFAULT_RATES[asset_class][regime])


def test_the_articles_of_a_basis_are_spelled_as_the_reader_spells_them():
    for basis in RATE_BASIS.values():
        for article in basis.articles:
            number = article.split(" ", 1)[1]
            assert article_numbers(f"l'article {number} du code") == (number,)


def test_the_report_names_the_rates_it_used():
    t = compute_latent_tax(_taxed_group(), "alex", PRICES, FX, TaxRuleSet.defaults(), 151000.0)
    assert (AssetClass.CRYPTO, FiscalRegime.IR) in t.rates_used
    assert (AssetClass.REAL_ESTATE, FiscalRegime.IS) in t.rates_used
    assert (AssetClass.REAL_ESTATE, FiscalRegime.IR) not in t.rates_used


# --- a person's PEA, taxed as a whole -----------------------------------------------------------------------------

DAY = dt.date(2026, 6, 30)


def _pea(lines, **about):
    g = synthetic_group()
    accounts = [a.model_copy(update=about) if a.id == "alex_pea" else a for a in g.accounts]
    positions = [Position(account_id="alex_pea", **ln) for ln in lines]
    return Group(entities=g.entities, ownerships=g.ownerships, accounts=accounts, positions=positions)


def _pea_tax(lines, rules=None, **about):
    t = compute_latent_tax(_pea(lines, **about), "alex", PRICES, FX, rules or TaxRuleSet.defaults(), 0.0, DAY)
    return t, t.lines[0]


CW8 = {"instrument": "CW8", "quantity": 100.0, "asset_class": AssetClass.EQUITY, "cost_basis": 1500.0}   # worth 2000
LOSER = {"instrument": "AAPL", "quantity": 1.0, "asset_class": AssetClass.EQUITY, "cost_basis": 380.0}    # worth 180
CASH = {"instrument": "EUR", "quantity": 300.0, "asset_class": AssetClass.CASH}


@pytest.mark.parametrize(("opened", "rate"), [
    (dt.date(2021, 6, 30), 0.186), (dt.date(2021, 7, 1), 0.314), (None, 0.314), (dt.date(2012, 2, 29), 0.186)])
def test_a_pea_pays_only_the_social_levies_from_its_fifth_anniversary(opened, rate):
    t, line = _pea_tax([CW8], opened=opened, contributions=1500.0)
    assert line.rate == pytest.approx(rate)
    assert t.latent_tax_eur == pytest.approx(500.0 * rate)
    assert ("date d'ouverture" in " ".join(line.notes)) == (opened is None)
    assert ("avant 2018" in " ".join(line.notes)) == (opened is not None and opened.year < 2018)


def test_a_peas_gain_is_what_it_is_worth_less_what_was_paid_in():
    t, line = _pea_tax([CW8, LOSER, CASH], opened=dt.date(2015, 1, 1), contributions=2000.0)
    assert line.gain_eur == pytest.approx(2000.0 + 180.0 + 300.0 - 2000.0)
    assert t.by_entity == {"alex": pytest.approx(480.0 * 0.186)}
    assert t.by_asset_class == {AssetClass.EQUITY: pytest.approx(480.0 * 0.186)}


def test_without_what_was_paid_in_a_peas_losses_still_count_against_its_gains():
    t, line = _pea_tax([CW8, LOSER, CASH], opened=dt.date(2015, 1, 1))
    assert line.gain_eur == pytest.approx(500.0 - 200.0)
    assert any("versements non saisis" in n for n in line.notes)
    assert t.unknown_cost_basis == []   # cash has no cost to give


def test_a_pea_at_a_loss_owes_nothing():
    t, line = _pea_tax([CW8], opened=dt.date(2015, 1, 1), contributions=5000.0)
    assert (line.gain_eur, t.latent_tax_eur, t.latent_gain_eur) == (0.0, 0.0, -3000.0)


def test_an_owners_rate_for_an_old_pea_claims_no_article():
    _, line = _pea_tax([CW8], TaxRuleSet(rates={}, pea_after=0.172), opened=dt.date(2015, 1, 1), contributions=1500.0)
    assert (line.rate, line.basis) == (0.172, None)
    _, line = _pea_tax([CW8], opened=dt.date(2015, 1, 1), contributions=1500.0)
    assert line.basis is PEA_BASIS
    assert [article_numbers(f"l'article {a.split(' ', 1)[1]} du code") for a in PEA_BASIS.articles] == [
        (a.split(" ", 1)[1],) for a in PEA_BASIS.articles]


def test_the_lines_add_up_to_the_tax():
    t = compute_latent_tax(_taxed_group(), "alex", PRICES, FX, TaxRuleSet.defaults(), 151000.0, DAY)
    assert sum(x.tax_eur for x in t.lines) == pytest.approx(t.latent_tax_eur)
    assert all(x.tax_eur == pytest.approx(x.gain_eur * x.rate) for x in t.lines)
