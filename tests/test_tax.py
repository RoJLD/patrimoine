import pytest

from patrimoine.model import AssetClass, FiscalRegime
from patrimoine.tax import TaxRuleSet


def test_defaults_have_fr_rates():
    r = TaxRuleSet.defaults()
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.30)
    assert r.rate(AssetClass.EQUITY, FiscalRegime.IS) == pytest.approx(0.25)
    assert r.rate(AssetClass.REAL_ESTATE, FiscalRegime.IR) == pytest.approx(0.362)
    assert r.rate(AssetClass.CASH, FiscalRegime.IR) == pytest.approx(0.0)


def test_rate_fallback_is_zero_for_unknown():
    r = TaxRuleSet(rates={})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == 0.0


def test_override_rate():
    r = TaxRuleSet(rates={AssetClass.CRYPTO: {FiscalRegime.IR: 0.10}})
    assert r.rate(AssetClass.CRYPTO, FiscalRegime.IR) == pytest.approx(0.10)
