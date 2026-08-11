import pytest

from patrimoine.valuation import DictPriceSource, Money, PriceUnavailable, ProvenanceSource


class _FailSource:
    def unit_price(self, instrument):
        if instrument == "BTC":
            raise PriceUnavailable("mapped but N/D")
        raise KeyError(instrument)   # unmapped


def test_provenance_records_actual_resolver():
    manual = DictPriceSource({"AAPL": Money(200.0, "USD"), "BTC": Money(1.0, "EUR")})
    live = DictPriceSource({"AAPL": Money(210.0, "USD")})
    src = ProvenanceSource([("live", live), ("manuel", manual)])
    assert src.unit_price("AAPL") == Money(210.0, "USD")   # live wins
    assert src.unit_price("BTC") == Money(1.0, "EUR")      # falls through to manual
    assert src.provenance == {"AAPL": "live", "BTC": "manuel"}


def test_mapped_but_unavailable_fails_loud():
    manual = DictPriceSource({"BTC": Money(1.0, "EUR")})
    src = ProvenanceSource([("live", _FailSource()), ("manuel", manual)])
    with pytest.raises(PriceUnavailable):     # NOT silently served the manual stale value
        src.unit_price("BTC")


def test_all_unmapped_raises_keyerror():
    src = ProvenanceSource([("manuel", DictPriceSource({}))])
    with pytest.raises(KeyError):
        src.unit_price("XYZ")
