import pytest

from patrimoine.sources.securities import SecurityRoute, StooqSecuritiesSource
from patrimoine.valuation import Money, PriceUnavailable

_OK = "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-08-10,22:00:00,190,201,189,200.5,1000000\n"


def test_parses_close_by_header():
    src = StooqSecuritiesSource({"AAPL": SecurityRoute("AAPL.US", "USD")}, fetch_csv=lambda s: _OK)
    assert src.unit_price("AAPL") == Money(200.5, "USD")


def test_unmapped_raises_keyerror():
    src = StooqSecuritiesSource({}, fetch_csv=lambda s: _OK)
    with pytest.raises(KeyError):
        src.unit_price("AAPL")


def test_bad_body_fails_loud():
    for body in ("<html>rate limited</html>", "", "Symbol,Date\nAAPL.US,2026-08-10\n",
                 "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-08-10,22:00,N/D,N/D,N/D,N/D,N/D\n"):
        src = StooqSecuritiesSource({"AAPL": SecurityRoute("AAPL.US", "USD")}, fetch_csv=lambda s, b=body: b)
        with pytest.raises(PriceUnavailable):
            src.unit_price("AAPL")


def test_a_site_that_does_not_answer_is_a_missing_price():
    def down(_):
        raise TimeoutError
    with pytest.raises(PriceUnavailable, match="no answer"):
        StooqSecuritiesSource({"AAPL": SecurityRoute("AAPL.US", "USD")}, fetch_csv=down).unit_price("AAPL")
