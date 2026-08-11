from pathlib import Path

from patrimoine.cli import _build_source
from patrimoine.valuation import Money, ProvenanceSource


def _data(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    d = tmp_path / "data"; d.mkdir()
    for n in ("prices.yaml", "sources.yaml"):
        (d / n).write_text((fixtures / n).read_text(encoding="utf-8"), encoding="utf-8")
    return d


def test_offline_is_manual_only(tmp_path):
    src = _build_source(_data(tmp_path), offline=True)
    assert not isinstance(src, ProvenanceSource)     # plain manual DictPriceSource


def test_live_routes_with_injected_fetchers_no_network(tmp_path):
    src = _build_source(_data(tmp_path), offline=False,
                        securities_fetch=lambda s: "Symbol,Date,Time,Open,High,Low,Close,Volume\n"
                                                   "AAPL.US,2026-08-10,22:00,1,1,1,321.0,1\n",
                        crypto_quote=lambda v, s: Money(60000.0, "USD"))
    assert src.unit_price("AAPL") == Money(321.0, "USD")     # live securities
    assert src.unit_price("BTC") == Money(60000.0, "USD")    # live crypto spot
    assert src.unit_price("CW8").currency == "EUR"           # unmapped -> manual (from prices.yaml)
    assert src.provenance["AAPL"] == "securities" and src.provenance["BTC"] == "crypto"


def test_securities_only_config_never_imports_crypto_module(tmp_path):
    # No crypto section at all, and no crypto_quote injected: if _build_source eagerly
    # built the crypto child it would call build_qmd_spot_quote(), which imports
    # quant_marketdata -> ImportError (module isn't installed in this env). A
    # securities-only live config must never pay that cost.
    d = tmp_path / "data"; d.mkdir()
    (d / "prices.yaml").write_text(
        "CW8: {amount: 20.0, currency: EUR}\n", encoding="utf-8")
    (d / "sources.yaml").write_text(
        "securities:\n  AAPL: {symbol: AAPL.US, currency: USD}\n", encoding="utf-8")

    src = _build_source(d, offline=False,
                        securities_fetch=lambda s: "Symbol,Date,Time,Open,High,Low,Close,Volume\n"
                                                   "AAPL.US,2026-08-10,22:00,1,1,1,321.0,1\n")

    assert src.unit_price("AAPL") == Money(321.0, "USD")     # live securities, priced fine
    assert src.provenance["AAPL"] == "securities"
    import sys
    assert "quant_marketdata" not in sys.modules
