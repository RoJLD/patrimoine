from pathlib import Path

from patrimoine.loader import load_tax_rules
from patrimoine.model import AssetClass, FiscalRegime


def test_missing_file_returns_defaults(tmp_path):
    r = load_tax_rules(tmp_path / "nope.yaml")
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.314


def test_override_file_overlays_defaults():
    fixtures = Path(__file__).parent / "fixtures"
    r = load_tax_rules(fixtures / "tax_rules.yaml")
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.10   # overridden
    assert r.rate(AssetClass.EQUITY, FiscalRegime.IS) == 0.25   # default preserved
    assert r.basis(AssetClass.CRYPTO, FiscalRegime.IR) is None   # the owner's rate claims no article
    assert r.basis(AssetClass.EQUITY, FiscalRegime.IS).articles == ("CGI 219",)


def test_the_rate_of_a_pea_of_five_years_can_be_the_owners(tmp_path):
    path = tmp_path / "tax_rules.yaml"
    path.write_text("pea_after_5_years: 0.172\n", encoding="utf-8")
    r = load_tax_rules(path)
    assert r.pea_after == 0.172 and r.rate(AssetClass.EQUITY, FiscalRegime.IR) == 0.314
