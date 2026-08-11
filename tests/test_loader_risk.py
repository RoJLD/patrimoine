from pathlib import Path

from patrimoine.loader import load_limits
from patrimoine.model import AssetClass


def test_load_limits():
    limits = load_limits(Path(__file__).parent / "fixtures" / "limits.yaml")
    assert limits.class_max[AssetClass.REAL_ESTATE] == 0.50
    assert limits.min_liquidity == 0.15
