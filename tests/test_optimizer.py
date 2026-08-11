import pytest

from patrimoine.model import AssetClass
from patrimoine.optimizer import RiskModel, optimize_risk_budget

VOLS = {AssetClass.CRYPTO: 0.40, AssetClass.EQUITY: 0.20, AssetClass.REAL_ESTATE: 0.20, AssetClass.CASH: 0.10}


def test_riskmodel_rejects_bad_vol():
    with pytest.raises(ValueError):
        RiskModel(vols={AssetClass.CRYPTO: 0.0})
    with pytest.raises(ValueError):
        RiskModel(vols={})


def test_inverse_vol_weights_and_equal_risk_contribution():
    p = optimize_risk_budget(RiskModel(vols=VOLS), band_pct=0.25)
    by = {cp.asset_class: cp for cp in p.proposals}
    assert by[AssetClass.CASH].weight == pytest.approx(4 / 9)
    assert by[AssetClass.CRYPTO].weight == pytest.approx(1 / 9)
    assert by[AssetClass.CRYPTO].risk_contribution_share == pytest.approx(0.25)
    assert sum(cp.weight for cp in p.proposals) == pytest.approx(1.0)
    assert p.proposals[0].asset_class == AssetClass.CASH        # sorted by weight desc
    assert p.method == "diagonal_risk_budget"
    assert p.target.weights[AssetClass.CASH] == pytest.approx(4 / 9)
    assert p.assumptions                                        # non-empty caveats


def test_sensitivity_band():
    p = optimize_risk_budget(RiskModel(vols=VOLS), band_pct=0.25)
    by = {cp.asset_class: cp for cp in p.proposals}
    assert by[AssetClass.CRYPTO].weight_high == pytest.approx(0.142857, abs=1e-4)   # sigma 0.30
    assert by[AssetClass.CRYPTO].weight_low == pytest.approx(0.090909, abs=1e-4)    # sigma 0.50


def test_band_out_of_range_fails_loud():
    with pytest.raises(ValueError):
        optimize_risk_budget(RiskModel(vols=VOLS), band_pct=1.0)
    with pytest.raises(ValueError):
        optimize_risk_budget(RiskModel(vols=VOLS), band_pct=1.5)
