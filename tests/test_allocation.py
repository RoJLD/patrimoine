import pytest

from patrimoine.allocation import TargetAllocation, compute_drift
from patrimoine.consolidate import ConsolidatedReport
from patrimoine.model import AssetClass


def test_valid_target_allocation():
    t = TargetAllocation(weights={
        AssetClass.EQUITY: 0.40, AssetClass.CRYPTO: 0.30,
        AssetClass.CASH: 0.10, AssetClass.REAL_ESTATE: 0.20,
    })
    assert t.weights[AssetClass.EQUITY] == 0.40


def test_weights_must_sum_to_one():
    with pytest.raises(ValueError):
        TargetAllocation(weights={AssetClass.EQUITY: 0.5, AssetClass.CASH: 0.4})


def test_weight_out_of_range_rejected():
    with pytest.raises(ValueError):
        TargetAllocation(weights={AssetClass.EQUITY: 1.2, AssetClass.CASH: -0.2})


def _synthetic_report():
    # mirrors marche ①'s consolidated synthetic group: gross 241000
    return ConsolidatedReport(
        root_id="robin", net_worth_eur=151000.0, gross_assets_eur=241000.0,
        liabilities_eur=90000.0, by_entity={},
        by_asset_class={
            AssetClass.CRYPTO: 30000.0, AssetClass.EQUITY: 11000.0,
            AssetClass.CASH: 20000.0, AssetClass.REAL_ESTATE: 180000.0,
        },
        by_liquidity={},
    )


def _target():
    return TargetAllocation(weights={
        AssetClass.EQUITY: 0.40, AssetClass.CRYPTO: 0.30,
        AssetClass.CASH: 0.10, AssetClass.REAL_ESTATE: 0.20,
    })


def test_compute_drift_known_numbers():
    d = compute_drift(_synthetic_report(), _target())
    by_class = {cd.asset_class: cd for cd in d.drifts}
    assert d.base_eur == pytest.approx(241000.0)
    # euro deltas: what to add(+)/trim(-) to reach target
    assert by_class[AssetClass.CRYPTO].delta_eur == pytest.approx(42300.0)
    assert by_class[AssetClass.EQUITY].delta_eur == pytest.approx(85400.0)
    assert by_class[AssetClass.CASH].delta_eur == pytest.approx(4100.0)
    assert by_class[AssetClass.REAL_ESTATE].delta_eur == pytest.approx(-131800.0)
    assert by_class[AssetClass.REAL_ESTATE].drift_pp == pytest.approx(54.68879668, abs=1e-4)


def test_deltas_sum_to_zero():
    d = compute_drift(_synthetic_report(), _target())
    assert sum(cd.delta_eur for cd in d.drifts) == pytest.approx(0.0, abs=1e-6)


def test_drifts_sorted_by_absolute_drift_desc():
    d = compute_drift(_synthetic_report(), _target())
    # real_estate (54.7pp) is the largest absolute drift
    assert d.drifts[0].asset_class == AssetClass.REAL_ESTATE


def test_zero_base_returns_empty_report():
    empty = ConsolidatedReport(
        root_id="robin", net_worth_eur=0.0, gross_assets_eur=0.0, liabilities_eur=0.0,
        by_entity={}, by_asset_class={}, by_liquidity={},
    )
    d = compute_drift(empty, _target())
    assert d.base_eur == 0.0 and d.drifts == []
