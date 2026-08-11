from pathlib import Path

from patrimoine.loader import load_risk_model
from patrimoine.model import AssetClass


def test_load_risk_model():
    m = load_risk_model(Path(__file__).parent / "fixtures" / "risk_model.yaml")
    assert m.vols[AssetClass.CRYPTO] == 0.40
