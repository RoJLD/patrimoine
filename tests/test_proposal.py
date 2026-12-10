import pytest

from patrimoine.allocation import ClassDrift, DriftReport
from patrimoine.model import AssetClass
from patrimoine.proposal import compute_proposal
from patrimoine.tax import TaxReport


def _drift():
    return DriftReport(base_eur=241000.0, drifts=[
        ClassDrift(AssetClass.REAL_ESTATE, 0.7469, 0.20, 54.6888, -131800.0),
        ClassDrift(AssetClass.EQUITY, 0.0456, 0.40, -35.44, 85400.0),
        ClassDrift(AssetClass.CRYPTO, 0.1245, 0.30, -17.55, 42300.0),
        ClassDrift(AssetClass.CASH, 0.0830, 0.10, -1.70, 4100.0),
    ])


def _tax():
    return TaxReport(gross_value_eur=241000.0, latent_gain_eur=43500.0, latent_tax_eur=11400.0,
                     after_tax_net_worth_eur=139600.0,
                     by_entity={}, by_asset_class={AssetClass.REAL_ESTATE: 7500.0, AssetClass.EQUITY: 900.0,
                                                   AssetClass.CRYPTO: 3000.0, AssetClass.CASH: 0.0},
                     unknown_cost_basis=[])


def test_proposal_ranked_by_drift_not_tax():
    p = compute_proposal(_drift(), _tax())
    assert p.legs[0].asset_class == AssetClass.REAL_ESTATE       # biggest drift, NOT lowest tax
    assert p.legs[0].direction == "au-dessus de la cible"                      # over-weighted
    assert p.legs[0].delta_eur == pytest.approx(-131800.0)
    assert p.legs[0].latent_tax_eur == pytest.approx(7500.0)     # tax = annotation
    assert p.legs[0].liquid is False                             # real_estate illiquid
    assert [leg.asset_class for leg in p.legs] == [c.asset_class for c in _drift().drifts]


def test_target_class_absent_from_tax_no_keyerror():
    drift = DriftReport(base_eur=100.0, drifts=[ClassDrift(AssetClass.OTHER, 0.0, 0.5, -50.0, 50.0)])
    tax = TaxReport(gross_value_eur=100.0, latent_gain_eur=0.0, latent_tax_eur=0.0,
                    after_tax_net_worth_eur=100.0, by_entity={}, by_asset_class={}, unknown_cost_basis=[])
    p = compute_proposal(drift, tax)                             # .get guard -> no KeyError
    assert p.legs[0].latent_tax_eur == 0.0
    assert p.legs[0].direction == "sous la cible"
