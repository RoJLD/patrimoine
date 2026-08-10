import pytest

from patrimoine.allocation import TargetAllocation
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
