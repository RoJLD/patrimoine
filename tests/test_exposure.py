import io
import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from patrimoine.api import run
from patrimoine.cli import main
from patrimoine.consolidate import consolidate
from patrimoine.exposure import RiskAssumptions, Scenario, compute_exposure, stress, volatility
from patrimoine.loader import load_assumptions, load_risk_model
from patrimoine.model import AssetClass, FiscalRegime, Liability, Position, synthetic_group
from patrimoine.tax import TaxRuleSet
from patrimoine.valuation import DictPriceSource, Money, StaticFx

FIXTURES = Path(__file__).parent / "fixtures"
EQ, CR, FU, CA, RE = (AssetClass.EQUITY, AssetClass.CRYPTO, AssetClass.FUND, AssetClass.CASH, AssetClass.REAL_ESTATE)
PRICES = {"BTC": 60000.0, "CW8": 20.0, "EUR": 1.0, "APPT_A": 300000.0, "PART": 1000.0}


def report(*extra, debts=()):
    """Alex: 30 000 of crypto, 2 000 and 9 000 (in dollars) of shares, 20 000 of cash, 60 % of a 300 000 flat, 90 000 owed."""
    g = synthetic_group()
    g = g.model_copy(update={"positions": [*g.positions, *extra], "liabilities": [*g.liabilities, *debts]})
    prices = DictPriceSource({**{k: Money(v, "EUR") for k, v in PRICES.items()}, "AAPL": Money(200.0, "USD")})
    return consolidate(g, "alex", prices, StaticFx({"USD": 0.9}))


def fund(quantity):
    return Position(account_id="alex_bank", instrument="PART", quantity=quantity, asset_class=FU)


def test_shares_cryptos_and_fund_are_added_up():
    e = compute_exposure(report(fund(5)), RiskAssumptions())
    assert e.market_eur == pytest.approx(30000 + 11000 + 5000)
    assert e.market_of_net == pytest.approx(46000 / 156000)
    assert e.foreign_currency_of_gross == pytest.approx(9000 / 246000)


def test_a_fund_without_real_money_is_shown_at_zero():
    e = compute_exposure(report(), RiskAssumptions())
    assert e.by_class[FU] == 0.0 and e.market_eur == pytest.approx(41000)


def test_a_line_held_in_two_accounts_is_one_weight_and_cash_is_none():
    e = compute_exposure(report(Position(account_id="holding_cto", instrument="CW8", quantity=900, asset_class=EQ)),
                         RiskAssumptions())
    assert [(x.instrument, round(x.eur)) for x in e.top_lines] == [
        ("APPT_A", 180000), ("BTC", 30000), ("CW8", 20000), ("AAPL", 9000)]


def test_a_shock_falls_on_the_net_worth_and_names_what_it_leaves_out():
    s = stress(report(), Scenario(id="x", label="x", shocks={EQ: -0.4, FU: -1.0}))
    assert s.change_eur == pytest.approx(-4400)
    assert s.change_of_net == pytest.approx(-4400 / 151000)   # the debt stays whole
    assert s.net_worth_after_eur == pytest.approx(146600)
    assert set(s.unshocked) == {CR, RE}


def owed(amount, asset_class=None):
    return Liability(id="defi", entity_id="alex", label="Emprunt", amount=amount, asset_class=asset_class)


CRASH = Scenario(id="c", label="c", shocks={CR: -0.75})


def test_a_debt_in_crypto_falls_with_it_and_one_in_euros_does_not():
    moving, fixed = report(debts=[owed(12000, CR)]), report(debts=[owed(12000)])
    assert moving.net_worth_eur == fixed.net_worth_eur == pytest.approx(139000)
    assert stress(moving, CRASH).change_eur == pytest.approx(-0.75 * (30000 - 12000))
    assert stress(fixed, CRASH).change_eur == pytest.approx(-0.75 * 30000)
    assert compute_exposure(moving, RiskAssumptions()).market_eur == pytest.approx(41000 - 12000)


def test_owing_more_crypto_than_held_loses_when_it_rises():
    r = report(debts=[owed(50000, CR)])
    assert stress(r, Scenario(id="up", label="up", shocks={CR: 0.5})).change_eur == pytest.approx(-10000)
    v = volatility(r, RiskAssumptions(vols={EQ: 0.2, CR: 0.5, RE: 0.0, CA: 0.0}))
    assert v.eur == pytest.approx(v.undiversified_eur) == pytest.approx(2200 + 10000)   # never offset by a silence


def test_a_stablecoin_is_not_shocked_as_a_crypto():
    usdc = Position(account_id="alex_crypto", instrument="EUR", quantity=1000, asset_class=AssetClass.STABLECOIN)
    r = report(usdc)
    assert stress(r, CRASH).change_eur == pytest.approx(-22500)
    by_id = {s.id: s.change_eur for s in compute_exposure(r, RiskAssumptions()).stress}
    assert by_id["stablecoin"] == pytest.approx(-100)


def test_default_shocks_together_are_the_sum_of_each():
    *each, together = compute_exposure(report(fund(5)), RiskAssumptions()).stress
    assert together.change_eur == pytest.approx(sum(s.change_eur for s in each))
    assert together.change_eur == pytest.approx(-4400 - 22500 - 36000 - 5000)


def test_volatility_with_declared_correlations():
    m = RiskAssumptions(vols={EQ: 0.2, CR: 0.5, RE: 0.0, CA: 0.0}, correlations={"crypto/equity": 0.5})
    v = volatility(report(), m)
    assert v.eur == pytest.approx((2200**2 + 15000**2 + 2 * 0.5 * 2200 * 15000) ** 0.5)
    assert v.undiversified_eur == pytest.approx(17200)
    assert sum(v.contributions.values()) == pytest.approx(1.0)
    assert v.contributions[CR] > 0.8 and v.assumed_one == []


def test_a_pair_left_unsaid_never_lowers_the_risk():
    v = volatility(report(), RiskAssumptions(vols={EQ: 0.2, CR: 0.5, RE: 0.0, CA: 0.0}))
    assert v.eur == pytest.approx(v.undiversified_eur)
    assert v.assumed_one == ["crypto/equity"]


def test_no_volatility_when_a_class_held_has_none():
    e = compute_exposure(report(), RiskAssumptions(vols={EQ: 0.2, CR: 0.5, CA: 0.0}))
    assert e.volatility is None and e.vols_missing == [RE]


def test_correlations_that_cannot_hold_together_are_refused():
    m = RiskAssumptions(vols={EQ: 30000 / 11000, CR: 1.0, RE: 30000 / 180000, CA: 0.0},
                        correlations={"equity/crypto": -0.9, "equity/real_estate": -0.9, "crypto/real_estate": -0.9})
    with pytest.raises(ValueError, match="cannot all hold"):
        volatility(report(), m)


@pytest.mark.parametrize("bad", [
    {"scenarios": [{"id": "a", "label": "a", "shocks": {"equity": -1.2}}]},
    {"scenarios": [{"id": "a", "label": "a", "shocks": {"equity": -40}}]},
    {"scenarios": [{"id": "a", "label": "a", "shocks": {}}]},
    {"scenarios": [{"id": "a", "label": "a", "shocks": {"equity": -0.1}}] * 2},
    {"correlations": {"equity/crypto": 1.5}},
    {"correlations": {"equity": 0.5}},
    {"correlations": {"equity/crypto": 0.5, "crypto/equity": 0.4}},
    {"vols": {"equity": -0.2}},
])
def test_wrong_assumptions_are_refused(bad):
    with pytest.raises(ValidationError):
        RiskAssumptions.model_validate(bad)


def test_an_empty_or_indebted_group_divides_by_nothing():
    r = report()
    r.by_asset_class, r.by_line, r.by_currency, r.gross_assets_eur, r.net_worth_eur = {}, {}, {}, 0.0, -10.0
    e = compute_exposure(r, RiskAssumptions())
    assert e.market_of_net is None and e.stress[0].change_of_net is None and e.volatility.eur == 0.0


def test_the_file_of_optimize_still_reads_with_the_new_keys(tmp_path):
    p = tmp_path / "risk_model.yaml"
    p.write_text(yaml.safe_dump({"vols": {"equity": 0.2}, "correlations": {"equity/crypto": 0.5},
                                 "scenarios": [{"id": "a", "label": "A", "shocks": {"equity": -0.3}}]}), encoding="utf-8")
    assert load_risk_model(p).vols == load_assumptions(p).vols
    assert load_assumptions(tmp_path / "none.yaml").scenarios is None


def test_the_new_classes_have_a_tax_rate():
    rules = TaxRuleSet.defaults()
    assert all(rules.basis(ac, regime) is not None for ac in (FU, AssetClass.STABLECOIN) for regime in FiscalRegime)


@pytest.fixture
def data(tmp_path):
    for name in ("group.yaml", "prices.yaml", "fx.yaml"):
        (tmp_path / name).write_text((FIXTURES / name).read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


def test_api_and_command_show_the_same_figures(data, capsys):
    (data / "limits.yaml").write_text((FIXTURES / "limits.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    doc = json.loads(json.dumps(run("exposure", data, offline=True)))
    assert doc["market"]["eur"] == 41000.0 and doc["scenarios_from"] == "default" and doc["complete"] is True
    assert [x["label"] for x in doc["limits"] if x["breached"]] == ["real_estate"]
    assert main(["exposure", "--data", str(data), "--offline"]) == 0
    out = capsys.readouterr().out
    assert "41,000 EUR exposés" in out and "limite dépassée : real_estate" in out and "volatilité non calculée" in out


def test_a_moving_debt_goes_through_a_snapshot(data):
    with (data / "group.yaml").open("a", encoding="utf-8") as f:
        f.write('  - {id: defi, entity_id: alex, label: "Emprunt", amount: 12000.0, asset_class: crypto}\n')
    before = run("exposure", data, offline=True)
    run("snapshot-add", data, offline=True, stdin=io.StringIO("{}"))
    after = run("exposure", data, offline=True)
    assert after["from"] == "snapshot" and after["stress"] == before["stress"]
    assert after["debt_by_class"] == {"crypto": 12000.0} and after["market"]["eur"] == 29000.0


def test_api_names_a_line_without_a_price(data):
    (data / "prices.yaml").write_text("CW8: {amount: 20.0, currency: EUR}\n", encoding="utf-8")
    doc = run("exposure", data, offline=True)
    assert doc["complete"] is False and "BTC" in {x["name"] for x in doc["unpriced"]}


def test_command_says_a_wrong_file_in_one_line(data, capsys):
    (data / "risk_model.yaml").write_text("vols: {equity: -1}\n", encoding="utf-8")
    assert main(["exposure", "--data", str(data), "--offline"]) == 2
    assert "patrimoine exposure: vols" in capsys.readouterr().err
