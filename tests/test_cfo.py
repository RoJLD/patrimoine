import dataclasses

import pytest

from patrimoine.cfo import CfoObservation, observe, observe_concentration
from patrimoine.consolidate import consolidate
from patrimoine.valuation import DictPriceSource, Money, StaticFx

PRICES = DictPriceSource({
    "BTC": Money(60000.0, "EUR"), "CW8": Money(20.0, "EUR"), "EUR": Money(1.0, "EUR"),
    "AAPL": Money(180.0, "EUR"), "APPT_A": Money(300000.0, "EUR"),
})
FX = StaticFx({})


def test_concentration_is_the_largest_asset_class_fraction(synthetic_group):
    r = consolidate(synthetic_group, "alex", PRICES, FX)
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
        root_id="alex", net_worth_eur=100.0, gross_assets_eur=100.0, liabilities_eur=0.0,
        by_entity={"alex": 100.0}, by_asset_class={AssetClass.CASH: 100.0},
        by_liquidity={LiquidityTier.LIQUID: 100.0},
    )


def _drift_report():
    from patrimoine.allocation import ClassDrift, DriftReport
    from patrimoine.model import AssetClass
    return DriftReport(base_eur=241000.0, drifts=[
        ClassDrift(AssetClass.REAL_ESTATE, 0.7469, 0.20, 54.69, -131800.0),
        ClassDrift(AssetClass.EQUITY, 0.0456, 0.40, -35.44, 85400.0),
    ])


def test_observe_drift_reports_largest_drift():
    from patrimoine.cfo import observe_drift
    obs = observe_drift(_drift_report())
    assert obs.kind == "drift"
    assert "real_estate" in obs.message
    assert obs.metric == pytest.approx(54.69)


def test_observe_drift_is_advisory_only():
    from patrimoine.cfo import observe_drift
    obs = observe_drift(_drift_report())
    assert obs.advisory is True
    field_names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert field_names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


def test_observe_drift_empty_report():
    from patrimoine.allocation import DriftReport
    from patrimoine.cfo import observe_drift
    obs = observe_drift(DriftReport(base_eur=0.0, drifts=[]))
    assert obs.kind == "drift" and obs.metric == 0.0


def _tax_report(unknown=None):
    from patrimoine.tax import TaxReport
    return TaxReport(
        gross_value_eur=241000.0, latent_gain_eur=43500.0, latent_tax_eur=11400.0,
        after_tax_net_worth_eur=139600.0, by_entity={"alex": 3150.0},
        by_asset_class={}, unknown_cost_basis=unknown or [],
    )


def test_observe_tax_reports_latent_tax_and_after_tax():
    from patrimoine.cfo import observe_tax
    obs = observe_tax(_tax_report())
    assert obs.kind == "tax"
    assert obs.metric == pytest.approx(11400.0)
    assert "139" in obs.message  # after-tax net worth appears
    assert "conseil fiscal" in obs.message  # indicative disclaimer


def test_observe_tax_notes_unknown_positions():
    from patrimoine.cfo import observe_tax
    obs = observe_tax(_tax_report(unknown=["APPT_A"]))
    assert "1" in obs.message


def test_observe_tax_is_advisory_only():
    from patrimoine.cfo import observe_tax
    obs = observe_tax(_tax_report())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


from patrimoine.cfo import observe_risk
from patrimoine.risk import LimitCheck, LimitKind, RiskReport


def _risk(breached=True):
    return RiskReport(base_eur=241000.0, checks=[
        LimitCheck(LimitKind.CLASS_MAX, "real_estate", 0.50, 0.7469, -59500.0, 24.6888, breached),
        LimitCheck(LimitKind.CLASS_MAX, "crypto", 0.30, 0.1245, 42300.0, -17.55, False),
    ])


def test_observe_risk_reports_worst_breach():
    obs = observe_risk(_risk())
    assert obs.kind == "risk"
    assert "real_estate" in obs.message
    assert obs.metric == pytest.approx(24.6888, abs=1e-3)


def test_observe_risk_all_clear():
    obs = observe_risk(_risk(breached=False))
    assert obs.metric == 0.0 and "respect" in obs.message.lower()


def test_observe_risk_empty():
    obs = observe_risk(RiskReport(base_eur=0.0, checks=[]))
    assert obs.metric == 0.0 and "aucun actif" in obs.message.lower()


def test_observe_risk_is_advisory_only():
    obs = observe_risk(_risk())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


from patrimoine.allocation import TargetAllocation
from patrimoine.cfo import observe_optimizer
from patrimoine.model import AssetClass
from patrimoine.optimizer import ClassProposal, OptimizerProposal


def _proposal():
    return OptimizerProposal(
        method="diagonal_risk_budget", band_pct=0.25,
        proposals=[ClassProposal(AssetClass.CASH, 0.4444, 0.40, 0.49, 0.25),
                   ClassProposal(AssetClass.CRYPTO, 0.1111, 0.0909, 0.1429, 0.25)],
        target=TargetAllocation(weights={AssetClass.CASH: 0.5556, AssetClass.CRYPTO: 0.4444}),
        assumptions=["Corrélations supposées nulles ..."],
    )


def test_observe_optimizer_reports_top_weight_and_caveat():
    obs = observe_optimizer(_proposal())
    assert obs.kind == "optimizer"
    assert "cash" in obs.message
    assert "corrélation" in obs.message.lower() or "corrélations" in obs.message.lower()
    assert "optimum" in obs.message.lower()          # explicitly says NOT an optimum
    assert obs.metric == pytest.approx(0.4444)


def test_observe_optimizer_is_advisory_only():
    obs = observe_optimizer(_proposal())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


from patrimoine.cfo import observe_proposal
from patrimoine.proposal import CfoProposal, ProposalLeg


def _cfo_proposal():
    return CfoProposal(base_eur=241000.0, legs=[
        ProposalLeg(AssetClass.REAL_ESTATE, "au-dessus de la cible", -131800.0, 54.6888, 7500.0, False),
        ProposalLeg(AssetClass.EQUITY, "sous la cible", 85400.0, -35.44, 900.0, True),
    ])


def test_observe_proposal_headlines_biggest_drift_with_tax_and_illiquid():
    obs = observe_proposal(_cfo_proposal())
    assert obs.kind == "proposal"
    assert "real_estate" in obs.message
    assert "7" in obs.message                    # latent tax annotation ~7500
    assert "illiquide" in obs.message.lower()    # inline illiquidity caveat
    assert obs.metric == pytest.approx(54.6888, abs=1e-3)


def test_observe_proposal_empty():
    obs = observe_proposal(CfoProposal(base_eur=0.0, legs=[]))
    assert obs.metric == 0.0


def test_observe_proposal_is_advisory_only():
    obs = observe_proposal(_cfo_proposal())
    assert obs.advisory is True
    names = {f.name for f in dataclasses.fields(CfoObservation)}
    assert names.isdisjoint({"action", "order", "execute", "side", "quantity"})
    assert not any(hasattr(obs, m) for m in ("execute", "place", "submit"))


ADVICE_WORDS = ("alléger", "renforcer", "acheter", "vendez", "achetez", "conseil d'achat")


def test_gaps_are_worded_against_the_declared_target_never_as_advice():
    # PA-7 (2026-12-09): optimize and propose stay as computations of the owner's own target
    from patrimoine.cfo import observe_drift

    for obs in (observe_proposal(_cfo_proposal()), observe_drift(_drift_report())):
        text = obs.message.lower()
        assert "cible" in text
        assert not any(w in text for w in ADVICE_WORDS)
    assert "pas un conseil" in observe_proposal(_cfo_proposal()).message
